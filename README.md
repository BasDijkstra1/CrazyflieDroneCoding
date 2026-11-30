# Control Panel

Eén centraal paneel voor de Crazyflie, draaiend op Ubuntu. In de browser (op dezelfde
computer) bedien je de drones, breng je een kamer in kaart, schrijf je Python-scripts en
stel je alles in.

## Installeren en starten op Ubuntu (22.04 of nieuwer)

```bash
cd crazyflie_mapping
./install_ubuntu.sh              # pakketten, .venv, udev-regels voor de Crazyradio
./start.sh --sim                 # proberen met nepdrones
./start.sh                       # met echte drones
```

Open daarna **http://localhost:8080**. Na de eerste installatie één keer uit- en inloggen
(of herstarten), omdat je dan in de groep `plugdev` zit. Zonder die groep mag je sessie de
Crazyradio niet gebruiken. Steek de Crazyradio na de installatie opnieuw in de USB-poort.

Automatisch starten bij het opstarten van de computer (systemd):

```bash
./install_ubuntu.sh --service
systemctl status crazyflie-panel          # status
journalctl -u crazyflie-panel -f          # logboek
sudo systemctl restart crazyflie-panel    # na het wijzigen van poort of luisteradres
```

**Admin-wachtwoord:** zolang je niets instelt, geldt op elke laptop het standaardwachtwoord dat Bas heeft
gekozen (in de code staat alleen de hash). Wijzigen kan op de admin-pagina onder Wachtwoord wijzigen;
dat geldt dan alleen op die laptop. Een bestand `deploy/admin_preset.json` (zie hieronder) gaat voor
het standaardwachtwoord.

**Voor meerdere laptops met een eigen gedeeld wachtwoord:**

```bash
python3 set_admin_password.py     # één keer, op je eigen computer: maakt deploy/admin_preset.json
```
Kopieer daarna de hele map (met dat bestand erin) naar elke laptop en draai daar
`./install_ubuntu.sh --service`. Het wachtwoord staat alleen als hash in `deploy/admin_preset.json`
en geldt op elke laptop. Wijzigen kan op de admin-pagina; de nieuwe hash komt dan in dat bestand, dat je daarna naar de andere laptops kopieert. Andere sleutels in dat bestand,
zoals `"manual_url"`, gelden als standaardwaarde op elke laptop.

Wat de installatie met `--service` regelt:
- het paneel start bij het opstarten van de laptop, en de browser opent bij het inloggen;
- een icoon **Control Panel** op het bureaublad en in het programmamenu start het paneel
  (of opent het, als het al draait);
- afsluiten kan alleen via **Admin → Paneel afsluiten** (de drones moeten dan op de grond staan).
  Gewone gebruikers mogen de service wel starten maar niet stoppen. Iemand met sudo-rechten
  kan het systeem altijd nog zelf stoppen.

### Updaten van alle laptops (git)

De software staat in een git-repository. Op elke laptop:

```bash
git clone <adres-van-de-repository> crazyflie_mapping
cd crazyflie_mapping
./install_ubuntu.sh --service
```
Later updaten gaat met `./update.sh`: het haalt de nieuwste versie op, werkt de Python-pakketten
bij en herstart het paneel (dat vraagt om sudo en mag niet tijdens een vlucht). Per laptop blijven
`settings.json`, `admin.json`, `data/`, `cache/` en eigen scripts (alles in `scripts/`) lokaal en worden niet overschreven.

`deploy/admin_preset.json` (het gedeelde wachtwoord als hash) staat in `.gitignore`. Zet de repository
op GitHub op **privé** als je het bestand toch via git wilt verspreiden, en haal dan die regel weg.

### Kennisbank

De map `knowledge/` bevat korte .md-bestanden over de drone en het paneel (per kopje `##`). Het paneel gebruikt ze nu niet zelf; ze zijn bedoeld voor de AI-assistent die later wordt toegevoegd.

Test of de Crazyradio gezien wordt: `lsusb | grep -i 1915` (moet een regel geven).

## Wat zit er in het paneel

| Onderdeel | Waar |
|---|---|
| Besturing, kaart, sensoren, decks, motortest, missie | tab **Panel** |
| Python-editor met console en noodstop | tab **Scripts** |
| Handleiding op GitHub | knop **Handleiding** bovenin |
| Systeeminstellingen, wachtwoord, radio-adressen | knop **Admin** (`/admin`) |

### Scripts schrijven en uitvoeren

Kies in de tab **Scripts** een bestand of maak er een met **Nieuw**. `Ctrl+S` slaat op,
`Ctrl+Enter` voert uit. De uitvoer staat in de console, foutmeldingen in het rood.

- Standaard scripts staan in `standaard_scripts/`, eigen scripts in `scripts/`. Er zijn drie standaard scripts (accu lezen, 5 seconden hoveren, en
  een voorbeeld dat ook zonder drone werkt).
- `import cf_script` geeft de radio-adressen uit de instellingen: `cf_script.uri("A")`.
- Gebruik `cflib` zoals in de Bitcraze-voorbeelden (`SyncCrazyflie`, `MotionCommander`).
- De Crazyradio kan maar door één programma tegelijk gebruikt worden. Is een drone verbonden
  met het paneel, dan vraagt het paneel eerst of die verbinding dicht mag. Een drone die vliegt
  houdt het script tegen.
- **Noodstop** (in de console, bovenin, of de spatiebalk) stopt het script direct, laat het
  paneel alle drones landen en stuurt daarna een stopcommando naar elke drone. De drone stopt
  ook zelf als er geen commando's meer binnenkomen.
- In simulatie (`--sim`) werken scripts die een echte drone nodig hebben niet. De voorbeelden
  melden dat netjes.

### Admin

De eerste keer vraagt `/admin` om een wachtwoord te kiezen (minstens 8 tekens). Het wordt
alleen als hash (scrypt) bewaard in `admin.json`. Na 5 foute pogingen is inloggen een minuut
geblokkeerd. Je vergeet het wachtwoord? Stop het paneel, verwijder `admin.json` en kies een nieuw
wachtwoord (de overige admin-instellingen zijn dan ook weer standaard).

Instelbaar: handleiding-URL, radio-adres per drone (radio, kanaal, snelheid, adres), poort
en luisteradres, scriptmap, maximale scripttijd en automatisch openen van de browser.

### Handleiding, volledig scherm en meer

- **Handleiding:** de knop opent een zijpaneel rechts (geen nieuw tabblad). Standaard staan daar de
  Bitcraze-tutorials. Het webadres pas je aan op de admin-pagina. Pagina's van bitcraze.io gaan via
  het paneel zelf, in een afgeschermd venster; andere sites worden direct getoond en kunnen
  weigeren om ingesloten te worden. De laptop heeft internet nodig.
- **Positie en gyroscoop:** de drone bepaalt zijn positie met de Kalman-schatter in de firmware. Die
  combineert de gyroscoop en versnellingsmeter met het Flow deck (beweging over de vloer) en de
  hoogtemeter. Alleen met de gyroscoop kan een positie niet: die geeft draaisnelheid, en na een paar
  seconden loopt een positie uit de versnelling zelf weg. Vóór opstijgen en vóór een missie wacht het paneel
  nu tot de gyroscoop en versnellingsmeter stilstaan, zet de Kalman-schatter aan, reset de positie en wacht
  tot de schatting rustig is. Drijft hij daarna toch weg: zorg voor een vloer met een patroon (geen
  effen kleur of glanzend), genoeg licht, hoogte tussen 0,2 en 3 m en een schoon Flow deck.
- **Volledig scherm:** het icoon, de browser bij het inloggen en `start_interface.py` openen het paneel
  in volledig scherm (Chrome/Chromium: F11 om te stoppen; Firefox kioskmodus: Alt+F4 sluit het
  venster). Uitzetten kan op de admin-pagina. De knop ⛶ rechtsboven schakelt volledig scherm.

### Versienummer

Bovenin Instellingen en op de admin-pagina staat `versie 0.4 · ebbc70a`: het versienummer uit `version.py` en de korte git-code van de bestanden op die laptop. Na `./update.sh` en een herstart moet de code op elke laptop gelijk zijn aan die op jouw computer (`git log --oneline -1`). Staat er dat een nieuwere versie klaarstaat, dan is het paneel na de update nog niet herstart. Verhoog `VERSION` in `version.py` als je iets wijzigt dat de laptops moeten krijgen.

### Standaard scripts, lichte weergave

De standaard scripts staan in de map `standaard_scripts/` (naast `main.py`). Elk `.py`-bestand daar staat in het tabblad Scripts op elke laptop. Voeg er een toe of pas er een aan met een gewone editor, ververs de pagina om het te zien, en verspreid het met `git push` en `./update.sh`. Past een student een standaard script aan, dan wordt dat een eigen kopie in `scripts/` (wordt bij schoon starten gewist); met *Terugzetten* komt het standaard script terug.

De knop ◐ rechtsboven wisselt tussen donker en licht. De keuze wordt per browser onthouden.

### Grenzen, border en het tabblad Mapping

Studenten stellen zelf grenzen in (Instellingen of de schuifjes in het Panel), maar nooit voorbij het plafond dat Admin instelt (admin-pagina, kaart *Grenzen voor studenten*). De server controleert dit, niet alleen de pagina.

| Grens | Standaard | Plafond (Admin) | Vaste grens |
|---|---|---|---|
| Maximale hoogte | 0,8 m | 1,0 m | 1,2 m |
| Bereik van de border (vierkant rond de startplek) | 2,0 m | 3,0 m | 10 m |
| Maximale snelheid | 0,3 m/s | 0,5 m/s | 1,0 m/s |
| Afstand tot een obstakel (handbesturing) | 0,3 m | ondergrens 0,3 m | 0,15 m |
| Automatisch landen onder | 3,4 V | ondergrens 3,4 V | 3,0 V |
| Opstijgen vanaf | 3,7 V | ondergrens 3,7 V | 3,3 V |

De border is een vierkant rond de startplek. De drone remt af vlak bij de rand en kan op de rand alleen naar binnen. De rand is blauw op de live kaart en telt in de afstandsbalken en het 3D-beeld als een blauwe muur. Het geldt voor handbesturing en voor de automatische kamerpatronen (muur volgen, raster, stuiteren) blijven binnen de kamer die je bij Mapping instelt. Scripts vliegen er buiten om.

Op de admin-pagina (kaart *Functies*) zet je twee dingen aan of uit. **Tabblad Mapping** (missie en live kaart, met de instellingen voor kamer en missie) staat standaard uit. **Tweede drone gebruiken** staat standaard uit: het paneel werkt dan met één drone (A). Aan: drone B komt erbij, met kaart, kiezen en missie voor twee drones. Drone B blijft in `settings.json` bewaard als hij uit staat.

### Veiligheid van het paneel

- Standaard luistert het paneel alleen op `127.0.0.1`. Andere websites in je browser kunnen het
  niet bedienen: aanvragen met een vreemde `Origin` of `Host` worden geweigerd.
- Wil je erbij vanaf een andere computer, zet dan op de admin-pagina het luisteradres op
  `0.0.0.0` en herstart. Iedereen met toegang kan dan scripts uitvoeren op deze computer
  en de drones bedienen, dus doe dat alleen op een vertrouwd netwerk.

---

# Kamer in kaart brengen (de missie)

Eén of meer Crazyflies (met Flow deck v2 en Multi-ranger deck) vliegen zelf door een
kamer en maken er een plattegrond van. Elke drone vliegt op zijn eigen hoogte en in
zijn eigen strook van de kamer. Na de vlucht krijg je een kaart, exportbestanden en
een verslag.

## In 6 stappen

(Op Ubuntu: zie hierboven. Voor Windows gelden de `.bat`-bestanden.)

1. **Installeren.** Installeer Python 3.10 of nieuwer. Op Windows heeft de Crazyradio
   een USB-driver nodig: installeer die één keer met Zadig (zie de Bitcraze-handleiding
   "Crazyradio on Windows").
2. **Proberen zonder drones.** Dubbelklik `start_simulatie.bat`. De eerste keer worden de
   Python-pakketten geïnstalleerd. De browser opent vanzelf. Druk op **Start** en kijk hoe
   twee nepdrones de nepkamer in kaart brengen.
3. **Instellen.** Dubbelklik `start.bat` (echte drones) en klik rechtsboven op
   **Instellingen**. Vul in:
   - de lengte en breedte van de kamer
   - per drone het radio-adres, de vlieghoogte en de startplek. Meet de startplek vanaf de
     hoek linksonder van de kamer (x langs de lengte, y langs de breedte).
4. **Zoeken en testen.** Zet de drones aan. De interface zoekt bij het opstarten zelf
   naar drones en laat zien welke gevonden zijn. Klik **Zoeken, verbinden en motortest**:
   alle gevonden drones worden verbonden, gecontroleerd, en daarna draaien bij elke drone
   de motoren één voor één kort. Een nieuwe drone die nog niet in de instellingen staat,
   voeg je toe met **Toevoegen**. Zonder interface: dubbelklik `zoek_en_test.bat`.
5. **Klaarzetten.** Zet elke drone plat op zijn startplek met de neus in de x-richting
   (of de richting die je bij "Richting" invulde). Zet de drones aan.
6. **Starten.** Druk op **Start**. De rest gaat vanzelf: verbinden, controle, opstijgen,
   verkennen, landen, kaart en verslag. **Noodstop** (of de spatiebalk) laat alles landen.

De resultaten staan in `data/<datum_tijd>/` en onder **Eerdere vluchten** in de interface.

## Wat je krijgt na een vlucht

| Bestand | Inhoud |
|---|---|
| `verslag.md` | samenvatting: dekking, duur, afstand, accu, kleinste afstand tussen drones |
| `kaart.png` | kaart per drone en samen |
| `kaart_raster.csv` | elke kaartcel met kans op bezet (voor Excel of Python) |
| `punten.csv`, `puntenwolk.ply` | gemeten punten op muren en obstakels, als 3D-puntenwolk (MeshLab, CloudCompare) |
| `drone_A.csv`, ... | alle ruwe metingen, 20 per seconde |
| `logboek.txt` | elke melding met tijd |
| `info.json` | instellingen die bij deze vlucht hoorden |

Onder **Eerdere vluchten** kun je een vlucht opnieuw afspelen op de live kaart (1x, 4x, 10x).
Kaart en verslag opnieuw maken: `python build_map.py data/<map>`.

## Zoeken en motortest

- **Zoeken:** de Crazyradio zoekt op alle kanalen. Hij vindt alleen drones waarvan hij het
  adres kent, daarom zoekt hij op het standaardadres (E7E7E7E7E7) en op elk adres uit de
  instellingen. Dat duurt een paar seconden per adres.
- **Motortest:** elke motor draait 0,8 s op laag vermogen (12000 van 65535), te weinig om op
  te stijgen. De test controleert of elke motor het vermogen echt krijgt. Of de motor ook
  draait, zie en hoor je zelf: kijk tijdens de test naar de drone. Noodstop of
  **Motoren uit** breekt de test af.
- Een motor die "geen vermogen" krijgt: de firmware ondersteunt `motorPowerSet` niet, of er
  is iets mis met de verbinding. Draait een motor niet terwijl hij wel vermogen krijgt,
  controleer dan de stekker van die motor en of de propeller vrij draait.

## Veiligheid

- **Noodstop** bovenaan (spatiebalk) stopt de missie en laat alle drones landen.
  **Motoren uit** per drone zet de motoren direct uit; de drone valt dan.
- **Controle voor de start:** accu, decks, sensordata, recht op de grond, niets boven de drone,
  radiokwaliteit. Een drone die niet door de controle komt, stijgt niet op.
- **Accu:** onder de ingestelde spanning landt de drone vanzelf, ook bij handbesturing.
- **Radio weg:** de interface probeert 3 keer opnieuw te verbinden. Hangt de drone dan nog
  in de lucht, dan landt hij. Zonder commando's stopt een Crazyflie zelf na ongeveer 2 seconden.
- **Afstand:** drones komen niet dichter bij elkaar dan de ingestelde afstand. De laagste drone
  wacht, de hoogste heeft voorrang.
- **Kamer:** drones blijven binnen de kamer, op de ingestelde afstand van de rand. Ook bij
  handbesturing kun je niet de kamer uit vliegen.
- **Uitval:** valt een drone uit, dan vliegt de rest door en neemt zijn strook over.

## Zoekpatronen

- **Muur volgen:** zoekt een muur en houdt die rechts. Goed voor de omtrek van de kamer.
- **Raster:** vliegt heen en weer in banen van 50 cm. Snelste dekking in een lege kamer.
- **Willekeurig stuiteren:** rechtdoor tot er iets voor zit, dan een willekeurige draai.
  Werkt ook in een rommelige kamer.

De missie stopt als het ingestelde deel van de kamer gezien is (standaard 90 %) of als de
vliegtijd op is.

## Handbesturing in de interface

Kies een drone (1, 2, ...), klik **Controle voor de start**, dan `T` om op te stijgen.
`W A S D` bewegen, `Q E` draaien, `R F` hoger en lager, `L` landen.
Rechts zie je het 3D-model, de afstandssensoren, gyro, versnelling, motoren, LED's en
kun je elke parameter lezen en schrijven.

## Zonder interface

```
python main.py                 hele missie, wacht op Enter voor het opstijgen
python main.py --drones A      alleen drone A
python main.py --sim --yes     met nepdrones, zonder te wachten
python simulate.py             snelle simulatie (een paar seconden)
python simulate.py --fail A:30 drone A valt na 30 s uit
python zoek_en_test.py         zoeken, verbinden en motortest (of zoek_en_test.bat)
python test_sensors.py A       sensoren van A uitlezen zonder te vliegen (of test_sensoren.bat)
python test_alles.py           alle tests, ongeveer een minuut
```

## Mapstructuur

```
crazyflie_mapping/
├── start.bat, start_simulatie.bat, zoek_en_test.bat, test_sensoren.bat   dubbelklikken
├── install_ubuntu.sh    installatie op Ubuntu (--service voor systemd), start.sh start het panel
├── deploy/              udev-regels voor de Crazyradio en het sjabloon van de systemd-service
├── settings.json        jouw instellingen (wordt gemaakt bij Opslaan)
├── admin.json           admin-instellingen en de wachtwoordhash (alleen leesbaar voor jou)
├── standaard_scripts/   standaard scripts voor het tabblad Scripts (te bewerken, wordt gedeeld)
├── scripts/             eigen scripts per laptop (niet gedeeld)
├── cf_script.py         hulpje voor scripts (radio-adressen uit de instellingen)
├── test_panel.py        tests van scripts, admin en paneel
├── config.py            standaardwaarden en controle van de instellingen
├── start_interface.py   interface starten
├── main.py              missie zonder interface
├── zoek_en_test.py      zoeken, verbinden en motortest zonder interface
├── simulate.py          snelle simulatie
├── build_map.py         kaart, export en verslag van een vlucht
├── test_alles.py        tests
├── core/                de logica, los van de drone
│   ├── safety.py        veiligheidsregels: kamer, strook, afstand, accu, tijd
│   ├── explorer.py      zoekpatronen
│   ├── flight.py        opstijgen, verkennen, landen
│   ├── commander.py     het enige punt waar de vlucht de drone aanstuurt
│   ├── mapping.py       kaart (occupancy grid) en dekking
│   ├── export.py        CSV en PLY
│   ├── report.py        verslag.md
│   ├── plotting.py      kaart.png
│   ├── data_logger.py   CSV, logboek en info.json
│   ├── drone_state.py   gedeelde toestand van de drones
│   ├── sensors.py       hulpfuncties voor de sensoren
│   ├── errors.py        foutmeldingen in gewone taal
│   └── decks.py         welke decks er zijn en hoe je ze test
├── drivers/             de verbinding met de drone
│   ├── crazyflie.py     echte Crazyflie via de Crazyradio
│   ├── sim.py           nepdrone (A: buzzer, B: LED-ring, nieuwe drone: AI-deck zonder Flow)
│   ├── sim_aideck.py    nep-AI-deck camera
│   └── sim_world.py     nepkamer
├── gui/                 interface-server
│   ├── hub.py           drones, missie en logboek bij elkaar
│   ├── drone_link.py    één drone: verbinden, controle, handbesturing, parameters
│   ├── mission.py       de missie van begin tot eind
│   ├── aideck.py        camerabeeld van het AI-deck via wifi
│   └── server.py        webserver en websocket
└── web/                 de pagina in de browser
```

**Ander type drone of sensor aansluiten:** schrijf een nieuw bestand in `drivers/` met een
functie `open_link()` (zie de uitleg bovenin `drivers/crazyflie.py`) en kies het in
`drivers/__init__.py`. Een ander zoekpatroon: voeg een klasse toe in `core/explorer.py`.
De rest blijft hetzelfde.

## Andere drones en decks testen

Elke Crazyflie verbindt, welke decks er ook op zitten. Bij het verbinden leest de app welke
decks erop zitten (chips op de dronekaart). Rechts onder **Decks** staat per deck een test:

| Deck | Test |
|---|---|
| Buzzer | speelt een deuntje; ook zelf geluiden kiezen en afspelen |
| LED-ring | rood, groen, blauw, wit en koplampen; ook zelf effect en kleur kiezen |
| AI-deck | camerabeeld via wifi (zie hieronder) |
| Micro SD | controleert of de kaart klaar is om te loggen |
| Flow deck / Z-ranger | drone optillen: de hoogte moet meeveranderen |
| Multi-ranger | hand voor elke sensor houden |
| Active marker | LED's even aan |
| alle andere | herkend; lees en schrijf hun parameters en volg hun logwaarden |

Onder **Logwaarden volgen** kies je elke sensorwaarde die de firmware kent (tot 6 tegelijk).
Het parameterveld vult zich met alle parameters van die drone.

**Zoeken, verbinden en motortest** doet ook de decktests die geen handwerk nodig hebben
(buzzer, LED-ring, SD-kaart, marker).

Een drone zonder Flow-, Lighthouse- of Loco-deck kan niet zelf blijven hangen. Die kun je
verbinden en testen, maar opstijgen weigert de app. Aan het in kaart brengen doen alleen
drones mee met een Flow deck (of ander positiedeck) en een Multi-ranger.

**AI-deck camera:** zet het voorbeeld `wifi-img-streamer` uit `aideck-gap8-examples` op het
AI-deck. Verbind de pc met de wifi van het AI-deck (standaard 192.168.4.1, poort 5000), of
vul het IP-adres in als het AI-deck op je eigen netwerk zit. Klik **Camera aan**.

## Motoren draaien bij de motortest, maar niet bij opstijgen

De motortest stuurt de motoren rechtstreeks aan. Opstijgen gaat via de **supervisor** in de
firmware, en die laat de motoren pas draaien als de drone gearmd is en niets mis is.
De app leest die toestand uit (regel **Firmware** rechts) en armt de drone zelf vlak voor
het opstijgen. Lukt het toch niet, dan staat in het logboek waarom:

| Firmware | Wat te doen |
|---|---|
| vergrendeld | na een noodstop of crash: drone uit en weer aan |
| gecrasht | recht neerzetten; lukt het niet, uit en weer aan |
| ligt scheef | plat en recht neerzetten |
| controle niet gehaald | decks controleren, uit en weer aan |
| onbekend | oude firmware: update via de cfclient (Connect > Bootloader) |

Meldt hij dat cflib niet kan armen: `python -m pip install -U cflib`.

## Bekende beperkingen

- De Flow deck drift. Na een paar minuten kan de positie tientallen centimeters afwijken.
  Houd vluchten kort en zet de drones steeds op dezelfde plek. Met het Lighthouse-systeem
  wordt de kaart veel nauwkeuriger.
- Vliegt een drone boven een andere, dan meet de Flow deck van de bovenste de onderste als
  vloer en verspringt zijn hoogte. De stroken zijn er om dat te voorkomen.
- Alles is getest in simulatie. Bij de eerste echte vlucht: begin met één drone en een
  korte vliegtijd (30 s), en houd de noodstop onder je vinger.
- Kantelt de neus in het 3D-model de verkeerde kant op, zet dan `PITCH_SIGN` bovenaan
  `web/drone3d.js` op -1.

## Wijzigingen in versie 0.5

- Standaard is er geen drone ingesteld. Zet de drone aan en klik op "Zoeken, verbinden en motortest": gevonden drones worden toegevoegd (maximaal het aantal dat de beheerder toestaat), verbonden en getest.
- Motorvolgorde zoals bij de Crazyflie: M1 rechtsvoor, M2 rechtsachter, M3 linksachter, M4 linksvoor. Voor is dus M4 en M1. De 3D-weergave klopt hier nu mee.
- "Positie terug naar startpunt" staat boven "Motoren uit". Zet de drone op de startplek en klik; werkt alleen op de grond. Doe dit ook nadat je de drone hebt opgepakt.
- Opstijgen: eerst armen, dan 1 seconde wachten, dan pas stijgen.
- Obstakels: binnen 0,35 m boven de ingestelde afstand remt de drone al af. Zit hij binnen de afstand (standaard 0,30 m), dan stuurt hij zelf rustig terug.

## Wijzigingen in versie 0.6

- Aparte knoppen Armen en Ontarmen in het vliegpaneel. Armen laat de drone niet opstijgen; daarna klik je op Opstijgen.
- "Positie terug naar startpunt" wacht nu eerst tot de IMU stilstaat, zet de Kalman-schatter aan (IMU, Flow deck en hoogtemeter samen), reset en wacht tot de schatting rustig is. Zet de drone daarvoor stil op de startplek.
- Instellingen en Admin vallen niet meer weg als de browser een oudere `theme.js` heeft. De Admin-pagina toont een foutmelding onderin in plaats van een wit scherm.

## Wijzigingen in versie 0.7

- Op de grond houdt het paneel x en y vast. De Flow deck ziet de vloer dan te dichtbij en de schatting loopt weg, terwijl de drone stilstaat. Zodra hij vliegt, telt de echte schatting weer.
- De afstanden van de Multi-ranger worden rustiger getoond. De beveiliging gebruikt nog steeds de echte metingen.
- De melding "kan nu niet aanpassen" zegt nu waarom (welke drone vliegt of test, of dat zoeken nog bezig is). Een drone die niet verbonden is, telt niet meer als bezig.
- `python3 test_alles.py 1/2` en `2/2` draaien de tests in twee helften.

## Wijzigingen in versie 0.8

- Firmwarefout na armen opgelost. Na het armen zet de firmware het bit "kan gearmd worden" uit; het paneel zag dat als een fout en weigerde op te stijgen. Gearmd telt nu als klaar.
- Stil op de grond en niet gearmd: gyroscoop op nul, hoek, versnelling en afstanden worden rustig getoond. Pak je hem op, arm je hem of vliegt hij, dan zie je meteen de echte metingen.
- Zoeken: één drone die op buurkanalen of een andere snelheid antwoordt, telt maar één keer.
