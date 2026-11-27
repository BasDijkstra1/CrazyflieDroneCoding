"""
Eén admin-wachtwoord voor alle laptops vastleggen.

    python3 set_admin_password.py

Het maakt deploy/admin_preset.json met alleen de hash van het wachtwoord (scrypt, nooit het
wachtwoord zelf). Kopieer daarna de hele map naar elke laptop (of alleen dat ene bestand naar
deploy/ op elke laptop). Het wachtwoord kun je dan op de laptops zelf niet meer wijzigen.
Andere sleutels die al in het bestand staan (bijv. "manual_url") blijven behouden en gelden
als standaardwaarde op elke laptop.

Het wachtwoord later wijzigen: dit script opnieuw draaien en het bestand weer verspreiden.
"""

import getpass
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from gui import admin  # noqa: E402

PATH = os.path.join(HERE, "deploy", "admin_preset.json")


def main():
    pw = getpass.getpass("Nieuw admin-wachtwoord (minstens 8 tekens): ")
    if len(pw) < admin.MIN_PASSWORD:
        print(f"Te kort: minstens {admin.MIN_PASSWORD} tekens.")
        return 1
    if pw != getpass.getpass("Herhaal het wachtwoord: "):
        print("De twee wachtwoorden zijn niet gelijk.")
        return 1
    data = {}
    if os.path.exists(PATH):
        try:
            with open(PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
    data["password_hash"] = admin.hash_password(pw)
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"Klaar: {PATH}")
    print("Zet dit bestand op elke laptop in dezelfde map (deploy/) en start het paneel opnieuw.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
