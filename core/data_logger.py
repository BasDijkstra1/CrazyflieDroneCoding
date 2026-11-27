"""
Metingen opslaan in CSV-bestanden en weer inlezen.

Elke vlucht krijgt een eigen map in data/, bijvoorbeeld data/2026-11-26_193000/
met daarin drone_A.csv, drone_B.csv, info.json en logboek.txt.
"""

import csv
import glob
import json
import os
import threading
import time

FIELDS = ["t", "x", "y", "z", "yaw", "front", "back", "left", "right", "up", "vbat"]


def _fmt(value):
    return "" if value is None else f"{value:.4f}"


class CsvLogger:
    def __init__(self, base_dir, names):
        stamp = time.strftime("%Y-%m-%d_%H%M%S")
        self.folder = os.path.join(base_dir, stamp)
        n = 2
        while os.path.exists(self.folder):
            self.folder = os.path.join(base_dir, f"{stamp}_{n}")
            n += 1
        os.makedirs(self.folder)
        self._lock = threading.Lock()
        self._last_flush = time.time()
        self._log = open(os.path.join(self.folder, "logboek.txt"), "w", encoding="utf-8")
        self._files = {}
        self._writers = {}
        for name in names:
            f = open(os.path.join(self.folder, f"drone_{name}.csv"), "w", newline="")
            writer = csv.writer(f)
            writer.writerow(FIELDS)
            self._files[name] = f
            self._writers[name] = writer

    def write(self, s, t=None):
        """t is alleen voor de simulatie, normaal wordt de klok gebruikt."""
        if not s.has_pose:
            return
        t = time.time() if t is None else t
        row = [f"{t:.3f}"] + [_fmt(getattr(s, k)) for k in FIELDS[1:]]
        with self._lock:
            if s.name not in self._writers:
                return
            self._writers[s.name].writerow(row)
            # Elke seconde naar schijf, zodat er bij een crash weinig verloren gaat.
            if time.time() - self._last_flush > 1.0:
                for f in self._files.values():
                    f.flush()
                self._last_flush = time.time()

    def event(self, text, level="info", t=None):
        """Regel in logboek.txt, bijvoorbeeld 'A: grens van mijn gebied'."""
        t = time.time() if t is None else t
        stamp = time.strftime("%H:%M:%S", time.localtime(t))
        with self._lock:
            if not self._log.closed:
                self._log.write(f"{stamp}  {level:5s}  {text}\n")
                self._log.flush()

    def write_info(self, info):
        with open(os.path.join(self.folder, "info.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, indent=2, ensure_ascii=False)

    def close(self):
        with self._lock:
            for f in self._files.values():
                f.close()
            self._log.close()


def load_csv(path):
    rows = []
    with open(path, newline="") as f:
        for raw in csv.DictReader(f):
            rows.append({k: (float(v) if v != "" else None) for k, v in raw.items()})
    return rows


def load_session(folder):
    """Geeft {naam: [rijen]} terug voor alle drones in een vluchtmap."""
    session = {}
    for path in sorted(glob.glob(os.path.join(folder, "drone_*.csv"))):
        name = os.path.basename(path)[len("drone_"):-len(".csv")]
        session[name] = load_csv(path)
    return session


def load_info(folder):
    path = os.path.join(folder, "info.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def list_sessions(base_dir):
    """Alle vluchtmappen met CSV-bestanden, nieuwste eerst."""
    folders = [d for d in glob.glob(os.path.join(base_dir, "*"))
               if os.path.isdir(d) and glob.glob(os.path.join(d, "drone_*.csv"))]
    return sorted(folders, reverse=True)


def latest_session(base_dir):
    folders = list_sessions(base_dir)
    if not folders:
        raise FileNotFoundError(f"Nog geen vluchten gevonden in {base_dir}")
    return folders[0]
