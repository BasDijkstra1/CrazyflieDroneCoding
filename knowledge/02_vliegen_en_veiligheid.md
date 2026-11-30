# Vliegen en veiligheid

## Opstijgen
Verbind eerst de drone en doe de controle voor de start. Daarna kan de drone opstijgen. Een drone zonder Flow deck, Lighthouse of Loco deck kent zijn positie niet, dus opstijgen wordt dan geweigerd. Verbinden en de motortest werken wel.

## Motoren draaien bij de motortest maar niet bij opstijgen
Bij opstijgen moet de drone eerst geactiveerd (armed) worden. Dat doet het paneel zelf. Blijft de drone toch op de grond, controleer dan de accu, of de drone niet omgevallen of vergrendeld is, en of er een Flow deck op zit.

## Noodstop
De noodstop (knop bovenin of spatiebalk) laat alle drones landen en stopt het draaiende script. Motoren uit zet de motoren direct uit, de drone valt dan naar beneden. Valt de radio weg, dan stopt de drone zelf zodra er geen commando's meer binnenkomen.

## Accu
Het paneel laat de drone landen als de accu onder de grens komt (standaard 3,4 V). Opstijgen begint pas boven een hogere spanning (standaard 3,7 V).

## Veiligheid
Houd propellers vrij van handen en kabels. Doe de motortest alleen als de propellers vrij kunnen draaien. Staat er iemand naast de drone, doe dan een test met lage hoogte.

## Grenzen en de border
Het paneel houdt de drone binnen grenzen die je zelf instelt, tot een plafond dat alleen Admin kan veranderen:
- Maximale hoogte: nooit hoger dan 1,2 m, ook niet via Admin.
- Border: een vierkant rond de startplek. Het bereik (afstand van de startplek tot de rand) stel je in met het schuifje in het Panel of in Instellingen. Bij de rand remt de drone af, en op de rand kun je alleen nog naar binnen sturen. De rand staat blauw op de kaart, en in de afstandsbalken en het 3D-beeld telt hij als een blauwe muur.
- Obstakels: de handbesturing stuurt niet verder naar een obstakel toe dat dichterbij is dan de ingestelde afstand (standaard 0,3 m).
- Snelheid: nooit sneller dan de ingestelde maximale snelheid.
- Accu: automatisch landen onder 3,4 V (standaard).
Staat er "border bereikt, stuur naar binnen", dan stuur je de drone terug met een toets in de andere richting.
Scripts in het tabblad Scripts vliegen buiten de border om: die gebruiken zelf de radio. Houd daar zelf de hoogte en afstanden klein.
