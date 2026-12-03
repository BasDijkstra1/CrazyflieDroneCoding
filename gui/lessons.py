"""
Lessen voor het tabblad Scripts (map lessen/, Markdown). Elke les is één bestand en bestaat uit stappen.

Zo ziet een les eruit (lessen/02-een-vierkant.md):

    ---
    titel: Een vierkant vliegen
    niveau: normaal            (makkelijk, normaal of expert)
    samenvatting: Eén regel over deze les.
    ---
    Tekst vooraf (komt als eerste stap "Start").

    ## Titel van stap 1
    Uitleg, lijstjes, code in ``` blokken, plaatjes: ![uitleg](afbeeldingen/plaatje.png)
    @open 03_vierkant_vliegen.py        <- knop "Open dit script" bij deze stap

    ## Titel van stap 2
    ...

De map wordt bij elke aanvraag opnieuw gelezen: een les aanpassen of toevoegen is een bestand opslaan
en de pagina verversen. Plaatjes staan in lessen/afbeeldingen/.
"""

import os
import re

import config
from gui import manual

NAME_RE = re.compile(r"^\d[\w\-]*\.md$")
IMAGE_RE = re.compile(r"^[\w\-]+\.(png|jpg|jpeg|gif|svg)$")
LEVELS = ("makkelijk", "normaal", "expert")
OPEN_RE = re.compile(r"^@open\s+([A-Za-z0-9_\-]{1,60}\.py)\s*$")


def lessons_dir():
    return os.environ.get("CF_LESSONS_DIR") or os.path.join(config.ROOT, "lessen")


def _parse(name, text):
    meta = {}
    text = text.replace("\r\n", "\n")
    m = re.match(r"^---\n(.*?)\n---\n?", text, re.S)
    if m:
        for line in m[1].split("\n"):
            k, sep, v = line.partition(":")
            if sep:
                meta[k.strip().lower()] = v.split("   (")[0].strip()
        text = text[m.end():]
    parts = re.split(r"(?m)^## +", text)
    intro, rest = parts[0], parts[1:]
    steps = []
    titel = meta.get("titel") or name[:-3]
    for title, body in [("Start", intro)] + [(p.split("\n", 1)[0].strip(), p.split("\n", 1)[1] if "\n" in p else "") for p in rest]:
        scripts, keep = [], []
        for line in body.split("\n"):
            o = OPEN_RE.match(line.strip())
            if o:
                scripts.append(o[1])
            else:
                keep.append(line)
        body = "\n".join(keep).strip()
        if title == "Start" and not body and not scripts:
            continue
        body = body.replace("](afbeeldingen/", "](/lessen/afbeeldingen/")
        steps.append({"title": title, "html": manual.to_html(body), "scripts": scripts})
    level = meta.get("niveau", "normaal").lower()
    return {"id": name[:-3], "title": titel, "summary": meta.get("samenvatting", ""),
            "level": level if level in LEVELS else "normaal", "steps": steps}


def list_lessons():
    d = lessons_dir()
    if not os.path.isdir(d):
        return []
    out = []
    for f in sorted(os.listdir(d)):
        if not NAME_RE.match(f):
            continue
        try:
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                les = _parse(f, fh.read())
        except OSError:
            continue
        if les["steps"]:
            out.append(les)
    return out


def image(name):
    """(content_type, bytes) of None."""
    if not IMAGE_RE.match(name or ""):
        return None
    p = os.path.join(lessons_dir(), "afbeeldingen", name)
    if not os.path.isfile(p):
        return None
    with open(p, "rb") as f:
        return manual.IMAGE_TYPES[name.rsplit(".", 1)[1].lower()], f.read()
