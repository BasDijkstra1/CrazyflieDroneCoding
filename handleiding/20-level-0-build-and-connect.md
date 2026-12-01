# Level 0: Build & Connect

Je maakt de drone vliegklaar, verbindt hem met het paneel en kijkt of alles werkt. Je vliegt nog niet.

## Je hebt nodig

- een Crazyflie 2.1 Brushless met Flow deck (en eventueel een Multi-ranger)
- een geladen accu
- een laptop met het Control Panel en een Crazyradio in de USB-poort

## Doen

1. Lees [De drone](01-de-drone.md) en zoek de voorkant, de vier motoren en de decks op jouw drone.
2. Controleer de propellers: twee draaien met de klok mee en twee tegen de klok in. Zitten ze goed vast?
3. Plaats de accu en zet de drone aan, zoals in [Accu, aanzetten en lampjes](03-accu-en-lampjes.md).
   Zet hem direct plat neer en laat hem stil liggen tot de lampjes klaar zijn.
4. Klik in het paneel op **Zoeken, verbinden en motortest** ([Verbinden](05-verbinden.md)).
5. Kijk naar de motortest: draaien alle vier de motoren kort, één voor één?
6. Kijk in het paneel naar de accuspanning, de afstanden en de IMU-grafieken.

## Begrijpen

- Welke motor draaide als eerste en waar zit die op de drone?
- De accu staat vol op ongeveer 4,2 V. Wat zie jij?
- Houd je hand boven en voor de drone. Welke balk bij **Afstanden** verandert?
- Kantel de drone met je hand. Wat doen roll en pitch, en wat doet de gyroscoop?

## Verdiepen

Draai in het tabblad Scripts het script `01_batterij_lezen.py`. Het leest dezelfde accuspanning, maar
nu met Python. Vergelijk de waarde met wat het paneel laat zien.

## Klaar als

- de drone verbonden is en de motortest goed ging
- je kunt aanwijzen waar de voorkant, M1 tot en met M4 en de decks zitten
- je weet bij welke spanning je de accu moet wisselen

## Vraag het Buzz

"Waarom moet de drone stil liggen als je hem aanzet?" of "Wat doet het Flow deck?"
