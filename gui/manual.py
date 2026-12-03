"""
De eigen handleiding (map handleiding/, Markdown) als webpagina's, zonder internet.

  /handleiding/              de inhoud (index.md)
  /handleiding/<naam>.md     een hoofdstuk
  /handleiding/<bestand>     een afbeelding uit de map (png, jpg, svg, gif)

De omzetting van Markdown is bewust klein: koppen, alinea's, lijsten, tabellen, code, vet, cursief,
links en afbeeldingen. Meer gebruikt de handleiding niet. Tekst wordt altijd ge-escaped.
"""

import html
import json
import os
import re

import config

DIR = os.path.join(config.ROOT, "handleiding")
NAME_RE = re.compile(r"^([\w\-]+\.md|(afbeeldingen/)?[\w\-]+\.(png|jpg|jpeg|gif|svg))$")
IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
               "svg": "image/svg+xml"}

STYLE = """
:root {
  --bg: #08090a; --panel: #0f1011; --panel-2: #151617; --border: rgba(255,255,255,.07); --border-strong: rgba(255,255,255,.12);
  --text: #f7f8f8; --muted: #8a8f98; --faint: #5c6068; --accent: #5e6ad2; --accent-hi: #7170ff; --link: #9ea6ff;
  --warn-bg: rgba(242,201,76,.08); --warn: #f2c94c;
  --font: "Inter", "Inter Variable", -apple-system, "Segoe UI", system-ui, sans-serif;
  --mono: "JetBrains Mono", "SF Mono", ui-monospace, Consolas, monospace;
  color-scheme: dark;
}
:root[data-theme="light"] {
  --bg: #f4f5f7; --panel: #ffffff; --panel-2: #eef0f3; --border: rgba(20,24,33,.10); --border-strong: rgba(20,24,33,.18);
  --text: #1a1d23; --muted: #565c66; --faint: #868c96; --accent: #5e6ad2; --accent-hi: #4651bd; --link: #4651bd;
  --warn-bg: rgba(185,132,8,.08); --warn: #b98408;
  color-scheme: light;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14.5px/1.65 var(--font); letter-spacing: -.005em; -webkit-font-smoothing: antialiased; }
.top { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 10px; padding: 10px 20px;
  background: var(--panel); border-bottom: 1px solid var(--border); font-size: 13px; }
.top .crumb { color: var(--muted); }
.top .grow { flex: 1; }
.wrap { display: grid; grid-template-columns: 220px minmax(0, 1fr); max-width: 1080px; margin: 0 auto; }
aside { position: sticky; top: 45px; align-self: start; max-height: calc(100vh - 45px); overflow-y: auto; padding: 18px 10px 18px 20px; font-size: 13px; }
aside .label { color: var(--faint); font-size: 11px; text-transform: uppercase; letter-spacing: .06em; margin: 0 0 8px 8px; }
aside a { display: block; padding: 5px 8px; border-radius: 6px; color: var(--muted); text-decoration: none; }
aside a:hover { background: var(--panel-2); color: var(--text); }
aside a.here { background: var(--panel-2); color: var(--text); box-shadow: inset 2px 0 0 var(--accent); }
main { padding: 26px 28px 60px; max-width: 760px; min-width: 0; }
@media (max-width: 760px) { .wrap { grid-template-columns: 1fr; } aside { display: none; } main { padding: 18px 18px 50px; } }
h1 { font-size: 26px; line-height: 1.25; letter-spacing: -.02em; font-weight: 600; margin: 0 0 16px; }
h2 { font-size: 18px; letter-spacing: -.01em; font-weight: 600; margin: 34px 0 10px; padding-top: 4px; }
h3 { font-size: 15px; font-weight: 600; margin: 24px 0 8px; }
p { margin: 0 0 12px; }
a { color: var(--link); text-underline-offset: 2px; }
strong { font-weight: 600; color: var(--text); }
ul, ol { padding-left: 22px; margin: 0 0 14px; }
li { margin: 4px 0; }
li::marker { color: var(--faint); }
table { width: 100%; border-collapse: separate; border-spacing: 0; margin: 12px 0 18px; font-size: 13.5px;
  border: 1px solid var(--border-strong); border-radius: 10px; overflow: hidden; background: var(--panel); }
th, td { padding: 8px 12px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--border); }
tr:last-child td { border-bottom: 0; }
th { background: var(--panel-2); font-weight: 600; font-size: 12.5px; color: var(--muted); }
code { font: 12.5px/1.5 var(--mono); background: var(--panel-2); border: 1px solid var(--border); padding: 1px 5px; border-radius: 5px; }
pre { background: var(--panel); border: 1px solid var(--border-strong); border-radius: 10px; padding: 14px 16px; overflow-x: auto; margin: 12px 0 18px; }
pre code { background: none; border: 0; padding: 0; font-size: 12.5px; line-height: 1.6; }
img { max-width: 100%; border-radius: 10px; border: 1px solid var(--border); }
.pager { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 40px; }
.pager a { display: block; padding: 12px 14px; border: 1px solid var(--border-strong); border-radius: 10px; text-decoration: none; color: var(--text); background: var(--panel); }
.pager a:hover { border-color: var(--accent); }
.pager small { display: block; color: var(--faint); font-size: 11.5px; }
.pager .next { text-align: right; grid-column: 2; }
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


def _slug(text, used):
    """Anker voor een kop: 'Opstijgen en landen' wordt 'opstijgen-en-landen' (voor links en de hulp per onderdeel)."""
    base = re.sub(r"[^a-z0-9]+", "-", re.sub(r"[*`_]", "", text).lower()).strip("-") or "kop"
    slug, n = base, 2
    while slug in used:
        slug, n = f"{base}-{n}", n + 1
    used.add(slug)
    return slug


def help_map():
    """
    Welk hoofdstuk bij welk onderdeel van het paneel hoort (handleiding/hulp.json). Een gewoon tekstbestand:
    pas het aan om de handleiding bij een ander onderdeel te laten openen.
    """
    try:
        with open(os.path.join(DIR, "hulp.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def to_html(md):
    """Markdown naar HTML (alleen wat de handleiding gebruikt)."""
    lines = md.replace("\r\n", "\n").split("\n")
    out = []
    i = 0
    para = []
    used_ids = set()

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
            out.append(f'<h{n} id="{_slug(m[2], used_ids)}">{_inline(m[2])}</h{n}>')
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


def _title(name):
    try:
        with open(os.path.join(DIR, name), encoding="utf-8") as f:
            for line in f:
                if line.startswith("# "):
                    return line[2:].strip()
    except OSError:
        pass
    return name


def page(name="index.md", theme="dark"):
    """Geeft (status, content_type, body) terug. theme: 'dark' of 'light', zoals het paneel."""
    theme = "light" if theme == "light" else "dark"
    if not NAME_RE.match(name or "") or not os.path.isfile(os.path.join(DIR, name)):
        body = '<h1>Pagina niet gevonden</h1><p><a href="/handleiding/">Naar de inhoud</a></p>'
        return 404, "text/html", _wrap("Niet gevonden", body, "index.md", theme).encode("utf-8")
    path = os.path.join(DIR, name)
    ext = name.rsplit(".", 1)[1].lower()
    if ext != "md" and name.startswith("afbeeldingen/") and ".." in name:
        return 404, "text/plain", b"nee"
    if ext != "md":
        with open(path, "rb") as f:
            return 200, IMAGE_TYPES[ext], f.read()
    with open(path, encoding="utf-8") as f:
        md = f.read()
    title = next((l[2:].strip() for l in md.splitlines() if l.startswith("# ")), "Handleiding")
    body = to_html(md)
    order = chapters()
    if name in order:
        k = order.index(name)
        prev = (f'<a href="/handleiding/{order[k - 1]}"><small>Vorige</small>{html.escape(_title(order[k - 1]))}</a>'
                if k > 0 else "<span></span>")
        nxt = (f'<a class="next" href="/handleiding/{order[k + 1]}"><small>Volgende</small>{html.escape(_title(order[k + 1]))}</a>'
               if k + 1 < len(order) else "")
        body += f'<div class="pager">{prev}{nxt}</div>'
    elif order:
        body += (f'<div class="pager"><span></span><a class="next" href="/handleiding/{order[0]}">'
                 f'<small>Begin hier</small>{html.escape(_title(order[0]))}</a></div>')
    return 200, "text/html", _wrap(title, body, name, theme).encode("utf-8")


def _wrap(title, body, current, theme):
    toc = ['<div class="label">Handleiding</div>',
           f'<a href="/handleiding/" class="{"here" if current == "index.md" else ""}">Inhoud</a>']
    lessons = False
    for c in chapters():
        if not lessons and c[:2] >= "20":       # 20 en hoger zijn de lessen (levels)
            toc.append('<div class="label">Lessen</div>')
            lessons = True
        toc.append(f'<a href="/handleiding/{c}" class="{"here" if c == current else ""}">{html.escape(_title(c))}</a>')
    doc = (f"<!doctype html><html lang=nl data-theme={theme}><head><meta charset=utf-8>"
           f"<meta name=viewport content='width=device-width, initial-scale=1'>"
           f"<title>{html.escape(title)}</title><style>{STYLE}</style></head><body>"
           f"<div class=top><a href='/handleiding/'>Handleiding</a><span class=crumb>/ {html.escape(title)}</span>"
           f"<span class=grow></span></div>"
           f"<div class=wrap><aside>{''.join(toc)}</aside><main>{body}</main></div>"
           # Laat het paneel weten welke pagina open staat (om bij licht/donker dezelfde pagina te houden)
           f"<script>try{{parent.postMessage({{manualPage:location.pathname}},'*')}}catch(e){{}}</script>"
           f"</body></html>")
    # Links binnen de handleiding houden het thema vast
    return re.sub(r'href="(/handleiding/[^"?#]*)(#[^"]*)?"', lambda m: f'href="{m[1]}?thema={theme}{m[2] or ""}"',
                  doc.replace("href='/handleiding/'", 'href="/handleiding/"'))
