---
titel: Sensoren lezen en reageren
niveau: normaal
samenvatting: Meten wat de drone ziet en daar iets mee doen: stoppen voor een muur.
---
De Multi-ranger meet afstanden naar voren, achteren, links, rechts en boven. In deze les lees je die getallen en laat je de drone erop reageren.

## Eerst meten, niet vliegen
@open 05_sensoren_lezen.py

Dit script vliegt niet. Het laat tien seconden de afstanden zien. Beweeg je hand voor de drone en kijk hoe het getal onder **voor** verandert. Een streepje betekent: niets gezien.

## Beslissen op een meting
@open 07_vooruit_tot_de_muur.py

De lus `while` blijft vliegen zolang er geen muur dichterbij is dan `STOP_BIJ`. Zodra `ranger.front` kleiner is, stopt hij.

Zet `STOP_BIJ` op 0.8. Simuleer, en kijk of hij eerder stopt.

## Sensoren zijn niet perfect
Een sensor meet niet altijd hetzelfde. Een zachte of schuine muur reflecteert slecht. Daarom stopt hij op een afstand met marge, en niet vlak voor de muur.

Wil je dit verder uitwerken? Dit script heeft een stuk dat je zelf mag invullen:

@open 08_van_a_naar_b.py
