"""ReadPI — local web app with an Apple HIG-style interface.

Run ``python app.py`` to start the server and open the app window (Microsoft
Edge app mode, Chrome fallback, browser as last resort).

The UI never leaves 127.0.0.1; API keys are stored with Windows DPAPI.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
import mimetypes
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path

from flask import (
    Flask,
    Response,
    g,
    has_request_context,
    jsonify,
    redirect,
    request,
    send_file,
    send_from_directory,
)

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from core import (  # noqa: E402
    ai_reader,
    annotations,
    zotero_marks,
    batches,
    billing,
    config,
    fonts,
    glossary,
    library,
    netguard,
    notes,
    pdfexport,
    pdfinfo,
    presets,
    pricing_sync,
    progress,
    providers,
    runner,
    session as web_session,
    toc as toc_reader,
    update,
    usage,
    zotero,
    zotero_library,
    zotero_pairing,
)
from core.languages import LANGUAGES  # noqa: E402

WEB_DIR = BASE_DIR / "web"

APP_VERSION = "1.11.0"
# The reader checks these before trusting the server with the newer annotation
# types; a stale process keeps an old API alive and silently drops them.  The
# Zotero add-on uses "zotero" (plus the optional features) to tell a capable
# server from an old build, and the pages use "update-check" before wiring the
# in-app update notice.
API_FEATURES = (
    "text", "ink", "styles", "fonts", "margin-notes", "toc", "ai-reader", "notes",
    "notes-ai", "zotero", "zotero-library", "zotero-translate", "zotero-cloud-sync", "zotero-annotations",
    "update-check", "billing", "batch-translate", "zotero-meta", "zotero-remote",
)


def _build_id() -> int:
    """Newest source mtime — lets the UI tell a stale server from a fresh one."""
    latest = 0.0
    for pattern in ("app.py", "core/*.py", "web/*.js", "web/*.css", "web/*.html"):
        for path in BASE_DIR.glob(pattern):
            try:
                latest = max(latest, path.stat().st_mtime)
            except OSError:
                continue
    return int(latest)


BUILD_ID = _build_id()

app = Flask(__name__, static_folder=str(WEB_DIR), static_url_path="/assets")
try:
    app.json.ensure_ascii = False
except AttributeError:  # pragma: no cover
    app.config["JSON_AS_ASCII"] = False

manager = runner.JobManager()
batch_manager = batches.BatchManager()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _json(data, status: int = 200):
    return jsonify(data), status


def _error(message: str, status: int = 400):
    return jsonify({"error": message}), status


GOOGLE_TRANSLATE_URL = "https://clients5.google.com/translate_a/t"
GOOGLE_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
GOOGLE_LANG = {
    "zh": "zh-CN", "zh-cn": "zh-CN", "zh-tw": "zh-TW", "zh-hans": "zh-CN",
    "zh-hant": "zh-TW", "en": "en", "ja": "ja", "ko": "ko", "fr": "fr",
    "de": "de", "es": "es", "ru": "ru", "pt": "pt", "it": "it", "ar": "ar",
    "nl": "nl", "pl": "pl", "tr": "tr", "vi": "vi", "th": "th", "id": "id",
}
_google_lock = threading.Lock()
_google_last = [0.0]


def _google_lang(code: str) -> str:
    return GOOGLE_LANG.get(str(code or "").lower(), str(code or "auto"))


def _google_result_text(data) -> str:
    """The free endpoint replies with either ["text"] or nested segments."""
    if isinstance(data, str):
        return data
    parts: list[str] = []
    if isinstance(data, list):
        # With sl=auto the endpoint appends the detected language as a second
        # string (e.g. ["翻译", "en"]); only the first string is translation.
        if data and isinstance(data[0], str):
            return data[0]
        for item in data:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, list) and item:
                # [["翻译", "en"]] — keep the translated segment, drop the tag.
                if isinstance(item[0], str):
                    parts.append(item[0])
    return "".join(parts)


def _google_translate_chunk(text: str, target: str) -> str:
    params = urllib.parse.urlencode(
        {"client": "dict-chrome-ex", "sl": "auto", "tl": target, "q": text}
    )
    request_ = urllib.request.Request(
        GOOGLE_TRANSLATE_URL + "?" + params,
        headers={"User-Agent": GOOGLE_UA, "Accept": "application/json"},
    )
    # Respect the system proxy (the free endpoint is not reachable directly
    # from mainland China); the local BabelDOC request itself bypasses it via
    # NO_PROXY set in core.runner.
    opener = urllib.request.build_opener()
    with _google_lock:
        wait = 0.32 - (time.monotonic() - _google_last[0])
        if wait > 0:
            time.sleep(wait)
        _google_last[0] = time.monotonic()
        with opener.open(request_, timeout=25) as response:
            data = json.loads(response.read().decode("utf-8"))
    return _google_result_text(data)


def _google_translate(text: str, target: str) -> str:
    """Translate long paragraphs line by line to stay inside the URL limit."""
    text = str(text or "")
    if not text.strip():
        return ""
    chunks: list[str] = []
    current = ""
    for line in text.split("\n"):
        if current and len(current) + len(line) + 1 > 1500:
            chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return "\n".join(
        _google_translate_chunk(chunk, target) if chunk.strip() else chunk
        for chunk in chunks
    )


def _google_source(prompt: str) -> str | None:
    """BabelDOC wraps the paragraph in a long LLM prompt; take only the text."""
    value = str(prompt or "")
    for marker in ("Now translate the following text:", "Input:\n\n"):
        index = value.rfind(marker)
        if index >= 0:
            return value[index + len(marker):].strip("\n")
    return None


@app.post("/api/google/v1/<lang>/chat/completions")
def google_chat_completions(lang: str):
    """OpenAI-compatible shim backed by the free Google Translate endpoint."""
    if (
        request.headers.get(netguard.PUBLIC_HEADER) == "1"
        or request.remote_addr not in {"127.0.0.1", "::1"}
    ):
        return _error("仅内部调用可用", 403)
    payload = request.get_json(silent=True) or {}
    content = ""
    for message in payload.get("messages") or []:
        if isinstance(message, dict) and message.get("role") == "user":
            content = str(message.get("content") or "")
    source = _google_source(content)
    if source is None:
        return _error("Google 翻译只支持纯文本段落", 400)
    try:
        translated = _google_translate(source, _google_lang(lang))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return _json(
                {"error": {"message": "Google 翻译限流，请稍后重试", "type": "rate_limit"}},
                429,
            )
        return _error(f"Google 翻译失败：HTTP {exc.code}", 502)
    except Exception as exc:
        return _error(f"Google 翻译失败：{exc}", 502)
    translated = translated or source
    created = int(time.time())
    return _json(
        {
            "id": f"chatcmpl-google-{created}",
            "object": "chat.completion",
            "created": created,
            "model": "google-translate",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": translated},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": max(1, len(source) // 4),
                "completion_tokens": max(1, len(translated) // 4),
                "total_tokens": max(2, (len(source) + len(translated)) // 4),
            },
        }
    )


@app.get("/api/fonts")
def local_fonts():
    """Fonts the reader can use for page text: installed, imported, bundled."""
    return jsonify({"fonts": fonts.public_fonts(), "count": len(fonts.registry())})


@app.get("/api/font-file/<font_id>")
def font_file(font_id):
    """Serve a font file by id so the page can @font-face it without paths."""
    found = fonts.font_file(font_id)
    if not found:
        return _error("字体不可用", 404)
    path, mimetype = found
    response = send_file(path, mimetype=mimetype, conditional=True, max_age=86400)
    response.headers["Cache-Control"] = "public, max-age=86400"
    return response


@app.post("/api/fonts/upload")
def upload_font():
    """Import a .ttf/.otf/.ttc the user picked; it stays on this machine."""
    upload = request.files.get("file")
    if not upload:
        return _error("没有选择字体文件")
    data = upload.read(fonts.MAX_BYTES + 1)
    try:
        entry = fonts.import_bytes(upload.filename or "font.ttf", data, request.form.get("label", ""))
    except ValueError as exc:
        return _error(str(exc))
    return _json({"font": entry})


#: Endpoints that must not mint an identity: uptime probes and browser
#: favicon fetches arrive without a cookie, and minting one per probe would
#: litter ``users/`` with empty folders and inflate the counters.
_IDENTITY_FREE_PATHS = frozenset(
    {"/api/health", "/favicon.ico", "/favicon.svg", "/api/zotero/plugin.xpi"}
)

#: Per-browser isolation is for the shared phone deployment only. The Windows
#: desktop build is single-user and must keep using its existing folder, so it
#: stays off unless the launcher asks for it.
MULTIUSER = (os.environ.get("READPI_MULTIUSER") or "").strip().lower() in {"1", "true", "yes"}

#: The owner's own machines all sit on one tailnet, so the tailnet itself is the
#: identity: any request arriving from it is "me", on whatever device. Guests
#: come in through the public tunnel and still get their own cookie identity.
_TAILNET_V4 = ipaddress.ip_network("100.64.0.0/10")
_TAILNET_V6_PREFIX = "fd7a:115c:a1e0:"


def _client_ip() -> str:
    # nginx overwrites X-Real-IP with $remote_addr, so it is the only header we
    # can trust here (X-Forwarded-For appends to whatever the client sent).
    forwarded = (request.headers.get("X-Real-IP") or "").strip()
    return forwarded or (request.remote_addr or "")


def _from_tailnet(text: str) -> bool:
    value = (text or "").strip()
    if not value:
        return False
    if value.lower().startswith(_TAILNET_V6_PREFIX):
        return True
    try:
        return ipaddress.ip_address(value) in _TAILNET_V4
    except ValueError:
        return False


def _is_owner_session() -> bool:
    """Owner/desktop sessions may use controls that affect the host itself.

    In the shared phone build g.uid is the verified browser identity; public
    tunnel guests never equal OWNER_UID. The desktop build (MULTIUSER off) is
    single-user and keeps its historical local capabilities.
    """
    if not MULTIUSER:
        return True
    return getattr(g, "uid", None) == config.OWNER_UID


@app.before_request
def _bind_identity():
    """Give every visitor their own data folder (see core/session.py)."""
    if not MULTIUSER:
        g.uid = None
        g.needs_cookie = False
        g.uid_token = config.set_uid(None)
        return None
    supplied_code = (request.headers.get(zotero_pairing.TOKEN_HEADER) or "").strip()
    if supplied_code:
        uid = zotero_pairing.verify_token(supplied_code)
        if not uid:
            return _error("Zotero 连接码无效或已失效，请在 ReadPI 首页重新连接。", 401)
        g.uid = uid
        g.needs_cookie = False
        g.zotero_plugin = True
        g.uid_token = config.set_uid(uid)
        usage.record(uid)
        return None
    if request.method == "GET" and request.path == "/api/zotero/login":
        uid = zotero_pairing.redeem_login(request.args.get("ticket"))
        if not uid:
            return _error("Zotero 登录链接已失效，请回到 Zotero 重新点击 ReadPI。", 403)
        g.uid = uid
        g.needs_cookie = True
        g.zotero_login_ok = True
        g.uid_token = config.set_uid(uid)
        usage.record(uid)
        return None
    if (
        request.method in {"HEAD", "OPTIONS"}
        or request.path in _IDENTITY_FREE_PATHS
        # Machine callers (the workbench polls the admin endpoint) never carry a
        # cookie, so minting one per poll would invent a fake user every beat.
        or request.path.startswith("/api/admin/")
        # Internal Google-compatible shim is called directly by BabelDOC over
        # loopback, never by a browser. It must not mint guest identities.
        or request.path.startswith("/api/google/")
    ):
        g.uid = None
        g.needs_cookie = False
        g.uid_token = config.set_uid(None)
        return None

    if _from_tailnet(_client_ip()):
        uid, needs_cookie = config.OWNER_UID, False
    else:
        uid, needs_cookie = web_session.resolve_uid(
            request.cookies.get(web_session.COOKIE_NAME),
            request.args.get("owner"),
        )
    g.uid = uid
    g.needs_cookie = needs_cookie
    g.uid_token = config.set_uid(uid)
    usage.record(uid)
    # Claiming the owner folder must not leave the token in the address bar.
    if needs_cookie and request.args.get("owner") and request.method == "GET":
        return redirect(request.path or "/")


@app.teardown_request
def _unbind_identity(_exc=None):
    token = g.pop("uid_token", None)
    if token is not None:
        config.reset_uid(token)


@app.after_request
def _attach_identity_cookie(response):
    if getattr(g, "needs_cookie", False) and getattr(g, "uid", None):
        response.set_cookie(
            web_session.COOKIE_NAME,
            g.uid,
            max_age=web_session.COOKIE_MAX_AGE,
            httponly=True,
            samesite="Lax",
            path="/",
        )
        g.needs_cookie = False
    return response


@app.after_request
def _no_cache(response):
    if response.mimetype in {"text/html", "application/javascript", "text/css"}:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.after_request
def _zotero_no_store(response):
    """Pairing codes, ticket URLs and a Zotero library are never cacheable."""
    if request.path.startswith("/api/zotero/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _allowed_roots() -> list[Path]:
    roots: list[Path] = []
    # PDFs opened from Zotero are copied into a managed imports folder, so the
    # reader and the annotation API can serve them like any uploaded document.
    candidates = [
        config.UPLOAD_DIR,
        zotero.imports_dir(),
        *[Path(item) for item in library.watched_dirs()],
    ]
    for path in candidates:
        try:
            resolved = path.expanduser().resolve()
        except OSError:
            continue
        if resolved not in roots:
            roots.append(resolved)
    return roots


def _allowed_file(raw: str, suffixes: tuple[str, ...]) -> Path | None:
    """Resolve a user supplied path, but only inside folders the app manages."""
    if not raw:
        return None
    try:
        candidate = Path(str(raw)).expanduser().resolve()
    except OSError:
        return None
    if not candidate.is_file() or candidate.suffix.lower() not in suffixes:
        return None
    for root in _allowed_roots():
        try:
            candidate.relative_to(root)
        except ValueError:
            continue
        return candidate
    return None


def _is_watched_folder(raw: str) -> bool:
    """A watched folder itself, or one of its per-paper subfolders."""
    if not raw:
        return False
    try:
        folder = Path(str(raw)).expanduser().resolve()
    except OSError:
        return False
    for root in _allowed_roots():
        if folder == root or folder.parent == root:
            return True
    return False


def _resolve_exe(settings: dict) -> str | None:
    return runner.find_babeldoc(settings.get("exe_path") or "")


def _console_python() -> str:
    """pythonw.exe has no stdout, so the picker must run under python.exe."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        candidate = exe.with_name("python.exe")
        if candidate.exists():
            return str(candidate)
    return str(exe)


def _pick_native(mode: str, title: str = "", default_name: str = "") -> list[str]:
    cmd = [_console_python(), "-u", str(BASE_DIR / "core" / "picker.py"), "--mode", mode]
    if title:
        cmd += ["--title", title]
    if default_name:
        cmd += ["--default-name", default_name]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as exc:
        raise RuntimeError(f"无法打开文件选择窗口：{exc}") from exc
    text = (proc.stdout or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if isinstance(data, dict) and data.get("error"):
        raise RuntimeError(data["error"])
    return data if isinstance(data, list) else []


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #
@app.get("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/library")
def library_page():
    return send_from_directory(WEB_DIR, "library.html")


@app.get("/billing")
def billing_page():
    return send_from_directory(WEB_DIR, "billing.html")


@app.get("/viewer")
def viewer_page():
    return send_from_directory(WEB_DIR, "viewer.html")


@app.get("/api/progress")
def get_progress():
    """Reading position for one document (or the recent list when path is empty)."""
    raw_path = (request.args.get("path") or "").strip()
    if not raw_path:
        return _json({"items": progress.recent(20)})
    entry = progress.get(raw_path)
    return _json({"page": int(entry["page"]) if entry else 0, "entry": entry})


@app.post("/api/progress")
def save_progress():
    payload = request.get_json(silent=True) or {}
    raw_path = str(payload.get("path") or "").strip()
    if not raw_path:
        return _error("缺少 path")
    entry = progress.set_position(raw_path, payload.get("page") or 1, payload.get("pages") or 0)
    return _json({"ok": True, "entry": entry})


@app.get("/api/health")
def health():
    return _json(
        {
            "ok": True,
            "app": "BabelDOC Studio",
            "version": APP_VERSION,
            "features": list(API_FEATURES),
            "build": BUILD_ID,
        }
    )


def _admin_call_allowed() -> bool:
    """Gate for the read-only usage endpoint.

    A shared secret is the real lock; the address check only narrows accidental
    exposure when the app is reached directly. Behind the phone's nginx every
    request arrives from 127.0.0.1, so the token is what actually decides.
    """
    expected = (os.environ.get("READPI_ADMIN_TOKEN") or "").strip()
    if not expected:
        return False
    supplied = request.headers.get("X-Admin-Token") or request.args.get("token") or ""
    return hmac.compare_digest(supplied, expected)


@app.get("/api/admin/usage")
def admin_usage():
    """Who has used this instance, and how much (see core/usage.py).

    Counters only — an anonymous id plus first/last seen, request and job
    counts. No addresses, no user agents, no document names.
    """
    if not _admin_call_allowed():
        return _error("没有权限", 403)
    return _json({"users": usage.snapshot(), "uid": config.current_uid()})


@app.post("/api/quit")
def quit_app():
    """Shut the local server down (used by the 退出应用 button)."""
    if not _is_owner_session():
        return _error("仅主人本机或 Tailscale 设备可用", 403)
    threading.Timer(0.4, lambda: os._exit(0)).start()
    return _json({"ok": True})


@app.post("/api/app/restart")
def restart_app():
    """Restart the server in place so the page picks up updated code.

    A stale pythonw process is the one reason a brand-new UI could still lose
    annotations, and asking the user to find the window and relaunch it by hand
    is exactly the kind of friction that hides the fix.  The page polls
    /api/health after calling this and reloads when the new server answers.
    """
    if not _is_owner_session():
        return _error("仅本机可用", 403)
    raw_port = request.host.rsplit(":", 1)[-1] if ":" in request.host else "8765"
    try:
        port = int(raw_port)
    except ValueError:
        port = 8765
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe":
        windowless = exe.with_name("pythonw.exe")
        if windowless.exists():
            exe = windowless
    script = BASE_DIR / "app.py"
    # Spawn a tiny waiter: it sleeps while this process closes the socket, then
    # starts the new server on the same port (no second app window).
    waiter = (
        "import subprocess, sys, time\n"
        "time.sleep(1.6)\n"
        "subprocess.Popen(sys.argv[2:], cwd=sys.argv[1], close_fds=True)\n"
    )
    try:
        subprocess.Popen(
            [str(exe), "-c", waiter, str(BASE_DIR), str(exe), str(script), "--server-only", "--port", str(port)],
            cwd=str(BASE_DIR),
            close_fds=True,
        )
    except OSError as exc:
        return _error(f"无法重启应用：{exc}", 500)
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return _json({"ok": True, "port": port, "version": APP_VERSION})


@app.get("/favicon.svg")
def favicon_svg():
    icon = WEB_DIR / "favicon.svg"
    if icon.exists():
        response = send_from_directory(WEB_DIR, "favicon.svg", mimetype="image/svg+xml")
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response
    return ("", 204)


@app.get("/favicon.ico")
def favicon():
    """Windows taskbar / app windows want a real icon, not an SVG payload."""
    ico = WEB_DIR / "babeldoc.ico"
    if ico.exists():
        response = send_from_directory(WEB_DIR, "babeldoc.ico", mimetype="image/x-icon")
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response
    icon = WEB_DIR / "favicon.svg"
    if icon.exists():
        return send_from_directory(WEB_DIR, "favicon.svg", mimetype="image/svg+xml")
    return ("", 204)


# --------------------------------------------------------------------------- #
# Bootstrap / settings
# --------------------------------------------------------------------------- #
@app.get("/api/bootstrap")
def bootstrap():
    settings = config.public_settings()
    exe = _resolve_exe(settings)
    try:
        presets.ensure_seeded()
    except Exception:  # a broken preset folder must not block the app
        pass
    return _json(
        {
            "app": "BabelDOC Studio",
            "version": APP_VERSION,
            "public_shared": netguard.is_public_guest(),
            "providers": [
                {
                    "id": item["id"],
                    "name": item["name"],
                    "base_url": item["base_url"],
                    "models": item["models"],
                    "hint": item["hint"],
                    # Providers that document the thinking switch the
                    # 「模型推理」setting drives; the UI greys the row out
                    # elsewhere so nobody wonders why the toggle does nothing.
                    "thinking": bool(item.get("thinking")),
                }
                for item in providers.PRESETS
            ],
            "languages": LANGUAGES,
            "settings": settings,
            "first_run": not config.SETTINGS_FILE.exists(),
            "glossaries": glossary.list_glossaries(),
            "babeldoc": {
                "available": bool(exe),
                "path": exe or "",
                "version": runner.babeldoc_version(exe),
            },
        }
    )


@app.get("/api/billing")
def billing_index():
    """This identity's translation ledger; never returns another user's data."""
    data = billing.snapshot()
    uid = config.current_uid() or config.OWNER_UID
    activity: dict = {}
    try:
        for record in usage.snapshot():
            if str(record.get("uid") or "") == uid:
                activity = {
                    "requests": int(record.get("requests") or 0),
                    "jobs_started": int(record.get("jobs_started") or 0),
                    "first_seen": record.get("first_seen"),
                    "last_seen": record.get("last_seen"),
                    "days": record.get("days") or {},
                }
                break
    except Exception:
        activity = {}
    data.update({"ok": True, "activity": activity, "currency": "CNY"})
    return _json(data)


@app.post("/api/billing/budget")
def billing_budget():
    payload = request.get_json(silent=True) or {}
    try:
        budgets = billing.set_budget(payload.get("currency") or "CNY", payload.get("amount"))
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"ok": True, "budget": budgets})


@app.post("/api/settings")
def save_settings():
    payload = request.get_json(silent=True) or {}
    if "price_mode" in payload:
        payload["price_mode"] = "manual" if payload["price_mode"] == "manual" else "auto"
    saved = config.save_public(payload)
    return _json({"settings": saved})


@app.get("/api/pricing")
def get_pricing():
    """Best available price for the settings panel, plus sync status."""
    provider = (request.args.get("provider") or "").strip()
    model = (request.args.get("model") or "").strip()
    return _json(pricing_sync.describe(provider, model))


@app.post("/api/pricing/refresh")
def refresh_pricing():
    """Fetch the source(s) that can answer this provider, then return the price.

    A DeepSeek refresh only touches the official docs page; the larger catalog
    is fetched only for providers that need it.  The background job still does
    a full refresh twice a day.
    """
    payload = request.get_json(silent=True) or {}
    provider = (payload.get("provider") or request.args.get("provider") or "").strip()
    model = (payload.get("model") or request.args.get("model") or "").strip()
    sources = pricing_sync.sources_for_provider(provider) if provider else None
    pricing_sync.refresh(force=True, providers=sources)
    return _json(pricing_sync.describe(provider, model))


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #
@app.post("/api/pick")
def pick_files():
    if not _is_owner_session():
        return _error("仅主人本机或 Tailscale 设备可用", 403)
    payload = request.get_json(silent=True) or {}
    mode = payload.get("mode", "files")
    try:
        paths = _pick_native(mode, payload.get("title", ""))
    except RuntimeError as exc:
        return _error(str(exc), 500)
    if mode == "dir":
        return _json({"paths": paths})
    return _json({"files": [pdfinfo.inspect(p) for p in paths]})


@app.post("/api/inspect")
def inspect_paths():
    if not _is_owner_session():
        return _error("仅主人本机或 Tailscale 设备可用", 403)
    payload = request.get_json(silent=True) or {}
    paths = payload.get("paths") or []
    return _json({"files": [pdfinfo.inspect(p) for p in paths if Path(p).exists()]})


@app.post("/api/upload")
def upload_files():
    uploaded = request.files.getlist("files")
    if not uploaded:
        return _error("没有收到文件")
    folder = config.UPLOAD_DIR / uuid.uuid4().hex[:10]
    folder.mkdir(parents=True, exist_ok=True)
    infos = []
    for item in uploaded:
        name = Path(item.filename or "document.pdf").name
        if not name.lower().endswith(".pdf"):
            continue
        target = folder / name
        index = 2
        while target.exists():
            target = folder / f"{Path(name).stem} ({index}).pdf"
            index += 1
        item.save(target)
        infos.append(pdfinfo.inspect(target))
    if not infos:
        return _error("只支持 PDF 文件")
    return _json({"files": infos})


# --------------------------------------------------------------------------- #
# Glossaries
# --------------------------------------------------------------------------- #
@app.get("/api/glossaries")
def get_glossaries():
    return _json({"glossaries": glossary.list_glossaries()})


@app.get("/api/glossaries/<name>")
def get_glossary(name: str):
    item = glossary.get_glossary(name)
    if not item:
        return _error("术语库不存在", 404)
    return _json(item)


@app.post("/api/glossaries")
def save_glossary():
    payload = request.get_json(silent=True) or {}
    name = payload.get("name") or ""
    entries = payload.get("entries") or []
    if not name.strip():
        return _error("请填写术语库名称")
    if not entries:
        return _error("请至少添加一条术语")
    result = glossary.write_glossary(name, entries)
    return _json(result)


@app.post("/api/glossaries/import")
def import_glossary():
    uploaded = request.files.get("file")
    if not uploaded:
        return _error("没有收到文件")
    result = glossary.import_csv(uploaded.filename or "imported.csv", uploaded.read())
    return _json(result)


# --------------------------------------------------------------------------- #
# Preset glossaries
# --------------------------------------------------------------------------- #
@app.get("/api/presets")
def preset_index():
    return _json({"presets": presets.list_presets()})


@app.post("/api/presets/install")
def preset_install():
    payload = request.get_json(silent=True) or {}
    try:
        info = presets.install(str(payload.get("id") or ""))
    except ValueError as exc:
        return _error(str(exc), 400)
    except OSError as exc:
        return _error(f"无法写入术语库：{exc}", 500)
    return _json(
        {
            "glossary": info,
            "glossaries": glossary.list_glossaries(),
            "presets": presets.list_presets(),
        }
    )


@app.delete("/api/glossaries/<name>")
def remove_glossary(name: str):
    ok = glossary.delete_glossary(name)
    return _json({"deleted": ok})


# --------------------------------------------------------------------------- #
# Jobs
# --------------------------------------------------------------------------- #
def _normalize_job_payload(payload: dict) -> tuple[dict, list[str]]:
    settings = config.public_settings()
    provider_id = payload.get("provider") or settings.get("active_provider") or "zhipu"
    provider_state = (settings.get("providers") or {}).get(provider_id, {})
    preset = providers.get_preset(provider_id)

    lang_in = payload.get("lang_in") or "en"
    lang_out = payload.get("lang_out") or "zh"
    if provider_id == "google_free":
        host = (request.host if has_request_context() else "") or payload.get("_host") or "127.0.0.1:8765"
        port = host.rsplit(":", 1)[-1] if ":" in host else "8765"
        if not port.isdigit():
            port = "8765"
        base_url = f"http://127.0.0.1:{port}/api/google/v1/{lang_out}"
        model = "google-translate"
        api_key = "google-free"
    else:
        base_url = (payload.get("base_url") or provider_state.get("base_url") or preset["base_url"]).strip()
        model = (payload.get("model") or provider_state.get("model") or (preset["models"][0] if preset["models"] else "")).strip()
        api_key = (
            payload.get("api_key")
            or provider_state.get("api_key")
            or config.provider_api_key(provider_id)
            or ""
        ).strip()
        if provider_id == "ollama" and not api_key:
            api_key = "ollama"

    files = [str(Path(p)) for p in payload.get("files") or [] if Path(p).exists()]
    glossary_ids = payload.get("glossary_ids") or []
    page_mode = payload.get("page_mode") or "all"
    page_range = (payload.get("page_range") or "").strip()

    thinking_mode = str(
        payload.get("thinking_mode") or settings.get("thinking_mode") or "off"
    ).strip().lower()
    if thinking_mode not in runner.THINKING_MODES:
        thinking_mode = "auto"
    try:
        workers = int(payload.get("pool_workers") or settings.get("pool_workers") or 8)
    except (TypeError, ValueError):
        workers = 8
    workers = max(1, min(workers, runner.MAX_POOL_WORKERS))
    if provider_id == "google_free":
        # The free endpoint throttles hard; more workers only produce 429s.
        workers = min(workers, 2)

    # Auto term extraction is a whole extra model round trip per page (measured
    # on a 4-page paper: 24 s and ~7k tokens — as expensive as translating the
    # document).  Its only products are the in-run glossary and the CSV, so when
    # the user does not want the CSV it is skipped: the curated 术语库 (if any)
    # still drives terminology consistency.
    auto_glossary = bool(payload.get("auto_glossary", True)) and provider_id != "google_free"
    save_glossary = bool(payload.get("save_glossary", True)) and provider_id != "google_free"
    if not save_glossary:
        auto_glossary = False

    cfg = {
        "provider": provider_id,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "lang_in": lang_in,
        "lang_out": lang_out,
        "page_mode": page_mode,
        "page_range": page_range,
        "dual_mode": payload.get("dual_mode") or "side",
        "glossary_paths": glossary.resolve_paths(glossary_ids),
        "auto_glossary": auto_glossary,
        "save_glossary": save_glossary,
        "skip_references": bool(payload.get("skip_references", True)),
        "reference_page": payload.get("reference_page") or "",
        "output_dir": str(Path(payload.get("output_dir") or config.default_output_dir())),
        "watermark": payload.get("watermark") or "no_watermark",
        "open_when_done": bool(payload.get("open_when_done", True)),
        "qps": min(int(payload.get("qps") or 4), 2) if provider_id == "google_free" else int(payload.get("qps") or 4),
        "pool_workers": workers,
        "thinking_mode": thinking_mode,
        "custom_prompt": payload.get("custom_prompt") or "",
        "price_input": payload.get("price_input") or "",
        "price_output": payload.get("price_output") or "",
        "price_currency": payload.get("price_currency") or "",
        "price_mode": "manual" if payload.get("price_mode") == "manual" else "auto",
        "skip_scanned": bool(payload.get("skip_scanned", False)),
        "ocr_workaround": bool(payload.get("ocr_workaround", False)),
        "compat_first": bool(payload.get("compat_first", False)),
        "term_model": (payload.get("term_model") or "").strip(),
        "term_model_enabled": bool(payload.get("term_model_enabled", False)) and provider_id != "google_free",
        "google_free": provider_id == "google_free",
    }
    # Anonymous public visitors may bring their own cloud API endpoint, but
    # must not turn translation into a request to loopback/LAN/Tailscale.
    if netguard.is_public_guest() and provider_id != "google_free":
        try:
            netguard.assert_provider_url(cfg["base_url"])
        except ValueError as exc:
            raise _JobStartError(str(exc), 400) from exc
    return cfg, files


class _JobStartError(Exception):
    """A job start the user has to fix (mapped to a 4xx with a clear message)."""

    def __init__(self, message: str, status: int = 400, code: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def _start_job(payload: dict, *, owner_uid: str | None = None, batch_id: str = ""):
    """Validate a translation request and start it.

    Shared by ``POST /api/jobs`` and the Zotero ``mode: "translate"`` open, so
    the two entry points cannot drift in what they accept or which message a
    missing provider produces.
    """
    cfg, files = _normalize_job_payload(payload)
    if not files:
        raise _JobStartError("请先添加至少一个 PDF 文件")
    if not cfg["base_url"]:
        raise _JobStartError("请填写 API 地址", code="provider_not_configured")
    if not cfg["model"]:
        raise _JobStartError("请填写模型名称", code="provider_not_configured")
    if not cfg["api_key"]:
        raise _JobStartError("请填写 API Key", code="provider_not_configured")
    if cfg["page_mode"] == "custom" and not cfg["page_range"]:
        raise _JobStartError("请输入页面范围，例如 1-5,8")
    exe = _resolve_exe(config.public_settings())
    if not exe:
        raise _JobStartError(
            "没有找到 babeldoc 命令，请先安装 BabelDOC（uv tool install babeldoc）",
            code="provider_not_configured",
        )

    # Keep earlier results visible in the library if the output folder changes.
    try:
        folder = str(Path(cfg["output_dir"]).resolve())
        if folder not in library.watched_dirs():
            library.add_dir(folder)
    except (OSError, ValueError):
        pass

    try:
        job = manager.start(
            cfg,
            files,
            exe,
            owner_uid=owner_uid or config.current_uid() or config.OWNER_UID,
            batch_id=batch_id,
        )
    except RuntimeError as exc:
        raise _JobStartError(str(exc), status=409, code="job_running") from exc
    if has_request_context():
        usage.record(getattr(g, "uid", None), job_started=True)
    elif owner_uid:
        usage.record(owner_uid, job_started=True)
    return job


def _start_batch_item(batch: dict, item: dict, _index: int = 0):
    """Start one queued paper under the identity that created the batch."""
    uid = str(batch.get("uid") or config.OWNER_UID)
    token = config.set_uid(uid)
    try:
        payload = dict(batch.get("payload") or {})
        payload["files"] = [item["path"]]
        payload["_host"] = batch.get("host") or ""
        return _start_job(payload, owner_uid=uid, batch_id=batch["id"])
    finally:
        config.reset_uid(token)


batch_manager.attach(_start_batch_item, manager.cancel)


@app.post("/api/jobs")
def start_job():
    payload = request.get_json(silent=True) or {}
    try:
        job = _start_job(payload)
    except _JobStartError as exc:
        return _error(exc.message, exc.status)
    return _json({"job": job.snapshot(0)})


def _batch_for_request(batch_id: str) -> dict | None:
    batch = batch_manager.get(batch_id)
    if not batch:
        return None
    uid = str(config.current_uid() or config.OWNER_UID)
    if str(batch.get("uid") or config.OWNER_UID) != uid:
        return None
    return batch


@app.post("/api/batches")
def start_batch():
    payload = request.get_json(silent=True) or {}
    raw_files = payload.get("files") or []
    files: list[str] = []
    seen: set[str] = set()
    for raw in raw_files if isinstance(raw_files, list) else []:
        if not isinstance(raw, str) or not raw.strip():
            continue
        path = Path(raw).expanduser()
        try:
            key = str(path.resolve())
        except OSError:
            continue
        if key in seen or path.suffix.lower() != ".pdf" or not path.is_file():
            continue
        seen.add(key)
        files.append(key)
    if not files:
        return _error("请先添加至少一个 PDF 文件", 400)
    if batch_manager.active() or (
        manager.current and manager.current.status in {"queued", "running"}
    ):
        return _error("已有翻译任务在运行，请先等待完成或取消。", 409)
    # Validate the shared translation settings before creating a queue, so a
    # missing model/key is a single clear error instead of N failed items.
    try:
        cfg, _ = _normalize_job_payload({**payload, "files": files[:1]})
        if not cfg["base_url"]:
            raise _JobStartError("请填写 API 地址", code="provider_not_configured")
        if not cfg["model"]:
            raise _JobStartError("请填写模型名称", code="provider_not_configured")
        if not cfg["api_key"]:
            raise _JobStartError("请填写 API Key", code="provider_not_configured")
        if cfg["page_mode"] == "custom" and not cfg["page_range"]:
            raise _JobStartError("请输入页面范围，例如 1-5,8")
        if not _resolve_exe(config.public_settings()):
            raise _JobStartError(
                "没有找到 babeldoc 命令，请先安装 BabelDOC（uv tool install babeldoc）",
                code="provider_not_configured",
            )
    except _JobStartError as exc:
        return _error(exc.message, exc.status)
    uid = str(config.current_uid() or config.OWNER_UID)
    try:
        batch = batch_manager.create(payload, files, uid, request.host or "")
    except RuntimeError as exc:
        return _error(str(exc), 409)
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"batch": batch})


@app.get("/api/batches/current")
def current_batch():
    batch = batch_manager.current()
    if not batch or str(batch.get("uid") or config.OWNER_UID) != str(
        config.current_uid() or config.OWNER_UID
    ):
        return _json({"batch": None})
    return _json({"batch": batch_manager.snapshot(batch["id"])})


@app.get("/api/batches/<batch_id>")
def batch_state(batch_id: str):
    if not _batch_for_request(batch_id):
        return _error("批量任务不存在", 404)
    return _json({"batch": batch_manager.snapshot(batch_id)})


@app.post("/api/batches/<batch_id>/cancel")
def cancel_batch(batch_id: str):
    if not _batch_for_request(batch_id):
        return _error("批量任务不存在", 404)
    if not batch_manager.cancel(batch_id):
        return _error("批量任务已经结束", 409)
    return _json({"cancelled": True, "batch": batch_manager.snapshot(batch_id)})


@app.get("/api/jobs/<job_id>")
def job_state(job_id: str):
    job = manager.get(job_id)
    if not job:
        return _error("任务不存在", 404)
    cursor = int(request.args.get("cursor") or 0)
    return _json(job.snapshot(cursor))


@app.get("/api/jobs/current")
def current_job_state():
    """Small status snapshot for the library and reader's progress indicator."""
    job = manager.current
    return _json({"job": job.snapshot(job.seq) if job else None})


@app.post("/api/jobs/<job_id>/cancel")
def cancel_job(job_id: str):
    job = manager.get(job_id)
    if not job:
        return _error("任务不存在", 404)
    ok = manager.cancel(job_id)
    if not ok:
        return _error("任务已经结束", 409)
    return _json({"cancelled": True})


# --------------------------------------------------------------------------- #
# Library (translated results) and reader annotations
# --------------------------------------------------------------------------- #
@app.get("/api/library")
def library_index():
    query = (request.args.get("q") or "").strip().lower()
    sort = request.args.get("sort") or "recent"
    items = library.scan()
    if query:
        items = [
            item
            for item in items
            if query in item["name"].lower()
            or any(query in file["name"].lower() for file in item["files"])
        ]
    if sort == "name":
        items.sort(key=lambda item: item["name"].lower())
    elif sort == "size":
        items.sort(key=lambda item: item["size"], reverse=True)
    return _json(
        {
            "items": items,
            "dirs": library.watched_dirs(),
            "extra_dirs": library.extra_dirs(),
            "collections": library.collections(),
        }
    )


@app.get("/api/library/thumb")
def library_thumb():
    target = _allowed_file(request.args.get("path", ""), (".pdf",))
    if not target:
        return _error("文件不可用", 404)
    try:
        width = max(120, min(1200, int(request.args.get("w") or 420)))
    except ValueError:
        width = 420
    data = library.thumbnail(target, width)
    if not data:
        return _error("无法生成缩略图", 404)
    response = Response(data, mimetype="image/png")
    response.headers["Cache-Control"] = "private, max-age=600"
    return response


@app.get("/api/file")
def serve_document():
    target = _allowed_file(request.args.get("path", ""), (".pdf", ".csv"))
    if not target:
        return _error("文件不可用", 404)
    mimetype = "application/pdf" if target.suffix.lower() == ".pdf" else "text/csv"
    return send_file(
        target,
        mimetype=mimetype,
        conditional=True,
        download_name=target.name,
    )


# --------------------------------------------------------------------------- #
# Collections (paper groups inside the library)
# --------------------------------------------------------------------------- #
@app.get("/api/collections")
def get_collections():
    return _json({"collections": library.collections()})


@app.post("/api/collections")
def create_collection():
    payload = request.get_json(silent=True) or {}
    try:
        entry = library.create_collection(payload.get("name") or "")
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"collection": entry, "collections": library.collections()})


@app.post("/api/collections/<collection_id>")
def rename_collection(collection_id: str):
    payload = request.get_json(silent=True) or {}
    try:
        entry = library.rename_collection(collection_id, payload.get("name") or "")
    except FileNotFoundError as exc:
        return _error(str(exc), 404)
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"collection": entry, "collections": library.collections()})


@app.delete("/api/collections/<collection_id>")
def delete_collection(collection_id: str):
    try:
        library.delete_collection(collection_id)
    except FileNotFoundError as exc:
        return _error(str(exc), 404)
    return _json({"collections": library.collections()})


@app.post("/api/collections/assign")
def assign_collections():
    payload = request.get_json(silent=True) or {}
    item = str(payload.get("item") or "").strip()
    if not item:
        return _error("缺少要归类的条目", 400)
    ids = [str(value) for value in (payload.get("collections") or [])]
    return _json({"collections": library.assign_collections(item, ids)})


@app.post("/api/library/rename")
def library_rename():
    payload = request.get_json(silent=True) or {}
    folder = payload.get("dir") or ""
    if not _is_watched_folder(folder):
        return _error("文件夹不在资料库中", 400)
    try:
        result = library.rename(folder, payload.get("name") or "", payload.get("new_name") or "")
    except FileExistsError as exc:
        return _error(f"已存在同名文件：{exc}", 409)
    except FileNotFoundError as exc:
        return _error(str(exc), 404)
    except ValueError as exc:
        return _error(str(exc), 400)
    except OSError as exc:
        return _error(f"重命名失败：{exc}", 500)
    return _json(result)


@app.post("/api/library/delete")
def library_delete():
    payload = request.get_json(silent=True) or {}
    folder = payload.get("dir") or ""
    if not _is_watched_folder(folder):
        return _error("文件夹不在资料库中", 400)
    try:
        result = library.delete(folder, payload.get("name") or "")
    except FileNotFoundError as exc:
        return _error(str(exc), 404)
    except OSError as exc:
        return _error(f"删除失败：{exc}", 500)
    return _json(result)


@app.post("/api/library/dirs")
def library_add_dir():
    payload = request.get_json(silent=True) or {}
    try:
        dirs = library.add_dir(payload.get("path") or "")
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"dirs": dirs})


@app.delete("/api/library/dirs")
def library_remove_dir():
    payload = request.get_json(silent=True) or {}
    return _json({"dirs": library.remove_dir(payload.get("path") or "")})


@app.get("/api/annotations")
def get_annotations():
    target = _allowed_file(request.args.get("path", ""), (".pdf",))
    if not target:
        return _error("文件不可用", 404)
    with zotero_marks.lock:
        data = annotations.load(target)
    if request.args.get("since", type=float) == data["updated"]:
        return _json({"unchanged": True})
    data["path"] = str(target)
    data["doc_id"] = annotations.document_id(target)
    return _json(data)


@app.post("/api/annotations")
def save_annotations():
    payload = request.get_json(silent=True) or {}
    target = _allowed_file(payload.get("path", ""), (".pdf",))
    if not target:
        return _error("文件不可用", 404)
    try:
        data = zotero_marks.viewer_save(target, payload)
    except ValueError as exc:
        return _error(str(exc))
    except OSError as exc:
        return _error(str(exc), 500)
    data["path"] = str(target)
    data["doc_id"] = annotations.document_id(target)
    return _json(data)


@app.post("/api/annotations/export")
def export_annotations_pdf():
    """Write the reader's highlights and notes into a shareable PDF copy."""
    payload = request.get_json(silent=True) or {}
    target = _allowed_file(payload.get("path", ""), (".pdf",))
    if not target:
        return _error("文件不可用", 404)
    items = payload.get("items")
    if items is None:
        items = annotations.load(target)["items"]
    try:
        result = pdfexport.export(target, items)
    except OSError:
        # A read-only output folder must not cost the user their notes.
        fallback = config.APP_DIR / "exports" / pdfexport.default_target(target).name
        try:
            result = pdfexport.export(target, items, fallback)
        except Exception as exc:
            return _error(f"导出失败：{exc}", 500)
    except Exception as exc:
        return _error(f"导出失败：{exc}", 500)
    result["name"] = Path(result["path"]).name
    return _json(result)


@app.get("/api/annotations/pdf")
def read_annotations_pdf():
    """Annotations already embedded in a PDF (e.g. shared from another machine)."""
    target = _allowed_file(request.args.get("path", ""), (".pdf",))
    if not target:
        return _error("文件不可用", 404)
    try:
        items = pdfexport.read(target)
    except Exception as exc:
        return _error(f"无法读取 PDF 批注：{exc}", 500)
    return _json({"items": items, "count": len(items)})


# --------------------------------------------------------------------------- #
# Reader TOC + AI reading
# --------------------------------------------------------------------------- #
@app.get("/api/reader/toc")
def reader_toc():
    target = _allowed_file(request.args.get("path", ""), (".pdf",))
    if not target:
        return _error("文件不可用", 404)
    force = (request.args.get("force") or "").strip().lower() in {
        "1", "true", "yes", "on",
    }
    try:
        data = toc_reader.read_toc(target, force=force)
    except FileNotFoundError:
        return _error("文件不存在", 404)
    except Exception as exc:
        return _error(f"目录识别失败：{exc}", 500)
    return _json(data)


@app.post("/api/reader/ask")
def reader_ask():
    payload = request.get_json(silent=True) or {}
    target = _allowed_file(payload.get("path", ""), (".pdf",))
    if not target:
        return _error("文件不可用", 404)
    question = str(payload.get("question") or "").strip()
    if not question:
        return _error("请输入问题", 400)
    quote = payload.get("quote")
    if not isinstance(quote, dict):
        quote = None
    history = payload.get("history")
    if not isinstance(history, list):
        history = []
    provider = payload.get("provider")
    if not isinstance(provider, (dict, str)):
        provider = None
    images = payload.get("images")
    try:
        if images:
            result = ai_reader.answer(
                str(target),
                question,
                quote,
                history,
                provider,
                images=ai_reader.parse_image_payloads(images),
            )
        else:
            # No images: exactly the pre-image call chain (5 positional args).
            result = ai_reader.answer(str(target), question, quote, history, provider)
    except ai_reader.ReaderError as exc:
        return _error(str(exc), exc.status)
    except Exception as exc:
        return _error(f"AI 助读失败：{exc}", 500)
    return _json(result)


@app.get("/api/ai/status")
def ai_status():
    providers_status = ai_reader.detect_providers()
    return _json(
        {
            "providers": providers_status,
            "configured": config.public_ai_settings(),
            "default": ai_reader.default_provider(providers_status),
        }
    )


@app.get("/api/ai/settings")
def ai_settings_get():
    return _json(config.public_ai_settings())


@app.post("/api/ai/settings")
def ai_settings_save():
    payload = request.get_json(silent=True) or {}
    try:
        return _json(config.save_ai_settings(payload))
    except Exception as exc:
        return _error(f"保存 AI 设置失败：{exc}", 500)


# --------------------------------------------------------------------------- #
# System integration
# --------------------------------------------------------------------------- #
@app.post("/api/open")
def open_path():
    if not _is_owner_session():
        return _error("仅主人本机或 Tailscale 设备可用", 403)
    payload = request.get_json(silent=True) or {}
    target = Path(payload.get("path") or "")
    if not target.exists():
        return _error("路径不存在", 404)
    try:
        if target.is_dir():
            os.startfile(str(target))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["explorer", "/select,", str(target)])
    except Exception as exc:
        return _error(f"无法打开：{exc}", 500)
    return _json({"ok": True})


@app.post("/api/test-connection")
def test_connection():
    payload = request.get_json(silent=True) or {}
    base_url = (payload.get("base_url") or "").strip().rstrip("/")
    api_key = (payload.get("api_key") or "").strip()
    if not api_key:
        # The panel no longer receives the key, so "test" without typing means
        # "test the stored one".
        provider_id = (payload.get("provider") or "").strip()
        if not provider_id:
            provider_id = str(config.load_raw().get("active_provider") or "")
        api_key = config.provider_api_key(provider_id)
    model = (payload.get("model") or "").strip()
    if not base_url or not model:
        return _error("请先填写 API 地址与模型")
    if netguard.is_public_guest():
        try:
            netguard.assert_provider_url(base_url)
        except ValueError as exc:
            return _error(str(exc), 400)
    body = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 1,
            "temperature": 0,
        }
    ).encode("utf-8")
    request_obj = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}" if api_key else "",
        },
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(request_obj, timeout=25) as response:
            response.read(200)
        return _json(
            {"ok": True, "latency_ms": int((time.time() - started) * 1000)}
        )
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        return _json(
            {"ok": False, "status": exc.code, "message": detail or str(exc)}, 200
        )
    except Exception as exc:
        return _json({"ok": False, "message": str(exc)}, 200)


# --------------------------------------------------------------------------- #
# Notes
# --------------------------------------------------------------------------- #
def _notes_payload() -> dict:
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else {}


@app.get("/api/notes")
def notes_index():
    category = request.args.get("category")
    if category is not None and not category.strip():
        category = None
    path = request.args.get("path")
    if path is not None and not path.strip():
        path = None
    return _json(
        notes.list_notes(
            query=request.args.get("q") or "",
            category_id=category,
            path=path,
        )
    )


@app.post("/api/notes")
def notes_create():
    payload = _notes_payload()
    try:
        note = notes.create_note(
            title=payload.get("title") or "",
            body=payload.get("body") or "",
            body_html=payload.get("body_html") or "",
            category_id=payload.get("category_id") or "",
            source=payload.get("source"),
        )
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"note": note})


@app.patch("/api/notes/<note_id>")
def notes_update(note_id: str):
    payload = _notes_payload()
    fields = {
        key: payload[key]
        for key in ("title", "body", "body_html", "category_id", "source")
        if key in payload
    }
    try:
        note = notes.update_note(note_id, **fields)
    except LookupError as exc:
        return _error(str(exc), 404)
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"note": note})


@app.delete("/api/notes/<note_id>")
def notes_delete(note_id: str):
    try:
        notes.delete_note(note_id)
    except LookupError as exc:
        return _error(str(exc), 404)
    return _json({"ok": True})


@app.post("/api/notes/categories")
def notes_create_category():
    payload = _notes_payload()
    try:
        category = notes.create_category(payload.get("name") or "")
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"category": category, "categories": notes.list_categories()})


@app.patch("/api/notes/categories/<category_id>")
def notes_rename_category(category_id: str):
    payload = _notes_payload()
    try:
        category = notes.rename_category(category_id, payload.get("name") or "")
    except LookupError as exc:
        return _error(str(exc), 404)
    except ValueError as exc:
        return _error(str(exc), 400)
    return _json({"category": category, "categories": notes.list_categories()})


@app.delete("/api/notes/categories/<category_id>")
def notes_delete_category(category_id: str):
    try:
        notes.delete_category(category_id)
    except LookupError as exc:
        return _error(str(exc), 404)
    return _json({"categories": notes.list_categories()})


@app.post("/api/notes/ai/polish")
def notes_ai_polish():
    """Rewrite a note (or an inline selection) with the configured AI provider."""
    payload = _notes_payload()
    provider = payload.get("provider")
    if not isinstance(provider, (dict, str)):
        provider = None
    try:
        result = ai_reader.rewrite_note(
            text=payload.get("text") or "",
            mode=payload.get("mode") or "polish",
            instruction=payload.get("instruction") or "",
            scope=payload.get("scope") or "note",
            title=payload.get("title") or "",
            provider=provider,
        )
    except ai_reader.ReaderError as exc:
        return _error(str(exc), exc.status)
    except Exception as exc:
        return _error(f"AI 帮写失败：{exc}", 500)
    return _json(result)


# --------------------------------------------------------------------------- #
# Zotero bridge (Zotero add-on -> local reader)
# --------------------------------------------------------------------------- #
def _zotero_payload() -> dict:
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else {}


def _zotero_request_payload() -> tuple[dict, tuple[str, bytes] | None]:
    """Read either the legacy JSON call or a remote add-on's PDF upload.

    Only loopback/owner callers could ever send a local ``path``.  The remote
    form carries metadata plus the actual PDF bytes; its Windows/macOS path
    never goes on the wire or into the server-side link registry.
    """
    if request.mimetype != "multipart/form-data":
        return _zotero_payload(), None
    raw = request.form.get("metadata") or "{}"
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise zotero.ZoteroError(
            "Zotero 上传的文献信息格式不正确。", code="invalid_metadata", status=400
        ) from exc
    if not isinstance(payload, dict):
        raise zotero.ZoteroError(
            "Zotero 上传的文献信息格式不正确。", code="invalid_metadata", status=400
        )
    upload = request.files.get("file")
    if upload is None:
        raise zotero.ZoteroError(
            "没有收到 Zotero 的 PDF 附件。", code="missing_file", status=400
        )
    return payload, (upload.filename or "paper.pdf", upload.read())


def _zotero_local_only():
    """Most write-back endpoints need the owner or a paired add-on.

    A paired guest keeps its own uid and data folder; the token only lets the
    external Zotero process speak for the same isolated workspace as its
    browser.  The browser cookie alone cannot poll deliveries or acknowledge
    attachments.
    """
    if _is_owner_session() or getattr(g, "zotero_plugin", False):
        return None
    return _error("仅限已连接的 Zotero 插件访问", 403)


def _zotero_web_allowed():
    """Endpoints used by a guest's own Zotero cards in the results library."""
    if not MULTIUSER or getattr(g, "uid", None):
        return None
    return _error("需要访客工作区", 403)


def _zotero_browser_url(next_path: str, force: bool = False) -> str:
    """A one-time browser hand-off for an external, paired Zotero process.

    The local desktop flow opens its own app window and never calls this.
    Uploads and token-authenticated add-on requests are the two remote signals.
    """
    if not (force or getattr(g, "zotero_plugin", False) or getattr(g, "zotero_uploaded", False)):
        return ""
    uid = getattr(g, "uid", None)
    if not uid:
        return ""
    try:
        return zotero_pairing.issue_login(uid, next_path)
    except zotero_pairing.PairingError:
        return ""


def _with_zotero_browser_url(result: dict, next_path: str) -> dict:
    browser_url = _zotero_browser_url(next_path)
    if browser_url:
        result["browser_url"] = browser_url
        result["remote"] = True
    return result


@app.get("/api/zotero/login")
def zotero_plugin_login():
    """Redeem the add-on's one-time ticket and redirect inside the app mount."""
    if not getattr(g, "zotero_login_ok", False):
        return _error("Zotero 登录链接无效或已过期", 403)
    next_path = str(request.args.get("next") or "/")
    if not zotero_pairing.valid_next_path(next_path):
        next_path = "/"
    # /api/zotero/login sits two levels below the app root. This relative
    # target works both at / and under the public /readpi/app/ mount without
    # nginx having to inject a prefix. Cookie Path is rewritten by nginx.
    return redirect("../../" + next_path.lstrip("/"), code=302)


def _zotero_pairing_disallowed() -> bool:
    """Never mint an owner-scoped code from the anonymous public mount."""
    return bool(netguard.is_public_guest() and _is_owner_session())


def _zotero_pairing_error(exc: zotero_pairing.PairingError):
    return _json({**exc.payload(), "error": exc.message}, exc.status)


@app.get("/api/zotero/integration")
def zotero_integration():
    """Small public-safe status used by the homepage install prompt.

    "connected" means this workspace has actually heard from its Zotero add-on
    (or, for the historical owner flow, already has its library snapshot).
    A website cannot inspect local desktop add-ons, so an installed-but-never-
    paired plugin necessarily still looks like "not connected" here.
    """
    uid = getattr(g, "uid", None)
    state = zotero_pairing.info(uid) if uid else {"paired": False, "token_count": 0, "connected": False}
    links = len(zotero.link_records())
    legacy_owner = bool(_is_owner_session() and (links or zotero_library.snapshot() is not None))
    connected = bool(state.get("connected") or legacy_owner)
    return _json(
        {
            "ok": True,
            "plugin": {
                "available": zotero.plugin_available(),
                "version": zotero.plugin_version(),
            },
            "connected": connected,
            "paired": bool(state.get("paired")),
            "token_count": int(state.get("token_count") or 0),
            "max_tokens": zotero_pairing.MAX_TOKENS_PER_UID,
            "link_count": links,
            "pairing_enabled": bool(MULTIUSER),
            "public_shared": netguard.is_public_guest(),
        }
    )


@app.post("/api/zotero/pair")
def zotero_pair():
    """Issue a connection code for the current browser's own workspace."""
    if not MULTIUSER:
        return _error("桌面版 ReadPI 自动发现本机 Zotero，无需连接码。", 400)
    if getattr(g, "zotero_plugin", False):
        return _error("请在 ReadPI 网页版中管理 Zotero 连接码。", 403)
    if _zotero_pairing_disallowed():
        return _error("公网入口不提供主人工作区连接码，请通过 Tailscale 私网地址连接。", 403)
    uid = getattr(g, "uid", None)
    try:
        issued = zotero_pairing.issue_token(uid or "")
    except zotero_pairing.PairingError as exc:
        return _zotero_pairing_error(exc)
    return _json({"ok": True, **issued})


@app.post("/api/zotero/pair/revoke")
def zotero_pair_revoke():
    """Invalidate all Zotero connections for this workspace."""
    if getattr(g, "zotero_plugin", False):
        return _error("请在 ReadPI 网页版中管理 Zotero 连接码。", 403)
    if _zotero_pairing_disallowed():
        return _error("请通过 Tailscale 私网地址管理主人工作区的连接码。", 403)
    uid = getattr(g, "uid", None)
    removed = zotero_pairing.revoke(uid) if uid else 0
    return _json({"ok": True, "removed": removed})
    return None


def _viewer_url(path: str, page: int = 0, pages: int = 0, origin: str = "zotero") -> str:
    query = {"path": path, "from": origin}
    if page:
        query["page"] = int(page)
    if pages:
        query["pages"] = int(pages)
    return "/viewer?" + urllib.parse.urlencode(query)


def _request_port() -> str:
    port = request.host.rsplit(":", 1)[-1] if ":" in request.host else "8765"
    return port if port.isdigit() else "8765"


def _open_app_window(url: str, size: str = "1240,960") -> None:
    """Open a local app window for a URL an endpoint just returned."""
    absolute = f"http://127.0.0.1:{_request_port()}{url}"
    threading.Timer(0.15, lambda: _open_window(absolute, size)).start()


def _open_reader_window(url: str) -> None:
    """Open a dedicated app window for a Zotero-requested document."""
    _open_app_window(url, "1440,1000")


def _same_file(left: str, right: str) -> bool:
    try:
        return os.path.normcase(os.path.abspath(str(left))) == os.path.normcase(
            os.path.abspath(str(right))
        )
    except (OSError, ValueError):
        return False


TRANSLATE_NOT_CONFIGURED = "请先在 ReadPI 中配置翻译服务（API Key）"


@app.post("/api/zotero/open")
def zotero_open():
    """Import a Zotero attachment (once), then read it, prepare or translate it."""
    denied = _zotero_web_allowed()
    if denied:
        return denied
    try:
        payload, upload = _zotero_request_payload()
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)
    g.zotero_uploaded = upload is not None
    mode = str(payload.get("mode") or "read").strip().lower()
    if mode == "prepare":
        return _zotero_prepare(payload, upload)
    if mode == "translate":
        return _zotero_translate(payload, upload)
    if mode != "read":
        return _error("不支持的模式，请使用 read、prepare 或 translate", 400)
    try:
        result = zotero.open_link(payload, upload=upload)
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)
    result["url"] = _viewer_url(
        result["path"], result.get("page") or 1, result.get("pages") or 0
    )
    if payload.get("open_window", True) is not False and _is_owner_session():
        _open_reader_window(result["url"])
    return _json(_with_zotero_browser_url(result, result["url"]))


def _zotero_prepare(payload: dict, upload: tuple[str, bytes] | None = None):
    """Import the attachment and hand the library page a translation draft.

    The library's 翻译 button must open the translation page with the PDF
    already loaded so the user can check the settings and press start himself,
    so this mode never starts a job and never needs a provider configuration.
    """
    try:
        record, _copied = zotero.import_attachment(payload, upload=upload)
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)
    link_id = str(record.get("id") or "")
    imported_path = str(record.get("imported_path") or "")
    title = record.get("title") or Path(imported_path).stem
    url = "/?prepare=" + urllib.parse.quote(imported_path, safe="")
    if payload.get("open_window") is True and _is_owner_session():
        _open_app_window(url)
    return _json(
        _with_zotero_browser_url(
            {
                "ok": True,
                "mode": "prepare",
                "link_id": link_id,
                "path": imported_path,
                "title": title,
                "url": url,
            },
            url,
        )
    )


def _zotero_translate(payload: dict, upload: tuple[str, bytes] | None = None):
    """Import the attachment, then translate it with the app's saved settings."""
    try:
        record, _copied = zotero.import_attachment(payload, upload=upload)
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)
    link_id = str(record.get("id") or "")
    imported_path = str(record.get("imported_path") or "")
    title = record.get("title") or Path(imported_path).stem

    # Reuse the running job when it is already translating this very file: the
    # user double-clicked, or Zotero retried; a second job would be refused.
    current = manager.current
    if current is not None and current.status in {"queued", "running"}:
        if any(_same_file(path, imported_path) for path in current.files):
            return _json(
                _with_zotero_browser_url(
                    {
                        "ok": True,
                        "mode": "translate",
                        "link_id": link_id,
                        "job_id": current.id,
                        "url": f"/?job={current.id}",
                        "title": title,
                        "already_running": True,
                        "message": f"已有翻译任务在运行：{title}",
                    },
                    f"/?job={current.id}",
                )
            )
        return _error("已有翻译任务在运行，请先等待完成或取消。", 409)

    try:
        # Saved settings first, exactly like the home page's "开始翻译"; no
        # half-started job when the provider is not configured yet.
        job = _start_job({**config.public_settings(), "files": [imported_path]})
    except _JobStartError as exc:
        if exc.code == "provider_not_configured":
            return _json(
                {
                    "ok": False,
                    "error": TRANSLATE_NOT_CONFIGURED,
                    "code": "provider_not_configured",
                },
                400,
            )
        return _json(
            {"ok": False, "error": exc.message, "code": exc.code or "job_error"},
            exc.status,
        )

    url = f"/?job={job.id}"
    if payload.get("open_window", True) is not False and _is_owner_session():
        _open_app_window(url)
    return _json(
        _with_zotero_browser_url(
            {
                "ok": True,
                "mode": "translate",
                "link_id": link_id,
                "job_id": job.id,
                "url": url,
                "title": title,
                "already_running": False,
                "message": f"已开始翻译：{title}",
            },
            url,
        )
    )


@app.post("/api/zotero/position")
def zotero_position():
    """The reader reports where it is, so Zotero can resume there later."""
    denied = _zotero_local_only()
    if denied:
        return denied
    payload = _zotero_payload()
    target = _allowed_file(payload.get("path", ""), (".pdf",))
    if not target:
        return _error("文件不可用", 404)
    try:
        summary = zotero.report_position(
            target, payload.get("page"), payload.get("pages")
        )
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)
    return _json({"ok": bool(summary), "link": summary})


@app.get("/api/zotero/status")
def zotero_status():
    denied = _zotero_local_only()
    if denied:
        return denied
    try:
        return _json(zotero.status())
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)


@app.post("/api/zotero/annotations")
def zotero_annotations():
    denied = _zotero_local_only()
    if denied:
        return denied
    payload = _zotero_payload()
    for path, info in zotero_marks.documents():
        if info["artifact_id"] != payload.get("artifact_id"):
            continue
        if info["zotero_attachment_key"] != payload.get("attachment_key") or not _allowed_file(str(path), (".pdf",)):
            return _error("译文附件已变化", 409)
        try:
            changes = zotero_marks.exchange(path, info["artifact_id"], payload["items"])
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            return _error(f"无法同步批注：{exc}")
        return _json({"ok": True, "changes": changes})
    return _error("译文版本已变化", 409)


@app.get("/api/zotero/deliveries")
def zotero_deliveries():
    """Finished translations waiting for the Zotero add-on to upload."""
    denied = _zotero_local_only()
    if denied:
        return denied
    retry_failed = str(request.args.get("retry") or "").lower() in {"1", "true", "yes"}
    try:
        result = zotero.pending_deliveries(request.args.get("variants"), retry_failed)
        if request.args.get("annotations") == "1":
            result["documents"] = [info for _, info in zotero_marks.documents()]
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)
    return _json(result)


@app.get("/api/zotero/artifact")
def zotero_artifact():
    """Stream one generated translation PDF to the add-on for import."""
    denied = _zotero_local_only()
    if denied:
        return denied
    try:
        path, meta = zotero.delivery_artifact(
            request.args.get("link_id") or "",
            request.args.get("variant") or "",
            request.args.get("artifact_id") or "",
        )
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)
    response = send_file(
        path,
        mimetype="application/pdf",
        as_attachment=False,
        download_name=meta["filename"],
        conditional=True,
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-ReadPI-Artifact-Id"] = meta["artifact_id"]
    return response


@app.post("/api/zotero/delivery/ack")
def zotero_delivery_ack():
    """The add-on reports local import and successful Zotero cloud sync."""
    denied = _zotero_local_only()
    if denied:
        return denied
    try:
        return _json(zotero.acknowledge_delivery(_zotero_payload()))
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)


@app.post("/api/zotero/library")
def zotero_library_push():
    """Store the add-on's Zotero library snapshot (collections + papers)."""
    denied = _zotero_local_only()
    if denied:
        return denied
    try:
        return _json(zotero_library.store(_zotero_payload()))
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)


@app.get("/api/zotero/library")
def zotero_library_view():
    """The Zotero collection tree joined with BabelDOC's reading state."""
    denied = _zotero_web_allowed()
    if denied:
        return denied
    try:
        return _json(zotero_library.payload())
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)


@app.get("/api/zotero/thumb")
def zotero_thumb():
    """Thumbnail for a Zotero item; only paths the stored snapshot names."""
    denied = _zotero_web_allowed()
    if denied:
        return denied
    try:
        width = max(120, min(1200, int(request.args.get("w") or 420)))
    except ValueError:
        width = 420
    target = zotero_library.attachment_path(
        request.args.get("library_id"),
        request.args.get("item_key"),
        request.args.get("attachment_key"),
    )
    if target is None or not target.is_file():
        return _error("文件不可用", 404)
    data = library.thumbnail(target, width)
    if not data:
        return _error("无法生成缩略图", 404)
    response = Response(data, mimetype="image/png")
    response.headers["Cache-Control"] = "private, max-age=600"
    return response


@app.post("/api/zotero/panel")
def zotero_panel():
    """Open an app window on ``/`` or ``/library`` (Zotero toolbar → 结果库)."""
    denied = _zotero_local_only()
    if denied:
        return denied
    payload = _zotero_payload()
    route = str(payload.get("route") or "library").strip()
    if route == "library":
        route = "/library?source=zotero"
    if route not in {"/", "/library", "/library?source=zotero"}:
        return _error("不支持的页面，请使用 / 或 /library", 400)
    remote = bool(payload.get("remote")) or bool(getattr(g, "zotero_plugin", False))
    if payload.get("open_window", True) is not False and _is_owner_session() and not remote:
        _open_app_window(route)
    result = {"ok": True, "route": route}
    browser_url = _zotero_browser_url(route, force=True) if remote else ""
    if browser_url:
        result["browser_url"] = browser_url
        result["remote"] = True
    return _json(result)


@app.get("/api/zotero/plugin.xpi")
def zotero_plugin_xpi():
    """Serve the add-on as an installable XPI (Zotero opens the MIME type)."""
    try:
        data, name = zotero.build_plugin_xpi()
    except zotero.ZoteroError as exc:
        return _json(exc.payload(), exc.status)
    response = Response(data, mimetype="application/x-xpinstall")
    response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
    response.headers["Cache-Control"] = "no-store"
    return response


# --------------------------------------------------------------------------- #
# In-app update check (GitHub Releases)
# --------------------------------------------------------------------------- #
def _update_local_only():
    """Checking/downloading is a local-desktop feature; other hosts get 403."""
    if request.remote_addr not in {"127.0.0.1", "::1"} or not _is_owner_session():
        return _error("仅本机可用", 403)
    return None


def _update_body() -> dict:
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else {}


def _update_offline_payload(message: str = update.SOFT_ERROR) -> dict:
    try:
        auto_check = update.prefs().get("auto_check", True)
    except Exception:
        auto_check = True
    return {
        "ok": False,
        "current": update.current_version(),
        "latest": "",
        "update_available": False,
        "skipped": False,
        "skip_version": "",
        "auto_check": auto_check,
        "release": None,
        "source": "none",
        "checked_at": 0.0,
        "stale": False,
        "error": message,
    }


@app.get("/api/update/check")
def update_check():
    """Newest release; ``force=1`` refreshes, ``cache_only=1`` never touches the net."""
    if not _is_owner_session():
        # A public guest should get a normal "not available" answer, not a
        # failed request on every page load. Updates are for the local/owner
        # installation only.
        return _json(_update_offline_payload("公网共享版不检查本机更新"))
    denied = _update_local_only()
    if denied:
        return denied
    force = request.args.get("force", "") in {"1", "true", "yes", "on"}
    cache_only = request.args.get("cache_only", "") in {"1", "true", "yes", "on"}
    try:
        payload = update.check(force=force, cache_only=cache_only)
    except Exception:
        try:
            payload = update.check(cache_only=True)
        except Exception:
            payload = _update_offline_payload()
    return _json(payload)


@app.get("/api/update/download/status")
def update_download_status():
    denied = _update_local_only()
    if denied:
        return denied
    try:
        state = update.download_state()
    except Exception as exc:
        return _error(f"无法读取下载状态：{exc}", 500)
    return _json({"ok": True, "download": state})


@app.post("/api/update/download")
def update_download():
    denied = _update_local_only()
    if denied:
        return denied
    asset = str(_update_body().get("asset") or "").strip()
    try:
        state = update.start_download(asset)
    except Exception as exc:
        return _error(f"下载失败：{exc}", 500)
    if state.get("state") == "error" and not state.get("asset"):
        return _error(state.get("error") or "没有可下载的安装包", 400)
    return _json({"ok": True, "download": state})


@app.post("/api/update/download/cancel")
def update_download_cancel():
    denied = _update_local_only()
    if denied:
        return denied
    try:
        state = update.cancel_download()
    except Exception as exc:
        return _error(f"无法取消下载：{exc}", 500)
    return _json({"ok": True, "download": state})


@app.post("/api/update/skip")
def update_skip():
    denied = _update_local_only()
    if denied:
        return denied
    version = _update_body().get("version", "")
    try:
        stored = update.set_skip_version(version)
    except Exception:
        stored = ""
    return _json({"ok": True, "skip_version": stored})


@app.post("/api/update/prefs")
def update_prefs():
    denied = _update_local_only()
    if denied:
        return denied
    body = _update_body()
    try:
        result = update.save_prefs(body)
    except Exception:
        result = update.prefs()
    return _json({"ok": True, "auto_check": bool(result.get("auto_check", True))})


# --------------------------------------------------------------------------- #
# Launcher
# --------------------------------------------------------------------------- #
def _free_port(preferred: int = 8765) -> int:
    for port in range(preferred, preferred + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _open_window(url: str, size: str = "1240,960") -> None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for exe in candidates:
        if Path(exe).exists():
            try:
                subprocess.Popen(
                    [exe, f"--app={url}", f"--window-size={size}", "--disable-features=Translate"],
                )
                return
            except OSError:
                continue
    webbrowser.open(url)


def _app_alive(port: int) -> bool:
    """Fast socket probe so a second launch just re-opens the existing app."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3) as sock:
            sock.settimeout(0.6)
            sock.sendall(b"GET /api/health HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
            data = b""
            while len(data) < 1024:
                chunk = sock.recv(512)
                if not chunk:
                    break
                data += chunk
                if b"BabelDOC Studio" in data:
                    return True
    except OSError:
        return False
    return False


def main() -> None:
    # pythonw.exe starts with no std streams; keep prints/logging harmless.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    args = sys.argv[1:]
    server_only = "--server-only" in args
    port = 8765
    for index, arg in enumerate(args):
        if arg == "--port" and index + 1 < len(args):
            try:
                port = int(args[index + 1])
            except ValueError:
                pass

    # Reuse a running instance instead of stacking servers on new ports.
    if not server_only:
        for candidate in range(8765, 8805):
            if _app_alive(candidate):
                _open_window(f"http://127.0.0.1:{candidate}/")
                return

    config.ensure_dirs()
    # Load the cached official-price table and refresh it twice a day.  This
    # must never block startup: the last good prices are used immediately.
    pricing_sync.start_background()
    port = _free_port(port)
    url = f"http://127.0.0.1:{port}/"
    # The Zotero add-on discovers this file to start the app when it is closed;
    # a failure must never stop the server (read-only profile etc.).
    try:
        zotero.write_launch_info(port, APP_VERSION)
    except Exception:
        pass

    from werkzeug.serving import make_server

    server = make_server("127.0.0.1", port, app, threaded=True)
    print(f"ReadPI running at {url}", flush=True)
    if not server_only:
        threading.Timer(0.8, lambda: _open_window(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopping…", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # keep a traceback even under pythonw (no console)
        import traceback

        try:
            config.APP_DIR.mkdir(parents=True, exist_ok=True)
            (config.APP_DIR / "last-error.log").write_text(
                traceback.format_exc(), encoding="utf-8"
            )
        except Exception:
            pass
        raise
