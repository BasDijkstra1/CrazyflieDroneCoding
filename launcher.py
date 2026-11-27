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


def _fullscreen_with_wmctrl(title="Crazyflie", seconds=25):
    """Wacht tot het venster er is en zet het in volledig scherm."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            listing = subprocess.run(["wmctrl", "-l"], capture_output=True, text=True, timeout=3).stdout
            if title.lower() in listing.lower():
                time.sleep(0.5)
                r = subprocess.run(["wmctrl", "-r", title, "-b", "add,fullscreen"], timeout=3)
                _log(f"wmctrl volledig scherm: code {r.returncode}")
                return
        except Exception as e:
            _log(f"wmctrl fout: {e}")
            return
        time.sleep(0.5)
    _log("wmctrl: geen venster met 'Crazyflie' in de titel gevonden")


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
            elif shutil.which("wmctrl"):
                # Gewoon venster; hierna zetten we het met wmctrl in volledig scherm (X11).
                cmd = [binary, "--new-window", url]
            else:
                cmd = [binary, "--kiosk", url]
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
                if kind == "firefox" and "--kiosk" not in cmd:
                    _fullscreen_with_wmctrl()
                return
            _log(f"{kind} stopte direct met foutcode {code}")
    _log("terugval: standaardbrowser")
    webbrowser.open(url)
