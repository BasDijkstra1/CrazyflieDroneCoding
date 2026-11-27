# Verbinden en radio

## Radio-adres
Een Crazyflie wordt bereikt met een adres als radio://0/80/2M/E7E7E7E7E7. Het eerste getal is het nummer van de Crazyradio (0 is de eerste), daarna het kanaal (0 tot 125), de snelheid (250K, 1M of 2M) en het adres van de drone (10 hex-tekens). Kanaal, snelheid en adres moeten op de drone en in het paneel hetzelfde zijn, anders is er geen verbinding.

## Radioplan voor meerdere laptops
Elke laptop heeft een eigen kanaal, zodat laptops elkaar niet storen: kanaal = 4 + (laptopnummer - 1) x 7. Elke drone heeft een eigen adres: E7E7E7 + laptopnummer + dronenummer, elk als twee hex-tekens. Het plan staat op de admin-pagina onder Drone-verbinding. Het kanaal en adres moeten ook in de drone zelf worden gezet (cfclient, Connect, Configure 2.x).

## Geen verbinding
Controleer of de drone aan staat, of de Crazyradio goed in de USB-poort zit, en of kanaal en adres kloppen. Met lsusb | grep -i 1915 zie je of de Crazyradio gevonden wordt. Op Ubuntu moet de gebruiker in de groep plugdev zitten en daarna opnieuw ingelogd zijn. Maar één programma tegelijk kan de Crazyradio gebruiken: sluit de verbinding van het paneel voordat een script de drone gebruikt.
