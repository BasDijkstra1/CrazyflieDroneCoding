"""
Gedeelde toestand van alle drones tijdens een missie.

De sensor-callbacks schrijven hier de laatste positie en afstanden in.
De vlieg-threads lezen hier uit, ook de positie van de andere drones.
Alles gaat via een lock, omdat meerdere threads tegelijk bezig zijn.
"""

import threading
import time
from dataclasses import dataclass, replace
from typing import Optional


@dataclass
class DroneState:
    name: str
    x: float = 0.0          # m, in het assenstelsel van de kamer
    y: float = 0.0
    z: float = 0.0
    yaw: float = 0.0        # graden, tegen de klok in positief
    front: Optional[float] = None   # m, None = niets gezien
    back: Optional[float] = None
    left: Optional[float] = None
    right: Optional[float] = None
    up: Optional[float] = None
    vbat: float = 0.0       # V, gemiddeld over ongeveer een halve seconde
    has_pose: bool = False  # True zodra de eerste positie binnen is
    updated: float = 0.0    # tijdstip van de laatste positie, om uitval te zien
    stopped: bool = False   # deze drone is gestopt (geland, uitgevallen of motoren uit)


class SharedState:
    def __init__(self, names, clock=time.time):
        self._lock = threading.Lock()
        self._states = {name: DroneState(name) for name in names}
        self.clock = clock
        self.stop_event = threading.Event()   # noodstop: iedereen landt
        self.done_event = threading.Event()   # kamer is genoeg gezien: iedereen landt
        self.on_log = None                    # functie(tekst, niveau), anders print

    def log(self, text, level="info"):
        if self.on_log:
            self.on_log(text, level)
        else:
            print(text)

    def update_pose(self, name, x, y, z, yaw):
        with self._lock:
            s = self._states[name]
            s.x, s.y, s.z, s.yaw = x, y, z, yaw
            s.has_pose = True
            s.updated = self.clock()

    def update_ranges(self, name, ranges, vbat):
        with self._lock:
            s = self._states[name]
            for key, value in ranges.items():
                setattr(s, key, value)
            # Gemiddelde, zodat een korte dip bij gas geven geen landing veroorzaakt.
            s.vbat = vbat if s.vbat == 0.0 else 0.9 * s.vbat + 0.1 * vbat

    def stop_drone(self, name):
        """Eén drone stoppen. De andere drones vliegen door."""
        with self._lock:
            self._states[name].stopped = True

    def get(self, name):
        """Kopie van de toestand, zodat de lezer geen last heeft van updates."""
        with self._lock:
            return replace(self._states[name])

    def others(self, name):
        with self._lock:
            return [replace(s) for n, s in self._states.items() if n != name]

    def all(self):
        with self._lock:
            return [replace(s) for s in self._states.values()]
