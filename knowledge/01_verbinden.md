# Verbinden en radio

## Radio-adres
Een Crazyflie wordt bereikt met een adres als radio://0/80/2M/E7E7E7E7E7. Het eerste getal is het nummer van de Crazyradio (0 is de eerste), daarna het kanaal (0 tot 125), de snelheid (250K, 1M of 2M) en het adres van de drone (10 hex-tekens). Kanaal, snelheid en adres moeten op de drone en in het paneel hetzelfde zijn, anders is er geen verbinding.

## Meerdere Crazyradio's
Elke Crazyradio (USB-stick) heeft een nummer: de eerste is 0, de tweede 1. Dat nummer staat als eerste getal in het radio-adres. Welke drone via welke stick gaat, stel je in op de admin-pagina onder Drone-verbinding of in Instellingen. Zoeken kijkt met alle aangesloten sticks.

## Geen verbinding
Controleer of de drone aan staat, of de Crazyradio goed in de USB-poort zit, en of kanaal en adres kloppen. Met lsusb | grep -i 1915 zie je of de Crazyradio gevonden wordt. Op Ubuntu moet de gebruiker in de groep plugdev zitten en daarna opnieuw ingelogd zijn. Maar één programma tegelijk kan de Crazyradio gebruiken: sluit de verbinding van het paneel voordat een script de drone gebruikt.
