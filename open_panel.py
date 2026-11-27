"""
Het control panel openen (dit is wat het icoon en de automatische start gebruiken).

Draait het paneel al, dan opent alleen de browser. Draait het nog niet, dan wordt het eerst
gestart (via de systemd-service als die er is, anders direct) en daarna opent de browser.
"""

import os
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

import launcher  # noqa: E402


def port():
    try:
        from gui import admin
        return int(admin.get("port"))
    except Exception:
        return 8080


def up(url):
    try:
        with urllib.request.urlopen(url + "/api/public", timeout=1.5):
            return True
    except Exception:
        return False


def service_installed():
    try:
        out = subprocess.run(["systemctl", "list-unit-files", "crazyflie-panel.service"],
                             capture_output=True, text=True, timeout=5).stdout
        return "crazyflie-panel.service" in out
    except Exception:
        return False


def notify(text):
    print(text)
    try:
        subprocess.run(["notify-send", "Crazyflie Control", text], timeout=5)
    except Exception:
        pass


def main():
    url = f"http://localhost:{port()}"
    if not up(url):
        if service_installed():
            r = subprocess.run(["systemctl", "start", "crazyflie-panel"], capture_output=True, text=True)
            if r.returncode != 0:
                notify("De service kon niet starten: " + (r.stderr.strip() or "onbekende fout"))
                return 1
        else:
            py = os.path.join(HERE, ".venv", "bin", "python")
            py = py if os.path.exists(py) else sys.executable
            subprocess.Popen([py, os.path.join(HERE, "start_interface.py"), "--no-browser"],
                             cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        for _ in range(60):
            if up(url):
                break
            time.sleep(0.5)
        else:
            notify("Het paneel start niet. Kijk met: journalctl -u crazyflie-panel -n 30")
            return 1
    try:
        from gui import admin
        fullscreen = bool(admin.get("fullscreen"))
    except Exception:
        fullscreen = True
    launcher.open_browser(url, fullscreen)
    return 0


if __name__ == "__main__":
    sys.exit(main())
