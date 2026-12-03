---
titel: Bewegen met bouwstenen
niveau: makkelijk
samenvatting: Een eigen script maken en de drone vooruit, omhoog en rond laten gaan.
---
Je maakt een eigen script. In de modus Makkelijk staan boven de editor **bouwstenen**: een klik zet een regel code op de plek van je cursor.

## Maak een nieuw script
Klik links op **Nieuw** en kies een naam, bijvoorbeeld `mijn_vlucht.py`. Je krijgt een script dat opstijgt, twee seconden wacht en landt.

Zoek de regel met `# Zet hier je bouwstenen neer`. Zet je cursor op de regel eronder.

## Voeg bouwstenen toe
Klik op **Vooruit**, dan **Draai links** en dan **Wacht 1 s**. Er komen regels bij zoals `mc.forward(0.3)`. Het getal is de afstand in meters (of graden bij draaien).

Let op: de regels moeten even ver naar rechts staan als de regel `time.sleep(2)`. De bouwstenen doen dit voor je.

## Simuleer, dan vlieg
Druk op **Simuleren** en kijk of de drone doet wat je verwacht. Daarna kun je met **Uitvoeren** echt vliegen.

## Een ander voorbeeld
Open dit script om te zien hoe een lus werkt:

@open 10_op_en_neer.py

Bovenin staan getallen onder `Pas dit aan`. Verander `HERHALINGEN` naar 3 en simuleer opnieuw.

## Draaien
In dit script draait de drone op de plek:

@open 12_draaien.py

Wat gebeurt er als je `HOEK` op 45 zet?
