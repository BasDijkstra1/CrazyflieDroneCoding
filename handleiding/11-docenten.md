# 11. Voor docenten

## Admin

De knop **Admin** opent de beheerpagina, beveiligd met een wachtwoord. Daar staan:

| Kaart | Wat je instelt |
| --- | --- |
| Functies | **Mapping** (missie, live kaart en eerdere vluchten) en **Meerdere drones gebruiken** (uit: één drone, aan: tot 9) |
| Buzz | Buzz aan of uit, de bron van de antwoorden (Ollama of vaste testantwoorden), het model en het adres van Ollama. Met **Controleren** zie je of het model op de laptop staat |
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

## Schoon starten

Staat **Schoon starten** aan, dan wist het paneel na elke herstart van de laptop de instellingen, de
vluchten en de eigen scripts van de vorige student. De standaard scripts en de Admin-instellingen
blijven.

## Standaard scripts

Scripts die op elke laptop moeten staan, zet je in de map `standaard_scripts/` van de repository. Na
pushen en updaten staan ze in het tabblad Scripts.

## Bijwerken

Op elke laptop: dubbelklik op het icoon **Control Panel updaten**, of draai in de map van het paneel
`./update.sh` (of `./update.sh dev` voor de testversie). Het script haalt de nieuwste versie op, werkt
de Python-pakketten bij, haalt zo nodig het taalmodel voor Buzz op en start het paneel opnieuw. Het
versienummer staat bij Instellingen.

## Deze handleiding aanpassen

De handleiding staat als Markdown in de map `handleiding/` van de repository. Pas een bestand aan,
push, en na een update staat de nieuwe tekst op alle laptops. Links tussen hoofdstukken schrijf je als
`[tekst](06-vliegen.md)`.
