"""
Maakt de schermafbeeldingen voor de handleiding en de lessen opnieuw, met nepdrones.
Handig na een wijziging in het uiterlijk van het paneel. De plaatjes komen in handleiding/afbeeldingen/
(en lessen/afbeeldingen/ voor de les-plaatjes).

    pip install playwright && playwright install chromium
    python tools/maak_handleiding_plaatjes.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HANDLEIDING = os.path.join(ROOT, "handleiding", "afbeeldingen")
LESSEN = os.path.join(ROOT, "lessen", "afbeeldingen")
PYTHON = os.environ.get("CF_SERVER_PYTHON", sys.executable)


def start_server(port, sim):
    tmp = tempfile.mkdtemp(prefix="cf_plaatjes_")
    env = dict(os.environ, CF_NO_DEFAULT_PASSWORD="1", CF_DATA_DIR=os.path.join(tmp, "data"),
               CF_ADMIN_FILE=os.path.join(tmp, "admin.json"), CF_SETTINGS_FILE=os.path.join(tmp, "settings.json"))
    cmd = [PYTHON, "start_interface.py", "--no-browser", "--port", str(port)] + (["--sim"] if sim else [])
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    for _ in range(80):
        try:
            urllib.request.urlopen(f"http://localhost:{port}/api/public", timeout=1)
            return proc, tmp
        except OSError:
            time.sleep(0.25)
    proc.terminate()
    raise SystemExit("Server startte niet")


def stop_server(proc, tmp):
    proc.terminate()
    try:
        proc.wait(5)
    except subprocess.TimeoutExpired:
        proc.kill()
    shutil.rmtree(tmp, ignore_errors=True)


def sluit_buzz_chat(page):
    if page.locator("#buzz-chat").count() and not page.locator("#buzz-chat").evaluate("e => e.classList.contains('hidden')"):
        page.click("#buzz-chat-close")


def schoon(page):
    """Buzz en losse meldingen weg, zodat ze niet in het plaatje staan."""
    page.add_style_tag(content="#buzz-dock{display:none !important}")
    for knop in page.get_by_role("button", name="OK", exact=True).all():
        if knop.is_visible():
            knop.click()


def shot(page, naam, map_=HANDLEIDING, element=None):
    schoon(page)
    os.makedirs(map_, exist_ok=True)
    pad = os.path.join(map_, naam)
    (page.locator(element) if element else page).screenshot(path=pad)
    print("  ", os.path.relpath(pad, ROOT))


def met_drone(browser):
    """Paneel met twee verbonden nepdrones (server met --sim)."""
    proc, tmp = start_server(8097, True)
    try:
        page = browser.new_page(viewport={"width": 1500, "height": 900})
        page.goto("http://localhost:8097/")
        page.wait_for_timeout(2000)
        sluit_buzz_chat(page)
        page.click("#check-all")
        page.wait_for_timeout(800)
        page.get_by_role("button", name="Ja").click()
        page.wait_for_selector("#deck-ring:not(.hidden)", timeout=90000)
        page.wait_for_function("document.querySelector('#log').innerText.includes('klaar om te loggen')", timeout=60000)
        page.wait_for_timeout(2000)
        shot(page, "paneel-overzicht.png")
        shot(page, "paneel-drones.png", element=".sidebar")
        shot(page, "paneel-besturing.png", element=".inspector")
        shot(page, "paneel-lampjes.png", element="#deck-ring")
        page.close()
    finally:
        stop_server(proc, tmp)


def zonder_sim(browser):
    """Scripts-tab en instellingen. Zonder --sim, anders stopt cf_script de simulatie meteen."""
    proc, tmp = start_server(8096, False)
    try:
        page = browser.new_page(viewport={"width": 1500, "height": 900})
        page.goto("http://localhost:8096/")
        page.wait_for_timeout(1500)
        sluit_buzz_chat(page)
        page.click(".tabs button[data-view='scripts']")
        page.wait_for_selector(".les-card", timeout=10000)
        page.wait_for_timeout(2500)
        schoon(page)
        shot(page, "scripts-overzicht.png")
        page.locator(".les-card").first.click()
        page.wait_for_timeout(500)
        shot(page, "scripts-les.png")
        shot(page, "scripts-les.png", map_=LESSEN)
        page.click("#les-back")

        schoon(page)
        page.click("#open-settings")
        page.wait_for_selector("#settings-form [data-key='CODE_MODE']")
        page.locator("#settings-form [data-key='CODE_MODE']").scroll_into_view_if_needed()
        shot(page, "instellingen-coderen.png")
        page.select_option("#settings-form [data-key='CODE_MODE']", "easy")
        schoon(page)
        page.click("#settings-save")
        page.wait_for_function("document.body.dataset.codeMode === 'easy'", timeout=5000)
        page.click(".tabs button[data-view='scripts']")
        page.wait_for_selector("#sc-blocks", state="visible")
        page.wait_for_timeout(600)
        shot(page, "scripts-bouwstenen.png")
        schoon(page)
        page.locator(".sc-item").nth(2).click()
        schoon(page)
        page.click("#sc-sim-run")
        page.wait_for_selector("#sc-sim:not(.hidden)", timeout=10000)
        page.wait_for_timeout(3500)
        shot(page, "scripts-simulatie.png")
        page.close()
    finally:
        stop_server(proc, tmp)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        print("Paneel met nepdrones")
        met_drone(browser)
        print("Scripts en instellingen")
        zonder_sim(browser)
        browser.close()


if __name__ == "__main__":
    main()
