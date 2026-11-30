# Het control panel

## Tabs
Panel: besturing, kaart, sensoren, decks en de missie om een kamer in kaart te brengen. Scripts: een Python-editor met console. Handleiding opent de handleiding op GitHub. Admin is voor beheerders.

## Missie
Zet de drones op hun startplek, kies een zoekpatroon en druk op Start. Het paneel verbindt, controleert, vliegt, landt en maakt de kaart en een verslag. De resultaten staan onder Eerdere vluchten.

## Scripts
De standaard scripts staan in de map standaard_scripts, eigen scripts in de map scripts. Met import cf_script krijg je de radio-adressen uit de instellingen, bijvoorbeeld cf_script.uri("A"). Gebruik de cflib van Bitcraze om met de drone te praten. Ctrl+S slaat op, Ctrl+Enter voert uit. Fouten staan in het rood in de console. De noodstop stopt het script direct.

## Admin
Hier staan de handleiding-URL, het radio-adres per drone, het radioplan en de systeeminstellingen. Het paneel afsluiten kan alleen hier.

## Tabblad Mapping
Het tabblad Mapping (kamer in kaart brengen met de live kaart) staat standaard uit. Een beheerder zet het aan op de admin-pagina, bij Functies. Daar staat ook "Tweede drone gebruiken" (standaard uit, dan werkt het paneel met één drone). Het tabblad verschijnt dan naast Panel en Scripts en opent meteen. Daar staan de missie en de live kaart. Kamerafmetingen, zoekpatroon en missieduur pas je aan met de knop Instellingen voor mapping.
