"""
Test in een echte (onzichtbare) browser: laadt het paneel en de admin-pagina met nepdrones en kijkt of er
fouten in de console staan, of de knoppen er zijn en of de lampjes- en Buzz-onderdelen werken.
Heeft Playwright nodig (pip install playwright; playwright install chromium). Zonder Playwright wordt hij overgeslagen.

    python test_browser.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("Playwright is niet geïnstalleerd: browsertest overgeslagen")
    sys.exit(0)

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = 8098
BASE = f"http://localhost:{PORT}"
SHOTS = os.environ.get("CF_SHOTS")          # map om schermafbeeldingen in te bewaren
RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print(f"  {'OK  ' if cond else 'FOUT'}  {name}" + (f"  ({extra})" if extra and not cond else ""))


def main():
    tmp = tempfile.mkdtemp(prefix="cf_browser_")
    env = dict(os.environ, CF_NO_DEFAULT_PASSWORD="1", CF_DATA_DIR=os.path.join(tmp, "data"),
               CF_ADMIN_FILE=os.path.join(tmp, "admin.json"), CF_SETTINGS_FILE=os.path.join(tmp, "settings.json"))
    proc = subprocess.Popen([os.environ.get("CF_SERVER_PYTHON", sys.executable), "start_interface.py", "--sim", "--no-browser", "--port", str(PORT)],
                            cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(BASE + "/api/public", timeout=1)
                break
            except OSError:
                time.sleep(0.25)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1500, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

            print("Paneel")
            page.goto(BASE + "/")
            page.wait_for_timeout(2500)
            check("paneel laadt zonder fouten in de console", not errors, errors)
            check("knop Zoeken, verbinden en motortest staat er", page.locator("#check-all").count() == 1)
            check("lampjes-blok is verborgen zolang er geen drone met LED-ring verbonden is",
                  page.locator("#deck-ring").evaluate("e => e.classList.contains('hidden')"))
            check("Color LED-blok is verborgen zonder deck",
                  page.locator("#deck-led").evaluate("e => e.classList.contains('hidden')"))
            if SHOTS:
                page.screenshot(path=os.path.join(SHOTS, "paneel.png"))

            if os.path.isdir(os.path.join(ROOT, "external", "dcc-buzz", "src")):
                print("Buzz")
                dock_hidden = page.locator("#buzz-dock").evaluate("e => e.classList.contains('hidden')")
                check("Buzz staat op het scherm", not dock_hidden)
                n = page.locator("#buzz-scene option").count()
                check("keuzelijst met scenes, effecten en bewegingen is gevuld", n > 40, n)
                page.screenshot(path=os.path.join(SHOTS, "buzz_1.png")) if SHOTS else None
                page.locator("#buzz").click(force=True)
                page.wait_for_timeout(600)
                quick = page.locator("#buzz-quick")
                check("klik op Buzz opent het vraagvenster", not quick.evaluate("e => e.classList.contains('hidden')"))
                box = page.locator("#buzz").evaluate("e => { const r = e.shadowRoot.querySelector('[data-part=tilt]').getBoundingClientRect(); return [r.left, r.right, r.top, r.bottom]; }")
                qbox = quick.bounding_box()
                check("vraagvenster staat bij Buzz (niet vast in de hoek)",
                      qbox and abs((qbox["x"] + qbox["width"] / 2) - (box[0] + box[1]) / 2) < qbox["width"] / 2 + 40
                      and (qbox["y"] + qbox["height"] <= box[2] + 4 or qbox["y"] >= box[3] - 4), (qbox, box))
                page.screenshot(path=os.path.join(SHOTS, "buzz_2.png")) if SHOTS else None
                page.locator("#buzz-chat-open").click()
                for value in ("effect:confetti", "scene:little-dance", "anim:celebrate"):
                    page.select_option("#buzz-scene", value)
                    page.click("#buzz-scene-play")
                    page.wait_for_timeout(700)
                page.screenshot(path=os.path.join(SHOTS, "buzz_3.png")) if SHOTS else None
                check("scene, effect en beweging afspelen geeft geen fouten", not errors, errors)
                page.wait_for_timeout(2500)
                bx = page.locator("#buzz").evaluate("e => e.shadowRoot.querySelector('[data-part=tilt]').getBoundingClientRect().right")
                cx = page.locator("#buzz-chat").evaluate("e => e.getBoundingClientRect().left")
                check("Buzz zweeft niet onder het chatvenster", bx <= cx + 4, (bx, cx))
                check("vraagvenster is dicht als de chat opent", page.locator("#buzz-quick").evaluate("e => e.classList.contains('hidden')"))
                page.screenshot(path=os.path.join(SHOTS, "buzz_4.png")) if SHOTS else None
            else:
                print("Buzz niet geïnstalleerd: Buzz-tests overgeslagen")

            print("Scripts, lessen en modi")
            errors.clear()
            if page.locator("#buzz-chat").count() and not page.locator("#buzz-chat").evaluate("e => e.classList.contains('hidden')"):
                page.click("#buzz-chat-close")
            page.click(".tabs button[data-view='scripts']")
            page.wait_for_selector(".sc-item", timeout=10000)
            page.wait_for_selector(".les-card", timeout=10000)
            n_cards = page.locator(".les-card").count()
            check("lessen staan rechts in de lijst (modus Normaal: makkelijk en normaal)", n_cards >= 5, n_cards)
            names = page.locator(".sc-item").all_inner_texts()
            check("standaard scripts 10 tot 15 staan in de lijst", sum(1 for n in names if n[:2] in ("10", "11", "12", "13", "14", "15")) == 6, names)
            check("expert-scripts zijn verborgen in modus Normaal", not any(n.startswith("08_") for n in names), names)
            page.locator(".les-card").first.click(timeout=8000)
            check("les opent met stap 1", "stap 1 van" in page.locator("#les-count").inner_text())
            check("terug is uit op de eerste stap", page.locator("#les-prev").is_disabled())
            page.click("#les-next", timeout=6000)
            check("verder gaat naar stap 2", "stap 2 van" in page.locator("#les-count").inner_text())
            page.click("#les-prev")
            check("terug gaat naar stap 1", "stap 1 van" in page.locator("#les-count").inner_text())
            if page.locator(".les-open").count():
                page.locator(".les-open").first.click()
                page.wait_for_timeout(500)
                check("knop in een stap opent het script in de editor", page.locator("#code").input_value().strip() != "")
            page.click("#les-back")
            check("alle lessen: terug naar de lijst", page.locator("#les-list").is_visible())

            print("Hulp bij het onderdeel")
            page.click(".tabs button[data-view='panel']")
            n_help = page.locator(".help-i").count()
            check("vraagtekenknopjes staan naast de titels", n_help >= 8, n_help)
            page.locator(".help-i").first.click()
            page.wait_for_timeout(800)
            src = page.locator("#manual-frame").get_attribute("src") or ""
            check("vraagteken opent de handleiding bij het juiste hoofdstuk", "05-verbinden.md" in src and "#" in src, src)
            check("handleiding toont 'Nu:' bovenin", page.locator("#manual-now-text").inner_text().startswith("Nu:"))
            page.click("#manual-close")

            print("Modus Makkelijk en Expert")
            def set_mode(mode):
                page.click("#open-settings")
                page.wait_for_selector("#settings-form [data-key='CODE_MODE']")
                page.select_option("#settings-form [data-key='CODE_MODE']", mode)
                page.click("#settings-save")
                page.wait_for_function(f"document.body.dataset.codeMode === '{mode}'", timeout=5000)
            set_mode("easy")
            page.click(".tabs button[data-view='scripts']")
            check("bouwstenen zijn zichtbaar in Makkelijk", page.locator("#sc-blocks").is_visible())
            names = page.locator(".sc-item").all_inner_texts()
            check("alleen makkelijke scripts in Makkelijk", names and all(n[:2] in ("00", "01", "02", "10", "11", "12", "15") for n in names), names)
            check("lessen zijn gefilterd op Makkelijk", 0 < page.locator(".les-card").count() < n_cards)
            page.locator(".sc-item", has_text="02_hover").click()
            page.wait_for_timeout(400)
            before = page.locator("#code").input_value()
            page.locator("#code").evaluate("e => { e.focus(); const t = e.value; const i = t.indexOf('time.sleep(5)'); e.setSelectionRange(i, i); }")
            page.locator(".blk", has_text="Vooruit").click()
            after = page.locator("#code").input_value()
            check("bouwsteen zet mc.forward(0.3) in de code, met inspringing", "        mc.forward(0.3)" in after and len(after) > len(before), after[-200:])
            check("commando-tabblad is verborgen in Makkelijk", not page.locator("[data-ltab='cmds']").is_visible())
            set_mode("expert")
            check("bouwstenen zijn verborgen in Expert", not page.locator("#sc-blocks").is_visible())
            check("tabblad Commando's is er in Expert", page.locator("[data-ltab='cmds']").is_visible())
            names = page.locator(".sc-item").all_inner_texts()
            check("expert ziet alle scripts", any(n.startswith("08_") for n in names), names)
            page.locator("#code").click()
            check("regel en kolom staan er in Expert", page.locator("#sc-pos").inner_text().startswith("Regel"))
            page.click("[data-ltab='cmds']")
            page.wait_for_timeout(600)
            check("commando-overzicht laadt in het lessenpaneel", "12-commandos" in (page.locator("#les-cmds").get_attribute("src") or ""))
            set_mode("normal")
            check("terug naar Normaal: geen bouwstenen en geen commando-tab",
                  not page.locator("#sc-blocks").is_visible() and not page.locator("[data-ltab='cmds']").is_visible())
            check("geen fouten bij lessen, hulp en modi", not errors, errors)
            page.click(".tabs button[data-view='panel']")

            print("Nepdrone verbinden en lampjes bedienen")
            if page.locator("#buzz-chat").count() and not page.locator("#buzz-chat").evaluate("e => e.classList.contains('hidden')"):
                page.click("#buzz-chat-close")
            errors.clear()
            page.click("#check-all")
            page.wait_for_timeout(800)
            page.get_by_role("button", name="Ja").click()
            page.wait_for_selector("#deck-ring:not(.hidden)", timeout=90000)
            check("lampjes-blok verschijnt als het LED-ring deck gevonden is", True)
            page.wait_for_function("document.querySelector('#log').innerText.includes('klaar om te loggen')", timeout=60000)
            page.wait_for_timeout(1500)
            check("buzzer-blok verschijnt als het buzzer deck gevonden is",
                  not page.locator("#deck-buzzer").evaluate("e => e.classList.contains('hidden')"))
            page.locator("#ring-swatches [data-c='#ff0000']").click()
            page.wait_for_timeout(900)
            check("klik op een kleurknop geeft een melding in het logboek", "lampjes ingesteld" in page.locator("#log").inner_text(),
                  page.locator("#log").inner_text()[-200:])
            page.click("#ring-rainbow")
            page.wait_for_timeout(1200)
            check("regenboog start (knop wordt Stop regenboog)", page.locator("#ring-rainbow").inner_text() == "Stop regenboog")
            page.click("#ring-rainbow")
            page.wait_for_timeout(1200)
            check("regenboog stopt met de knop", page.locator("#ring-rainbow").inner_text() == "Regenboog testen"
                  and "regenboogtest gestopt" in page.locator("#log").inner_text())
            check("geen fouten bij het bedienen van de lampjes", not errors, errors)

            print("Sensoren calibreren")
            page.click("#btn-calibrate")
            page.wait_for_function("document.querySelector('#log').innerText.includes('sensoren in orde') || document.querySelector('#log').innerText.includes('calibratie klaar')", timeout=15000)
            check("knop Sensoren calibreren geeft een uitslag in het logboek", True)
            check("geen fouten bij het calibreren", not errors, errors)
            page.locator("#deck-ring").scroll_into_view_if_needed()
            page.screenshot(path=os.path.join(SHOTS, "lampjes.png")) if SHOTS else None

            print("Admin")
            errors.clear()
            page.goto(BASE + "/web/admin.html")
            page.wait_for_timeout(1200)
            page.screenshot(path=os.path.join(SHOTS, "admin_login.png")) if SHOTS else None
            check("adminpagina laadt zonder fouten in de console", not errors, errors)

            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{sum(RESULTS)} van {len(RESULTS)} tests gelukt")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
