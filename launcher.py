"""
Opent het paneel in de browser, op Ubuntu bij voorkeur in volledig scherm.

Chrome en Chromium gaan in een venster zonder tabbladen in volledig scherm (F11 om te stoppen).
Firefox gaat in kioskmodus (volledig scherm, stoppen met F11 of Alt+F4). Lukt dat niet, dan
opent het gewoon met de standaardbrowser.
"""

import os
import shutil
import subprocess
import time
import webbrowser

LOG = os.path.expanduser("~/.cache/crazyflie-panel/launch.log")


def _log(text):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass

CHROMIUM = ("chromium-browser", "chromium", "google-chrome", "google-chrome-stable")


def _default_browser():
    try:
        return subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True,
                              text=True, timeout=3).stdout.strip().lower()
    except Exception:
        return ""


def open_browser(url, fullscreen=True):
    if fullscreen:
        default = _default_browser()
        chrome = next((b for b in CHROMIUM if shutil.which(b)), None)
        firefox = shutil.which("firefox")
        options = []
        if "firefox" in default:
            options = [("firefox", firefox), ("chrome", chrome)]
        else:
            options = [("chrome", chrome), ("firefox", firefox)]
        for kind, binary in options:
            if not binary:
                continue
            # Eigen profielmap: zo start er altijd een nieuw venster dat de volledig-scherm-opties
            # gebruikt, ook als de gewone browser al open staat.
            if kind == "chrome":
                profile = os.path.expanduser("~/.config/crazyflie-panel-browser")
                cmd = [binary, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                       f"--app={url}", "--start-fullscreen"]
            else:
                # Firefox als snap mag alleen in niet-verborgen mappen onder ~/snap schrijven.
                snap = os.path.expanduser("~/snap/firefox/common")
                profile = os.path.join(snap if os.path.isdir(snap) else os.path.expanduser("~/.config"),
                                       "crazyflie-panel-profile")
                os.makedirs(profile, exist_ok=True)
                cmd = [binary, "--no-remote", "--profile", profile, "--kiosk", url]
            _log("start: " + " ".join(cmd))
            try:
                out = open(LOG, "a", encoding="utf-8")
                proc = subprocess.Popen(cmd, stdout=out, stderr=out, start_new_session=True)
            except OSError as e:
                _log(f"starten mislukt: {e}")
                continue
            # Sluit het meteen weer af (foutcode), dan proberen we de volgende mogelijkheid.
            for _ in range(20):
                time.sleep(0.25)
                code = proc.poll()
                if code is not None:
                    break
            if code is None or code == 0:
                return
            _log(f"{kind} stopte direct met foutcode {code}")
    _log("terugval: standaardbrowser")
    webbrowser.open(url)
