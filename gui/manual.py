"""
De eigen handleiding (map handleiding/, Markdown) als webpagina's, zonder internet.

  /handleiding/              de inhoud (index.md)
  /handleiding/<naam>.md     een hoofdstuk
  /handleiding/<bestand>     een afbeelding uit de map (png, jpg, svg, gif)

De omzetting van Markdown is bewust klein: koppen, alinea's, lijsten, tabellen, code, vet, cursief,
links en afbeeldingen. Meer gebruikt de handleiding niet. Tekst wordt altijd ge-escaped.
"""

import html
import os
import re

import config

DIR = os.path.join(config.ROOT, "handleiding")
NAME_RE = re.compile(r"^[\w\-]+\.(md|png|jpg|jpeg|gif|svg)$")
IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
               "svg": "image/svg+xml"}

STYLE = """
:root { color-scheme: light; }
body { margin: 0; font: 15px/1.6 -apple-system, "Segoe UI", system-ui, sans-serif; color: #1a1d23; background: #fff; }
main { max-width: 760px; margin: 0 auto; padding: 18px 22px 40px; }
nav { display: flex; gap: 12px; font-size: 13px; padding: 10px 22px; border-bottom: 1px solid #e3e5e9; background: #f6f7f9; position: sticky; top: 0; }
nav .grow { flex: 1; }
a { color: #3f4bc0; }
h1 { font-size: 24px; margin: 6px 0 14px; } h2 { font-size: 19px; margin: 26px 0 8px; } h3 { font-size: 16px; margin: 20px 0 6px; }
table { border-collapse: collapse; margin: 10px 0 16px; width: 100%; font-size: 14px; }
th, td { border: 1px solid #dfe2e7; padding: 6px 9px; text-align: left; vertical-align: top; }
th { background: #f2f3f6; font-weight: 600; }
code { font: 13px/1.5 ui-monospace, Consolas, monospace; background: #f2f3f6; padding: 1px 4px; border-radius: 4px; }
pre { background: #f6f7f9; border: 1px solid #e3e5e9; border-radius: 8px; padding: 10px 12px; overflow-x: auto; }
pre code { background: none; padding: 0; }
img { max-width: 100%; }
li { margin: 3px 0; }
"""


def _inline(text):
    """Inline Markdown naar HTML. Eerst escapen, dan code, links, vet en cursief."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            out.append(f"<code>{html.escape(part[1:-1])}</code>")
            continue
        s = html.escape(part, quote=False)

        def img(m):
            return f'<img alt="{html.escape(m[1])}" src="{_href(m[2])}">'

        def link(m):
            return f'<a href="{_href(m[2])}">{m[1]}</a>'

        s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", img, s)
        s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
        out.append(s)
    return "".join(out)


def _href(target):
    """Links naar andere hoofdstukken blijven binnen /handleiding/; externe links openen apart."""
    target = html.unescape(target)
    if re.match(r"^https?://", target):
        return html.escape(target)
    if target.startswith("/"):
        return html.escape(target)
    return html.escape("/handleiding/" + target.lstrip("./"))


def _table(rows):
    def cells(row):
        row = row.strip().strip("|")
        return [c.strip() for c in row.split("|")]
    head = cells(rows[0])
    body = [cells(r) for r in rows[2:]]
    h = "".join(f"<th>{_inline(c)}</th>" for c in head)
    b = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in body)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


def to_html(md):
    """Markdown naar HTML (alleen wat de handleiding gebruikt)."""
    lines = md.replace("\r\n", "\n").split("\n")
    out = []
    i = 0
    para = []

    def flush():
        if para:
            out.append("<p>" + _inline(" ".join(para)) + "</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            j = i + 1
            code = []
            while j < len(lines) and not lines[j].startswith("```"):
                code.append(lines[j])
                j += 1
            out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            flush()
            n = len(m[1])
            out.append(f"<h{n}>{_inline(m[2])}</h{n}>")
            i += 1
            continue
        if line.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:\-|]+\|?\s*$", lines[i + 1]):
            flush()
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(_table(rows))
            continue
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if m:
            flush()
            ordered = m[2][0].isdigit()
            tag = "ol" if ordered else "ul"
            items = []
            while i < len(lines):
                m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", lines[i])
                if m and not m[1]:
                    items.append([m[3]])
                elif lines[i].startswith("  ") and lines[i].strip() and items:
                    items[-1].append(lines[i].strip())       # vervolgregel of subpunt
                else:
                    break
                i += 1
            lis = []
            for it in items:
                # Op volgorde: tekst, subpunten (regels die met "- " beginnen), en weer tekst
                html_parts, text, sub = [], [], []
                for part in it:
                    if part.startswith("- "):
                        if text:
                            html_parts.append(_inline(" ".join(text)))
                            text = []
                        sub.append(part[2:])
                    else:
                        if sub:
                            html_parts.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in sub) + "</ul>")
                            sub = []
                        text.append(part)
                if text:
                    html_parts.append(_inline(" ".join(text)))
                if sub:
                    html_parts.append("<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in sub) + "</ul>")
                lis.append("<li>" + " ".join(html_parts) + "</li>")
            out.append(f"<{tag}>" + "".join(lis) + f"</{tag}>")
            continue
        if not line.strip():
            flush()
        else:
            para.append(line.strip())
        i += 1
    flush()
    return "\n".join(out)


def chapters():
    """Hoofdstukken op volgorde (bestanden die met een cijfer beginnen)."""
    if not os.path.isdir(DIR):
        return []
    return sorted(f for f in os.listdir(DIR) if f.endswith(".md") and f[:1].isdigit())


def page(name="index.md"):
    """Geeft (status, content_type, body) terug."""
    if not NAME_RE.match(name or "") or not os.path.isfile(os.path.join(DIR, name)):
        return 404, "text/html", _wrap("Niet gevonden", "<h1>Pagina niet gevonden</h1>"
                                       '<p><a href="/handleiding/">Naar de inhoud</a></p>', "")
    path = os.path.join(DIR, name)
    ext = name.rsplit(".", 1)[1].lower()
    if ext != "md":
        with open(path, "rb") as f:
            return 200, IMAGE_TYPES[ext], f.read()
    with open(path, encoding="utf-8") as f:
        md = f.read()
    title = next((l[2:].strip() for l in md.splitlines() if l.startswith("# ")), "Handleiding")
    order = chapters()
    nav = '<a href="/handleiding/">Inhoud</a><span class="grow"></span>'
    if name in order:
        k = order.index(name)
        if k > 0:
            nav += f'<a href="/handleiding/{order[k - 1]}">← Vorige</a>'
        if k + 1 < len(order):
            nav += f'<a href="/handleiding/{order[k + 1]}">Volgende →</a>'
    elif order:
        nav += f'<a href="/handleiding/{order[0]}">Begin met hoofdstuk 1 →</a>'
    return 200, "text/html", _wrap(title, to_html(md), nav).encode("utf-8")


def _wrap(title, body, nav):
    return (f"<!doctype html><html lang=nl><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width, initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{STYLE}</style></head>"
            f"<body><nav>{nav}</nav><main>{body}</main></body></html>")
