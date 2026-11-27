"""
Opent het paneel in de browser, op Ubuntu bij voorkeur in volledig scherm.

Chrome en Chromium gaan in een venster zonder tabbladen in volledig scherm (F11 om te stoppen).
Firefox gaat in kioskmodus (volledig scherm, stoppen met F11 of Alt+F4). Lukt dat niet, dan
opent het gewoon met de standaardbrowser.
"""

import shutil
import subprocess
import webbrowser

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
            cmd = [binary, f"--app={url}", "--start-fullscreen"] if kind == "chrome" else [binary, "--kiosk", url]
            try:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
                return
            except OSError:
                continue
    webbrowser.open(url)
