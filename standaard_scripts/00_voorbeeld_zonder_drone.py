"""Werkt ook zonder drone: laat zien dat de console output en fouten toont.
Niveau: makkelijk."""
import time

import cf_script

print("Drones in de instellingen:", cf_script.drones())
for i in range(1, 4):
    print("Stap", i)
    time.sleep(0.5)
print("Hier komt nu bewust een foutmelding:")
print(1 / 0)
