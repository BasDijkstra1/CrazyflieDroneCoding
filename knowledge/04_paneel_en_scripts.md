# Het control panel

## Tabs
Panel: besturing, kaart, sensoren, decks en de missie om een kamer in kaart te brengen. Scripts: een Python-editor met console. Waypoints: de editor om een route te maken. Handleiding opent de handleiding op GitHub. Admin is voor beheerders.

## Waypoints
In het tabblad Waypoints maak je een eigen route met een tabel: voeg punten toe, vul X (vooruit) en Y (links) in meters in en sla op. Kies daarna bij Missie het patroon Eigen route. De drone vliegt de punten achter elkaar en blijft op het laatste punt hangen.

## Missie
Zet de drones op hun startplek, kies een zoekpatroon en druk op Start. Het paneel verbindt, controleert, vliegt, landt en maakt de kaart en een verslag. De resultaten staan onder Eerdere vluchten.

## Scripts
Scripts staan in de map scripts. Met import cf_script krijg je de radio-adressen uit de instellingen, bijvoorbeeld cf_script.uri("A"). Gebruik de cflib van Bitcraze om met de drone te praten. Ctrl+S slaat op, Ctrl+Enter voert uit. Fouten staan in het rood in de console. De noodstop stopt het script direct.

## Admin
Hier staan de handleiding-URL, het radio-adres per drone, het radioplan, de assistent en de systeeminstellingen. Het paneel afsluiten kan alleen hier.

## Tabblad Mapping
Het tabblad Mapping (kamer in kaart brengen met de live kaart) staat standaard uit. Zet het aan in Instellingen, bij Functies. Het tabblad verschijnt dan naast Panel en Scripts en opent meteen. Daar staan de missie en de live kaart. Kamerafmetingen, zoekpatroon en missieduur pas je aan met de knop Instellingen voor mapping.

## Route vliegen
In het tabblad Waypoints zet je punten in meters vanaf de startplek (x vooruit, y naar links). Punten buiten de kooi worden geweigerd. De knop Route vliegen slaat de route op en vliegt hem; na het laatste punt landt de drone.
