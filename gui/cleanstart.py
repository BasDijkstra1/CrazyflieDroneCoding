"""
Schoon starten na elke keer opstarten van de laptop.

Is de laptop opnieuw opgestart (nieuw 'boot id' van Linux), dan wordt alles wat tijdens het gebruik is
opgeslagen weggehaald: instellingen (settings.json), eerdere vluchten (data), cache en eigen scripts.
Wat blijft: het programma zelf, de standaard scripts (map standaard_scripts), en de admin-instellingen
met het wachtwoord (admin.json en deploy/admin_preset.json).

Een herstart van alleen het paneel (update, service herstarten) wist niets: het boot id is dan gelijk.
Dit staat standaard UIT. Aanzetten kan in de admin met 'Schoon starten na opstarten laptop'.
Wissen kan ook met de knop 'Wissen en bijwerken' in de admin: die haalt de nieuwste versie van GitHub op en laat
het paneel herstarten met een wisverzoek (.wipe_on_start). De nieuwe versie wist dan bij het opstarten.
"""

import glob
import os
import shutil

import config
from gui import admin

BOOT_ID_FILE = "/proc/sys/kernel/random/boot_id"
STAMP = os.path.join(config.ROOT, ".last_boot")
WIPE_FLAG = os.path.join(config.ROOT, ".wipe_on_start")
EXIT_CODE = 0     # 3 = herstart gevraagd (systemd start het paneel dan opnieuw, zie Restart=on-failure)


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
        _remove(item)


def request_wipe():
    """Laat het paneel bij de volgende start alles wissen (gebruikt door de adminknop)."""
    with open(WIPE_FLAG, "w", encoding="utf-8") as f:
        f.write("wissen")


def run():
    """Geeft True terug als er schoongemaakt is."""
    if os.path.exists(WIPE_FLAG):
        wipe()
        _remove(WIPE_FLAG)
        return True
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
