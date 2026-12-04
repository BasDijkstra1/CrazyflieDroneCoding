# 10. Voor docenten

## Admin

De knop **Admin** opent de beheerpagina, beveiligd met een wachtwoord. Daar staan:

| Kaart | Wat je instelt |
| --- | --- |
| Functies | **Mapping** (missie, live kaart en eerdere vluchten), **Meerdere drones gebruiken** (uit: één drone, aan: tot 9) en **Opstijgen op IMU** (Flow deck pas vanaf 15 cm, standaard uit) |
| Grenzen voor studenten | De plafonds voor hoogte, snelheid, afstand tot obstakels en de accuspanningen |
| Handleiding | Het adres dat de knop Handleiding opent (standaard deze handleiding) |
| Drone-verbinding | Het radio-adres per drone |
| Systeem | Poort, scriptmap, maximale scripttijd, volledig scherm en schoon starten |

## Grenzen in drie lagen

Een vaste grens in de code, een plafond van Admin en de waarde van de student. De student kan niet
boven het plafond, het plafond niet boven de vaste grens. De hoogte kan nergens boven 1,2 m.

| Grens | Standaard | Plafond (Admin) | Vaste grens |
| --- | --- | --- | --- |
| Maximale hoogte | 0,8 m | 1,0 m | 1,2 m |
| Maximale snelheid | 0,3 m/s | 0,5 m/s | 1,0 m/s |
| Afstand tot obstakel (minimaal) | 0,3 m | 0,3 m | 0,15 m |
| Automatisch landen onder | 3,4 V | 3,4 V | 3,0 V |
| Opstijgen vanaf | 3,7 V | 3,7 V | 3,3 V |

## Mapping met twee drones

Zet in Admin **Mapping** en **Meerdere drones gebruiken** aan. De eerste drone krijgt 0,4 m als
vlieghoogte, de tweede 0,6 m. Dat verschil van 20 cm is de belangrijkste bescherming tegen botsen,
want de drones weten elkaars plek alleen uit hun eigen schatting, en die loopt weg.

Zo test je het de eerste keer:

1. Meet de kamer op en vul breedte en lengte in bij Instellingen.
2. Zet beide drones op hun startplek uit Instellingen, met de voorkant dezelfde kant op (langs de
   x-as). Leg tape op de vloer, zodat je ze de volgende keer op precies dezelfde plek zet.
3. Doe eerst een missie met één drone, daarna met de andere, elk met een korte vliegtijd (30 s).
4. Pas dan beide samen, weer eerst 30 s. Houd een vinger bij de spatiebalk.
5. Kijk na de vlucht op de kaart of de muren die de twee drones zagen op dezelfde plek liggen. Zie je
   een muur dubbel, een stukje verschoven, dan klopt een startplek of startrichting niet.

Vliegt de hoge drone recht boven de lage, dan duwt zijn luchtstroom de lage drone omlaag. Kort is dat
geen probleem; blijft het gebeuren, zet de tweede drone dan hoger (maximaal 1,2 m).

## Einde van de les: wissen, bijwerken en uitzetten

Onderaan in Admin staat de knop **Wissen, bijwerken en uitzetten**. Een druk op de knop:

1. haalt de nieuwste versie van GitHub op (de branch waar de laptop op staat);
2. wist de instellingen, eerdere vluchten en eigen scripts van de vorige student;
3. zet de laptop uit.

De standaard scripts en de Admin-instellingen (met het wachtwoord) blijven. De knop werkt alleen als
alle drones op de grond staan en er geen script draait.

Lukt het ophalen niet, bijvoorbeeld zonder internet, dan wordt er niets gewist. Er verschijnt dan een
tweede knop **Toch wissen en uitzetten (zonder bijwerken)**.

Uitzetten vanuit het paneel heeft een recht nodig dat de laptop één keer moet krijgen. Werk de laptop
daarvoor één keer bij zoals beschreven onder **Bijwerken** hieronder en vul het wachtwoord van de laptop in. Zolang
dat niet gebeurd is, wist de knop wel alles, maar herstart hij alleen het paneel en zet je de laptop
zelf uit.

Uitzetten of een lege accu wist niets: alleen deze knop wist. Wil je toch na elke herstart van de laptop
alles wissen, zet dan in Admin **Schoon starten na opstarten laptop** aan.

## Standaard scripts

Scripts die op elke laptop moeten staan, zet je in de map `standaard_scripts/` van de repository. Na
pushen en updaten staan ze in het tabblad Scripts.

## Bijwerken

Op elke laptop: dubbelklik op het icoon **Control Panel updaten**, of draai in de map van het paneel
`./update.sh` (of `./update.sh dev` voor de testversie). Het script haalt de nieuwste versie op, werkt
de Python-pakketten bij, geeft het paneel zijn rechten (onder andere de laptop uitzetten), zet het
update-icoon op het bureaublad en start het paneel opnieuw. Het vraagt om het wachtwoord van de laptop.
Het versienummer staat bij Instellingen.

Staat het icoon er nog niet, of weet je niet in welke map het paneel staat? Eén regel in een terminal
doet hetzelfde:

```
curl -fsSL https://raw.githubusercontent.com/BasDijkstra1/CrazyflieDroneCoding/main/laptop_bijwerken.sh | bash
```

Voor de testversie: vervang `main` door `dev` in het adres en zet `-s dev` achter `bash`.

## Nieuwe of gewiste laptop

Op een kale Ubuntu 24.04-laptop zet één regel in een terminal alles klaar:

```
curl -fsSL https://raw.githubusercontent.com/BasDijkstra1/CrazyflieDroneCoding/main/nieuwe_laptop.sh | bash
```

Daarna de laptop één keer herstarten. Een eigen gedeeld admin-wachtwoord (`deploy/admin_preset.json`)
zet je er met een USB-stick bij; zonder dat bestand geldt het standaardwachtwoord.

## Oefenen zonder drone

Met nepdrones kun je het paneel laten zien of uitproberen zonder echte drone. Het gewone paneel draait
op de laptop al op de vaste poort, dus start de simulatie op een andere poort in een terminal in de map
van het paneel:

```
./start.sh --sim --port 8081
```

Open daarna http://localhost:8081. Op Windows dubbelklik je `start_simulatie.bat`. De nepdrones vliegen
in een kamer met een doos erin. Bovenin staat **Simulatie**, zodat je weet dat er niets echt vliegt.

Bij een verbonden nepdrone staat op zijn kaart de keuzelijst **Storing nadoen**. Daarmee zie je wat het
paneel doet als er iets misgaat:

| Storing | Wat je ziet |
| --- | --- |
| Verbinding valt weg | De verbinding is een paar seconden weg en het paneel verbindt opnieuw |
| Accu bijna leeg | Op de grond: opstijgen geweigerd. In de lucht: de drone landt zelf |
| Vloer slecht zichtbaar | Een waarschuwing dat het Flow deck de vloer slecht ziet |
| Obstakel voor (5 s) | De drone remt af en duwt terug |
| Hand eronder (5 s) | Zonder Hoogte vasthouden stijgt hij mee, met Hoogte vasthouden blijft hij op dezelfde hoogte |
| Gecrasht / omgevallen | Op de grond: opstijgen geweigerd. In de lucht: de motoren gaan uit |
| Motor 2 kapot | De motortest meldt dat motor 2 geen vermogen krijgt |
| Alles herstellen | Alles werkt weer normaal |

## Buzz installeren (optioneel)

Buzz, de leerassistent, is een los onderdeel en zit niet in deze repository. Het paneel werkt ook zonder.
Per laptop haal je hem op met:

```bash
bash tools/buzz_installeren.sh      # of bij een nieuwe installatie: ./install_ubuntu.sh --service --buzz
```

Het script zet het figuurtje en het brein in de map `external/`, op de versies uit `external/BUZZ_VERSIES`.
Daarna herstart je het paneel. Het brein start dan vanzelf als aparte service op `127.0.0.1` (poort in
Admin, standaard 8765). Buzz heeft Python 3.12 of nieuwer nodig (Ubuntu 24.04) en voor echte antwoorden
Ollama met een model (`ollama pull qwen3.5:2b`, een paar GB). In Admin onder Buzz zet je hem aan of uit,
en met **Controleren** zie je of het brein antwoordt en het model er staat. Alle Buzz-instellingen staan op het tabblad **Buzz** in Admin (karakter, hoever hij mag helpen, taalmodel).

Buzz krijgt alleen de vraag, de console, de foutmeldingen en de status van de drone. Het script gaat
alleen mee als de student dat bij de vraag aanvinkt. Buzz geeft tekst terug en voert zelf niets uit.

## Deze handleiding aanpassen

Alles van de handleiding staat in één map, `handleiding/`: de tekst als Markdown (`.md`) en de plaatjes in
`handleiding/afbeeldingen/`. Pas een bestand aan, push, en na een update staat de nieuwe tekst op alle laptops.

- Links tussen hoofdstukken schrijf je als `[tekst](06-vliegen.md)`, naar een kop in een hoofdstuk als
  `[tekst](06-vliegen.md#opstijgen)`. Het anker is de kop in kleine letters met streepjes: "Voor de start" wordt `#voor-de-start`.
- Een plaatje zet je in `handleiding/afbeeldingen/` en neem je op met `![uitleg](afbeeldingen/naam.png)`.
- Een nieuw hoofdstuk is een bestand met een cijfer vooraan (`13-mijn-hoofdstuk.md`) en een titel met `# `.
  Het cijfer bepaalt de volgorde. Zet het ook in `index.md`.
- Welk hoofdstuk bij welk onderdeel van het paneel hoort (het **?**-knopje en de regel "Nu: ..." bovenin de handleiding)
  staat in `handleiding/hulp.json`. Pas daar de pagina of het anker aan.

De schermafbeeldingen maak je opnieuw met `python tools/maak_handleiding_plaatjes.py`, bijvoorbeeld na een
wijziging in het uiterlijk van het paneel. Daarvoor is Playwright nodig (staat in het script beschreven).

## Lessen toevoegen

Lesmateriaal staat los van de code in de map `lessen/`. Elke les is één Markdown-bestand met stappen; het
tabblad Scripts laat ze rechts zien met pijltjes om vooruit en terug te gaan. Een les toevoegen of aanpassen
is een bestand opslaan. Hoe het bestand eruitziet staat in `lessen/README.md`.

## Modus voor het coderen

Studenten kiezen bij Instellingen, onder **Coderen**, tussen Makkelijk, Normaal en Expert. De modus
bepaalt welke standaard scripts en lessen zichtbaar zijn en wat de editor erbij laat zien. Het niveau van
een script staat bovenin het script (`Niveau: makkelijk.`), dat van een les in het kopblok van het lesbestand.
