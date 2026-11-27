"""
Schoon starten na elke keer opstarten van de laptop.

Is de laptop opnieuw opgestart (nieuw 'boot id' van Linux), dan wordt alles wat tijdens het gebruik is
opgeslagen weggehaald: instellingen (settings.json), eerdere vluchten (data), cache en eigen scripts.
Wat blijft: het programma zelf, de voorbeeldscripts (beginnen met een cijfer), en de admin-instellingen
met het wachtwoord (admin.json en deploy/admin_preset.json).

Een herstart van alleen het paneel (update, service herstarten) wist niets: het boot id is dan gelijk.
Uitzetten kan in de admin met 'Schoon starten na opstarten laptop'.
"""

import glob
import os
import shutil

import config
from gui import admin

BOOT_ID_FILE = "/proc/sys/kernel/random/boot_id"
STAMP = os.path.join(config.ROOT, ".last_boot")


def boot_id():
    try:
        with open(BOOT_ID_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def token():
    """Waarde die de browser gebruikt om zijn eigen opslag te wissen na een nieuwe boot ('' = niet doen)."""
    return boot_id() if admin.get("clean_start") else ""


def _remove(path):
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        elif os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def wipe():
    for path in (config.SETTINGS_FILE,):
        _remove(path)
    for folder in (config.DATA_DIR, config.CACHE_DIR):
        for item in glob.glob(os.path.join(folder, "*")):
            _remove(item)
    scripts = os.path.join(config.ROOT, admin.get("scripts_dir"))
    for item in glob.glob(os.path.join(scripts, "*")):
        if not os.path.basename(item)[:1].isdigit():
            _remove(item)


def run():
    """Geeft True terug als er schoongemaakt is."""
    current = boot_id()
    if not current or not admin.get("clean_start"):
        return False
    try:
        with open(STAMP, encoding="utf-8") as f:
            last = f.read().strip()
    except OSError:
        last = ""
    if last == current:
        return False
    if last:                    # eerste keer ooit (geen stempel): niets wissen
        wipe()
    try:
        with open(STAMP, "w", encoding="utf-8") as f:
            f.write(current)
    except OSError:
        pass
    return bool(last)
