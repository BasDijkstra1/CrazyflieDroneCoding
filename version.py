"""
Versienummer van het Control Panel.

VERSION verhoog je zelf bij een wijziging die laptops moeten krijgen. Daarnaast toont het paneel de
korte git-code (commit) van de bestanden op deze laptop. Zo zie je op elke laptop of de update binnen is.
Is de code op schijf nieuwer dan wat de server heeft opgestart, dan staat er dat het paneel opnieuw moet starten.
"""

import os
import subprocess

VERSION = "1.37"    # 1.0 = de werkende basis (commit 25a1a5e)

ROOT = os.path.dirname(os.path.abspath(__file__))


def git_commit():
    """Korte commit-code van de bestanden op schijf, of '' als dat niet te lezen is (geen git)."""
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                             text=True, timeout=3)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


STARTED_COMMIT = git_commit()      # de code die deze server heeft ingelezen


def info():
    now = git_commit()
    return {"version": VERSION, "commit": STARTED_COMMIT, "on_disk": now,
            "restart_needed": bool(now and STARTED_COMMIT and now != STARTED_COMMIT)}
