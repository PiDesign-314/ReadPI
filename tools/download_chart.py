"""Render public release assets from gh api --paginate --slurp as a README chart."""
import json
import sys
from html import escape
from pathlib import Path

CATEGORIES = [
    ("Windows", "#2563eb"),
    ("Zotero", "#0d9488"),
    ("SHA-256", "#728298"),
    ("其他", "#b45309"),
]


def category(name):
    name = name.lower()
    if name.endswith(".sha256"):
        return 2
    if name.endswith(".xpi"):
        return 1
    if "windows" in name and name.endswith((".zip", ".exe", ".msi")):
        return 0
    return 3


def render(pages):
    rows = []
    for page in pages:
        for release in page:
            if release["draft"] or not release["published_at"]:
                continue
            counts = [0] * len(CATEGORIES)
            for asset in release["assets"]:
                counts[category(asset["name"])] += asset["download_count"]
            rows.append((release["published_at"], release["tag_name"], counts))
    if not rows:
        raise ValueError("No published releases")
    rows.sort(reverse=True)
    totals = [sum(column) for column in zip(*(row[2] for row in rows))]
    visible = rows[:10]
    peak = max(1, *(sum(row[2]) for row in visible))
    height = 100 + 48 * len(visible)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 {height}" width="860" height="{height}" role="img">',
        f'<title>ReadPI · 全部版本累计下载 {sum(totals):,} 次</title>',
        '<style>text{font-family:system-ui,sans-serif;fill:#1f2937;font-variant-numeric:tabular-nums}'
        '.muted{fill:#576679}.line{stroke:#d8dee4}.track{fill:#eff3f7}'
        '@media(prefers-color-scheme:dark){text{fill:#f0f6fc}.muted{fill:#aebdce}'
        '.line{stroke:#30363d}.track{fill:#212830}}</style>',
    ]

    def label(x, y, value, size=17, weight=500, extra=""):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}"{extra}>{escape(str(value))}</text>')

    label(8, 43, "累计下载", 18, 600)
    label(96, 45, f"{sum(totals):,}", 32, 700)
    legend = [(name, color, n) for (name, color), n in zip(CATEGORIES, totals) if n]
    for i, (name, color, n) in enumerate(legend):
        x = 252 + i * (600 // len(legend))
        svg.append(f'<circle cx="{x}" cy="36" r="7" fill="{color}"/>')
        label(x + 14, 42, f"{name}  {n:,}", 16, 600)
    svg.append('<path class="line" d="M8 72H852"/>')
    for i, (date, tag, counts) in enumerate(visible):
        y = 110 + i * 48
        label(8, y + 6, tag if len(tag) <= 11 else tag[:10] + "…", 17, 600)
        label(134, y + 6, date[:10], 16, extra=' class="muted"')
        x = 268
        svg.append(f'<rect class="track" x="{x}" y="{y-11}" width="500" height="22" rx="4"/>')
        for (name, color), count in zip(CATEGORIES, counts):
            if count:
                width = 500 * count / peak
                svg.append(f'<rect x="{x:.2f}" y="{y-11}" width="{width:.2f}" height="22" fill="{color}">'
                           f'<title>{escape(tag)} · {name} {count:,}</title></rect>')
                if width >= 16 + 10 * len(f"{count:,}"):
                    label(round(x + width / 2, 2), y + 5, f"{count:,}", 14, 700,
                          ' text-anchor="middle" style="fill:white"')
                x += width
        label(850, y + 6, f"{sum(counts):,}", 18, 700, ' text-anchor="end"')
    return "\n".join(svg + ["</svg>", ""])


if __name__ == "__main__":
    Path("docs/downloads.svg").write_text(render(json.load(sys.stdin)), encoding="utf-8")
