# Lessen toevoegen en aanpassen

Alle lesmateriaal staat in deze map. De code hoef je er niet voor aan te raken.
Elke les is één tekstbestand. Het paneel leest de map elke keer opnieuw als je het tabblad
**Scripts** opent, dus: bestand opslaan, tabblad openen, klaar.

## Een nieuwe les

1. Maak een bestand met een cijfer vooraan, bijvoorbeeld `07-mijn-les.md`. Het cijfer bepaalt de volgorde.
2. Zet bovenaan een blok met de gegevens van de les (tussen twee regels met `---`).
3. Elke stap begint met `## Titel van de stap`. Alles daaronder hoort bij die stap.

```
---
titel: Mijn les
niveau: makkelijk
samenvatting: Eén zin die onder de titel in de lijst staat.
---
Tekst die vooraf komt (wordt de eerste stap, "Start"). Mag leeg.

## Eerste stap
Uitleg in gewone tekst. Je kunt **vet**, `code`, lijstjes en tabellen gebruiken.

@open 02_hover_5_seconden.py

## Tweede stap
Een plaatje: ![wat je ziet](afbeeldingen/mijn-plaatje.png)
```

## Wat betekent wat

| Onderdeel | Uitleg |
| --- | --- |
| `titel:` | Naam van de les in de lijst |
| `niveau:` | `makkelijk`, `normaal` of `expert`. Een les is alleen zichtbaar in de modus van dat niveau of hoger (Instellingen > Coderen) |
| `samenvatting:` | Korte omschrijving in de lijst |
| `@open naam.py` | Zet bij die stap een knop die het script opent in de editor. Het script moet bestaan |
| `![tekst](afbeeldingen/naam.png)` | Plaatje uit de map `lessen/afbeeldingen/` (png, jpg, gif of svg) |

## Tips

- Houd een stap klein: één ding doen, één ding begrijpen.
- Begin elke stap met wat de student gaat doen, daarna pas waarom.
- Een les aanpassen die al door leerlingen gebruikt wordt: hun voortgang (welke stap ze bij waren) staat in hun browser en blijft staan.
- Een les weghalen: verwijder het bestand.
- Nieuwe standaard scripts voor bij een les horen in de map `standaard_scripts/`. Zet bovenin het script in de beschrijving een regel `Niveau: makkelijk.` (of normaal, expert).
