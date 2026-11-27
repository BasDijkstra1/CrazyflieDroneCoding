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


TITLE = "Crazyflie Control"      # staat in de titel van elke pagina van het paneel


def _panel_windows():
    """Venster-id's van het paneel (via wmctrl)."""
    out = subprocess.run(["wmctrl", "-l"], capture_output=True, text=True, timeout=3).stdout
    ids = []
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and TITLE in parts[3]:
            ids.append(parts[0])
    return ids


def _fullscreen_with_wmctrl(seconds=25):
    """Wacht tot het venster er is en zet het in volledig scherm."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            ids = _panel_windows()
            if ids:
                time.sleep(0.5)
                for i in ids:
                    subprocess.run(["wmctrl", "-i", "-r", i, "-b", "add,fullscreen"], timeout=3)
                _log("wmctrl: volledig scherm gezet")
                return True
        except Exception as e:
            _log(f"wmctrl fout: {e}")
            return False
        time.sleep(0.5)
    _log("wmctrl: geen venster van het paneel gevonden")
    return False


def _server_state(url):
    """None als het paneel niet antwoordt, anders de gegevens uit /api/public."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(url + "/api/public", timeout=2) as r:
            return json.load(r)
    except Exception:
        return None


def keep_fullscreen(url):
    """
    Houdt het paneelvenster in volledig scherm zolang het paneel draait. Gaat het eruit (F11, een
    andere pagina), dan staat het binnen twee seconden weer vol. Is het venster weg, dan wordt de
    browser opnieuw geopend. Stopt als het paneel is afgesloten (via de admin-pagina) of als
    volledig scherm in de admin is uitgezet.
    """
    down_since = None
    missing_since = None
    while True:
        state = _server_state(url)
        if state is None:
            down_since = down_since or time.time()
            if time.time() - down_since > 30:
                _log("paneel gestopt: volledig-scherm-bewaking stopt")
                return
            time.sleep(2)
            continue
        down_since = None
        if not state.get("fullscreen", True):
            return
        try:
            ids = _panel_windows()
        except Exception as e:
            _log(f"wmctrl fout: {e}")
            return
        if ids:
            missing_since = None
            for i in ids:
                subprocess.run(["wmctrl", "-i", "-r", i, "-b", "add,fullscreen"], timeout=3)
        else:
            missing_since = missing_since or time.time()
            if time.time() - missing_since > 8:
                _log("venster weg: browser opnieuw openen")
                missing_since = None
                open_browser(url, True, watch=False)
        time.sleep(2)


def run(url, fullscreen=True):
    """Opent de browser en bewaakt volledig scherm. Draait er al een bewaker, dan gebeurt er niets."""
    if not fullscreen or not shutil.which("wmctrl"):
        open_browser(url, fullscreen)
        return
    import fcntl
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    lock = open(os.path.join(os.path.dirname(LOG), "watch.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        _log("er draait al een bewaker")
        return
    open_browser(url, True, watch=False)
    keep_fullscreen(url)


def open_browser(url, fullscreen=True, watch=True):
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
                if watch and "--kiosk" not in cmd and shutil.which("wmctrl"):
                    _fullscreen_with_wmctrl()
                return
            _log(f"{kind} stopte direct met foutcode {code}")
    _log("terugval: standaardbrowser")
    webbrowser.open(url)
