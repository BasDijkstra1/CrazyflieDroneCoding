"""
Test van het zoeken naar drones met nep-Crazyradio's (geen hardware nodig, wel cflib):

    python test_scan.py
"""

import importlib.util
import sys

if importlib.util.find_spec("cflib") is None:
    print("cflib is niet geïnstalleerd, deze test wordt overgeslagen")
    sys.exit(0)

from cflib.crtp import radiodriver  # noqa: E402
from cflib.drivers import crazyradio  # noqa: E402

import config  # noqa: E402
from drivers import crazyflie as drv  # noqa: E402

RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append(bool(cond))
    print(f"  {'OK  ' if cond else 'FOUT'}  {name}" + (f"  ({extra})" if extra and not cond else ""))


class Ack:
    ack = True


class FakeAir:
    """De drones in de lucht: (kanaal, snelheid, adres) -> welke Crazyradio's ze horen."""

    def __init__(self):
        self.drones = {}
        self.sweeps = 0

    def add(self, channel, rate, address, hears):
        self.drones[(channel, rate, address)] = set(hears)


class FakeRadio:
    def __init__(self, dev, air):
        self.dev, self.air = dev, air
        self.channel, self.rate, self.address = 0, None, 0
        self.closed = False

    def set_arc(self, arc): pass
    def set_channel(self, c): self.channel = c
    def set_data_rate(self, r): self.rate = r
    def set_address(self, a): self.address = int.from_bytes(bytes(a), "big")
    def close(self): self.closed = True

    def _rate_name(self):
        return {crazyradio.Crazyradio.DR_250KPS: "250K", crazyradio.Crazyradio.DR_1MPS: "1M",
                crazyradio.Crazyradio.DR_2MPS: "2M"}[self.rate]

    def send_packet(self, data):
        key = (self.channel, self._rate_name(), self.address)
        return Ack() if self.dev in self.air.drones.get(key, ()) else None

    def scan_channels(self, start, stop, packet):
        self.air.sweeps += 1
        out = []
        for (ch, rate, addr), hears in self.air.drones.items():
            if rate == self._rate_name() and addr == self.address and self.dev in hears:
                out.append(ch)
        # Eerste ronde mist de drone op kanaal 100 (zwakke verbinding)
        if self.air.sweeps <= 8:
            out = [c for c in out if c != 100]
        return tuple(sorted(out))


def setup(air, dongles):
    crazyradio.get_serials = lambda: tuple(f"S{i}" for i in range(dongles))
    radiodriver.RadioManager.open = staticmethod(lambda dev: FakeRadio(dev, air))
    drv._drivers_ready = True


def uris(found):
    return sorted(u.split("radio://")[1] for u in found)


print("Zoeken naar drones")
air = FakeAir()
air.add(80, "2M", 0xE7E7E7E7E7, hears={1})        # alleen te horen door Crazyradio 1
air.add(100, "2M", 0xE7E7E7E7E8, hears={0})       # zwak: wordt in de eerste ronde gemist
air.add(20, "250K", 0xE7E7E7E7EC, hears={0})      # adres buiten het snelle bereik
setup(air, 2)

found = drv.scan([], [])
check("vindt een drone die alleen de tweede Crazyradio hoort", any("/80/2M/E7E7E7E7E7" in u for u in found), found)
check("vindt een drone die in de eerste ronde gemist wordt (tweede ronde)", any("/100/2M/E7E7E7E7E8" in u for u in found), found)
check("snel zoeken vindt het adres EC niet", not any("E7E7E7E7EC" in u for u in found), found)
found = drv.scan([], [], thorough=True)
check("grondig zoeken vindt ook het adres EC en snelheid 250K", any("/20/250K/E7E7E7E7EC" in u for u in found), found)
check("elke drone komt één keer voor", len(found) == 3, found)

air = FakeAir()
air.add(100, "2M", 0xE7E7E7E7E8, hears={0})
air.sweeps = -10 ** 6                                   # de sweep mist deze drone altijd
setup(air, 1)
found = drv.scan([], ["radio://0/100/2M/E7E7E7E7E8"])
check("bekende drone wordt direct benaderd, ook als de sweep hem mist", uris(found) == ["0/100/2M/E7E7E7E7E8"], found)
air.drones.clear()
found = drv.scan([0xE7E7E7E7E9], [])
check("niets in de lucht: lege lijst, geen fout", found == [], found)

setup(FakeAir(), 0)
try:
    drv.scan([], [])
    check("geen Crazyradio: duidelijke fout", False)
except RuntimeError as e:
    check("geen Crazyradio: duidelijke fout", "Geen Crazyradio" in str(e))
from core.errors import explain  # noqa: E402
check("foutmelding in gewone taal", "Crazyradio" in explain(RuntimeError("Geen Crazyradio gevonden")))
print(f"\n{sum(RESULTS)} van {len(RESULTS)} tests gelukt")
sys.exit(0 if all(RESULTS) else 1)
