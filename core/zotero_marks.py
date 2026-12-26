"""Bidirectional PDF annotations for acknowledged Zotero deliveries only."""
import hashlib
import json
import re
import threading
import time
from pathlib import Path

from . import annotations, zotero

lock = threading.RLock()
colors = dict(yellow="#ffd54a", green="#74dc9e", blue="#7cc4ff", pink="#ff9ec7",
              orange="#ffb066", purple="#b79bff", teal="#4fd6c6", red="#ff8a80")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def documents():
    with zotero._lock:
        records = zotero._load_locked()["links"]
    for record in records.values():
        for variant, delivery in record["deliveries"].items():
            if delivery["state"] not in {"synced", "imported"} or not delivery["attachment_key"]:
                continue
            path = Path(record["artifacts"].get(variant, {}).get("path", ""))
            aid = delivery["artifact_id"]
            if not path.is_file() or zotero._delivery_identity(record["id"], variant, path) != aid:
                continue
            target = annotations._file(path)
            yield path, dict(artifact_id=aid, library_id=record["library_id"],
                             item_key=record["item_key"], variant=variant,
                             zotero_attachment_key=delivery["attachment_key"],
                             revision=str(target.stat().st_mtime_ns) if target.exists() else "0")


def native_key(aid, ident, page):
    # Stable during retries, even after a crash between Zotero save and ACK.
    alphabet = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"
    n = int(digest([aid, ident, page]), 16)
    return "".join(alphabet[(n >> (5*i)) & 31] for i in range(8))


def dimensions(pdf, page):
    p = pdf[page-1]
    if p.rotation:
        raise ValueError("旋转页面暂不支持自动同步")
    return p.cropbox.x0, p.mediabox.y1 - p.cropbox.y0


def project(pdf, item, page):
    left, top = dimensions(pdf, page)
    pos = {"pageIndex": page-1}
    kind = item["type"]
    color = colors.get(item["color"], item["color"])
    if kind == "highlight":
        if item["style"] not in ("marker", "crayon"):
            kind = "underline"
        pos["rects"] = [[left+r["x"], top-r["y"]-r["h"], left+r["x"]+r["w"], top-r["y"]]
                        for r in item["rects"] if r.get("page", item["page"]) == page]
        if not pos["rects"]:
            return None
    elif kind == "ink":
        if len(item["points"]) < 2:
            return None
        color = item["inkColor"]
        pos.update(width=item["width"], paths=[[v for p in item["points"]
                                                for v in (left+p["x"], top-p["y"])]])
    else:
        x, y = left+item["point"]["x"], top-item["point"]["y"]
        if kind == "text":
            color = item["inkColor"]
            size = item["fontSize"]
            pos.update(fontSize=size, rotation=0, rects=[[x, y-size*1.3, x+180, y]])
        else:
            pos["rects"] = [[x, y-22, x+22, y]]
    return dict(type=kind, color=color, comment=item["comment"], position=pos,
                text=item["text"] if kind in ("highlight", "underline") else "")


def read_native(pdf, z, old=None):
    pos = z["position"]
    page = int(pos["pageIndex"])+1
    if not 1 <= page <= len(pdf):
        raise ValueError("页码超出 PDF 范围")
    left, top = dimensions(pdf, page)
    kind = z["type"]
    now = time.time()
    item = dict(old or {}, page=page, type=kind, color=z["color"], comment=z["comment"],
                updated=now)
    if not old:
        item.update(id="zt-"+z["key"], created=now)
    if kind == "ink":
        item.update(inkColor=z["color"], width=pos["width"],
                    points=[dict(x=x-left, y=top-y) for path in pos["paths"]
                            for x, y in zip(path[::2], path[1::2])])
    else:
        boxes = [dict(page=page, x=x-left, y=top-b, w=a-x, h=b-y)
                 for x, y, a, b in pos["rects"]]
        if kind in ("highlight", "underline"):
            rest = [r for r in item.get("rects", []) if r.get("page", old["page"]) != page]
            item.update(type="highlight", style="underline" if kind == "underline" else "marker",
                        text=z["text"], ranges=[], rects=sorted(rest+boxes, key=lambda r:r.get("page",page)))
            item["page"] = min(r.get("page", page) for r in item["rects"])
        else:
            item.update(point=boxes[0], inkColor=z["color"], fontSize=pos.get("fontSize",18))
    return annotations._sanitize([item])[0]


def normalized(value):
    # Zotero serializes 12.0 as 12. Keep equivalent PDF coordinates identical.
    if isinstance(value, dict):
        return {k: normalized(v) for k,v in value.items()}
    if isinstance(value, list):
        return [normalized(v) for v in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def content(z):
    return digest({k:normalized(z[k]) for k in ("type", "color", "text", "comment", "position")})


def exchange(path, aid, incoming):
    import pymupdf
    with lock, pymupdf.open(path) as pdf:
        return merge(path, aid, incoming, pdf)


def merge(path, aid, incoming, pdf):
    # The ledger contains IDs and digests only. Missing entries on either side
    # never constitute permission to erase an annotation on the other side.
    ledger = zotero.data_dir() / "annotation-sync" / (aid+".json")
    links = json.loads(ledger.read_text()) if ledger.exists() else {}
    before = digest(links)
    doc = annotations.load(path)
    items = {i["id"]: i for i in doc["items"]}
    native = {z["key"]: z for z in incoming if re.fullmatch("[A-Z0-9]{8}", z["key"])
              and z["type"] in {"highlight","underline","ink","note","text"}}
    outgoing = []
    changed = False
    for key,z in native.items():
        if key in links:
            continue
        item = read_native(pdf,z)
        if item["id"] in items:
            continue
        items[item["id"]] = item
        links[key] = dict(id=item["id"], page=item["page"], z=content(z), r=digest(item))
        changed = True
    known = {(v["id"], v["page"]) for v in links.values()}
    for item in list(items.values()):
        pages = {r.get("page", item["page"]) for r in item["rects"]} or {item["page"]}
        for page in sorted(pages):
            if (item["id"],page) in known:
                continue
            key = native_key(aid,item["id"],page)
            if key not in links:
                links[key] = dict(id=item["id"],page=page)
    for key,link in list(links.items()):
        item = items.get(link["id"])
        z = native.get(key)
        if not item or (not z and link.get("z")):
            continue
        if z and content(z) == link.get("pending"):
            link["z"] = link.pop("pending")
        if z and content(z) != link.get("z"):
            if link.get("r") != digest(item):
                # Preserve concurrent ReadPI edits as a separate mark.
                copy = dict(item, id="copy-"+digest(item)[:24])
                items[copy["id"]] = copy
            projected = project(pdf,item,link["page"])
            if projected and projected["position"] == z["position"] and projected["type"] == z["type"]:
                updated = dict(item, comment=z["comment"], updated=time.time())
                if item["type"] == "highlight":
                    updated["text"] = z["text"]
                if projected["color"] != z["color"]:
                    updated["inkColor" if item["type"] in ("ink","text") else "color"] = z["color"]
                updated = annotations._sanitize([updated])[0]
            else:
                updated = read_native(pdf,z,item)
            items[item["id"]] = updated
            link.update(page=z["position"]["pageIndex"]+1, r=digest(updated), z=content(z))
            link.pop("pending",None)
            changed = True
            continue
        if link.get("r") == digest(item) and "pending" not in link:
            continue
        row = project(pdf,item,link["page"])
        if not row:
            continue
        link["r"] = digest(item)
        if z and content(z) == content(row):
            link.pop("pending",None)
            continue
        link["pending"] = content(row)
        page = link["page"]
        pos = row["position"]
        y = pos["rects"][0][3] if "rects" in pos else pos["paths"][0][1]
        offset = max(0, int(dimensions(pdf,page)[1]-y))
        outgoing.append(dict(row, key=key, pageLabel=str(page),
                             sortIndex=f"{page-1:05d}|000000|{offset:05d}"))
    if changed:
        if len(items)>annotations.MAX_ITEMS or len(items)<len(doc["items"]):
            raise ValueError("批注数量异常")
        annotations.save(path,list(items.values()))
    if digest(links) != before:
        ledger.parent.mkdir(exist_ok=True,parents=True)
        tmp = ledger.with_suffix(".tmp")
        tmp.write_text(json.dumps(links))
        tmp.replace(ledger)
    return outgoing


def viewer_save(path, payload):
    """Rebase browser changes on newer Zotero edits, including during typing."""
    with lock:
        items = payload.get("items") or []
        if not isinstance(payload.get("base"),list):
            return annotations.save(path,items)
        base = {i["id"]:i for i in annotations._sanitize(payload["base"])}
        local = {i["id"]:i for i in annotations._sanitize(items)}
        merged = {i["id"]:i for i in annotations.load(path)["items"]}
        for key,prev in base.items():
            if key not in local and merged.get(key)==prev:
                merged.pop(key)
        for key,item in local.items():
            prev = base.get(key)
            if prev == item:
                continue
            current = merged.get(key)
            if current and prev and current != prev and current != item:
                fields = {k for k in item if item[k]!=prev[k] and k!="updated"}
                if any(current[k] not in (prev[k], item[k]) for k in fields):
                    copy = dict(current, id="copy-"+digest(current)[:24])
                    merged[copy["id"]] = copy
                item = dict(current, **{k:item[k] for k in fields | {"updated"}})
            merged[key] = item
        if len(merged)>annotations.MAX_ITEMS:
            raise ValueError("批注数量超过限制")
        return annotations.save(path,list(merged.values()))
