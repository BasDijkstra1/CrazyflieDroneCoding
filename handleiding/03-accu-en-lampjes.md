# 3. Accu, aanzetten en lampjes

## Accu plaatsen

1. Leg de accu tussen de pinnen aan de onderkant, op het schuimkussentje.
2. Druk het accuhoudertje op de pinnen, met de tekst naar boven, tot de accu niet meer schuift.
3. Steek de stekker van de accu in de aansluiting.

De accu is een LiPo van 1 cel: 3,7 V, 350 mAh. Vol is 4,2 V. In het paneel staat bij elke drone hoe vol
de accu is, geschat uit de spanning, bijvoorbeeld "80% · 4,02 V". Tijdens het vliegen zakt de spanning
door de belasting, dan lijkt hij leger dan hij is. Het getal "radio 100%" ernaast gaat over de
radioverbinding, niet over de accu.

## Aanzetten

De aan-knop is een **drukknop** rechtsvoor, naast motor M1. Druk er één keer op.

Zet de drone direct na het aanzetten plat en stil neer. Hij doet eerst een paar tests en meet dan zijn
sensoren in. Beweegt hij in die tijd, dan klopt die meting niet.

## Wat de lampjes betekenen

| Wat je ziet | Betekenis | Wat doe je |
| --- | --- | --- |
| M2 en M3 blauw, M1 knippert rood twee keer per seconde | Alles in orde, klaar | Verbinden |
| M1 knippert rood eens per 2 seconden | Sensoren nog niet ingemeten | Zet hem plat en stil neer en wacht |
| M4 flikkert rood en/of groen | Radio is verbonden (groen: ontvangt, rood: verstuurt) | Niets, dit is goed |
| M1 brandt continu rood | Accu bijna leeg | Landen en laden |
| M3 knippert, M2 brandt | Accu wordt geladen | Wachten |
| M2 en M3 knipperen ongeveer eens per seconde | Bootloader, voor het bijwerken van de firmware | Uit en weer aanzetten |
| M1 knippert vijf keer kort rood, dan een pauze | Een zelftest is niet gelukt | Zie hoofdstuk 10 |

## Laden

1. Zet de drone aan.
2. Steek de micro-USB-kabel in de drone en in de laptop of een lader.
3. M3 knippert tijdens het laden en blijft branden als de accu vol is.

Laden duurt ongeveer een uur. Een volle accu is goed voor ongeveer 10 minuten vliegen.

In het paneel zie je de accuspanning in volt bij de kaart van je drone:

| Spanning | Betekenis in het paneel (standaard) |
| --- | --- |
| 3,7 V of meer | Opstijgen mag |
| lager dan 3,7 V | Opstijgen wordt geweigerd, laad eerst |
| lager dan 3,4 V tijdens het vliegen | De drone landt zelf |

Je docent kan deze waarden iets anders instellen.
