"""
Echte Crazyflie via de Crazyradio.

open_link() geeft een object terug met:
  .cf.commander   send_hover_setpoint, send_stop_setpoint, send_notify_setpoint_stop
  .cf.param       get_value(naam), set_value(naam, waarde)
  .cf.platform    send_arming_request(True), send_crash_recovery_request() (nieuwere cflib)
  .close_link()
en roept on_data(dict) aan met metingen, met de namen van de Crazyflie-logvariabelen
(zie POSE_VARS, IMU_VARS en RANGE_VARS). Afstanden in mm, 8000 = niets gezien.
"""

import re
import time

import config
from core.sensors import RANGE_NAMES

POSE_VARS = [
    ("stateEstimate.x", "float"), ("stateEstimate.y", "float"), ("stateEstimate.z", "float"),
    ("stabilizer.roll", "float"), ("stabilizer.pitch", "float"), ("stabilizer.yaw", "float"),
]
IMU_VARS = [
    ("gyro.x", "float"), ("gyro.y", "float"), ("gyro.z", "float"),
    ("acc.x", "float"), ("acc.y", "float"), ("acc.z", "float"),
    ("supervisor.info", "uint16_t"),   # mag de drone vliegen? (zie core/sensors.py)
]
RANGE_VARS = ([(f"range.{r}", "uint16_t") for r in RANGE_NAMES]
              + [("range.zrange", "uint16_t"), ("pm.vbat", "float")]
              + [(f"motor.m{i}", "uint16_t") for i in range(1, 5)]
              + [("motion.squal", "uint8_t")])     # kwaliteit van wat het Flow deck ziet (alleen met Flow deck)
OPTIONAL_VARS = {"motion.squal"}       # niet melden als de drone deze niet heeft

_drivers_ready = False


def _init_drivers():
    global _drivers_ready
    if not _drivers_ready:
        import cflib.crtp
        cflib.crtp.init_drivers()
        _drivers_ready = True


DEFAULT_ADDRESS = 0xE7E7E7E7E7
_URI = re.compile(r"^radio://(\d+)/(\d+)/(\w+)(?:/([0-9A-Fa-f]{10}))?")


def address_of(uri):
    """Het adres uit een uri, bijvoorbeeld 0xE7E7E7E702. Standaardadres als er geen staat."""
    m = _URI.match(uri or "")
    return int(m.group(4), 16) if m and m.group(4) else DEFAULT_ADDRESS


def normalize(uri, address):
    """Altijd in de vorm radio://0/80/2M/E7E7E7E702, zodat hij te vergelijken is."""
    m = _URI.match(uri)
    if not m:
        return uri
    addr = m.group(4) or f"{address:010X}"
    return f"radio://{m.group(1)}/{m.group(2)}/{m.group(3)}/{addr.upper()}"


def same_drone(a, b):
    """Zelfde kanaal, snelheid en adres. Welke Crazyradio (radio://0 of /1) maakt niet uit."""
    ma, mb = _URI.match(a or ""), _URI.match(b or "")
    if not ma or not mb:
        return a == b
    return (ma.group(2), ma.group(3).upper(), address_of(a)) == (mb.group(2), mb.group(3).upper(), address_of(b))


def merge_duplicates(uris, known_uris=()):
    """
    Eén drone antwoordt bij het zoeken vaak op meerdere plekken: buurkanalen (79, 80, 81) en soms
    ook op een andere snelheid. Dat is dan toch maar één drone. Hier blijft per drone één uri over:
    een bekende uri als die erbij zit, anders de snelste snelheid en het middelste kanaal.
    Drones met hetzelfde adres die meer dan 2 kanalen uit elkaar liggen, tellen als verschillend.
    """
    order = {"2M": 0, "1M": 1, "250K": 2}
    items = []
    for u in uris:
        m = _URI.match(u or "")
        if not m:
            items.append((u, None, None, None))
        else:
            items.append((u, address_of(u), int(m.group(2)), m.group(3).upper()))
    clusters = []
    for it in sorted([i for i in items if i[1] is not None], key=lambda i: (i[1], i[2])):
        last = clusters[-1] if clusters else None
        if last and last[-1][1] == it[1] and it[2] - max(x[2] for x in last) <= 2:
            last.append(it)
        else:
            clusters.append([it])
    result = [i[0] for i in items if i[1] is None]
    for cl in clusters:
        known = [k for k in known_uris if any(same_drone(k, x[0]) for x in cl)]
        if known:
            result.append(next(x[0] for x in cl if same_drone(known[0], x[0])))
            continue
        best = min(order.get(x[3], 9) for x in cl)
        pick = sorted([x for x in cl if order.get(x[3], 9) == best], key=lambda x: x[2])
        result.append(pick[len(pick) // 2][0])
    return result


RATES = (("250K", "DR_250KPS"), ("1M", "DR_1MPS"), ("2M", "DR_2MPS"))
QUICK_RATES = ("2M",)        # snel zoeken: alleen 2M, de standaard van de Crazyflie (grondig: alle snelheden)
QUICK_EXTRA = 4              # snel zoeken: ook de adressen E8 t/m EB naast het standaardadres
THOROUGH_RANGE = 16          # grondig zoeken: alle adressen E7E7E7E7E0 t/m E7E7E7E7EF
SCAN_PASSES = 2              # zoveel keer langs alle kanalen; een drone die één keer gemist wordt, wordt toch gevonden
PROBE_TRIES = 6              # bekende drones: zoveel pogingen op hun eigen kanaal en adres
SCAN_MAX_TIME = (20.0, 90.0) # s: snel / grondig zoeken stopt hoe dan ook na deze tijd
SLOW_PACKET = 0.5            # s: duurt één pakketje langer, dan reageert de Crazyradio niet goed
LINK_ARC = 3                 # zoveel herhalingen gebruikt cflib voor een verbinding (_nr_of_arc_retries)


def dongle_count():
    """Aantal aangesloten Crazyradio's (USB-sticks)."""
    from cflib.drivers import crazyradio
    return len(crazyradio.get_serials())


def _address_bytes(address):
    import binascii
    import struct
    return struct.unpack("<BBBBB", binascii.unhexlify("{:0>10X}".format(address)))


def _uri(dev, channel, rate, address):
    return f"radio://{dev}/{channel}/{rate}/{address:010X}"


def scan(addresses, known_uris=(), thorough=False, progress=lambda text, part=None: None):
    """
    Zoekt alle drones, met elke aangesloten Crazyradio.

    1. Bekende drones (uit de instellingen) worden direct benaderd op hun eigen kanaal en adres,
       meerdere keren. Dat is de betrouwbaarste manier om ze te vinden.
    2. Daarna wordt kanaal voor kanaal gezocht op het standaardadres, op elk adres uit de instellingen
       en op een rij gangbare adressen (E8 t/m EB; bij grondig zoeken E0 t/m EF). Snel zoeken doet
       alleen 2M, grondig zoeken alle snelheden. Dat gebeurt SCAN_PASSES keer.

    De Crazyradio wordt gedeeld met de drones die al verbonden zijn. Daarom gaat elk pakketje los
    door de wachtrij van cflib: verbonden drones blijven tussendoor gewoon bereikbaar. Zoeken stopt
    na SCAN_MAX_TIME, en meteen als de Crazyradio niet meer antwoordt, zodat het nooit blijft hangen.
    progress("", deel) krijgt de voortgang (deel van 0 tot 1), progress(tekst) een melding.

    Een Crazyradio hoort alleen drones met het adres dat hij probeert. Een drone met een heel
    ander adres vind je dus alleen als dat adres in de instellingen staat.
    """
    from cflib.crtp.radiodriver import RadioManager
    from cflib.drivers import crazyradio

    _init_drivers()
    n = dongle_count()
    if n == 0:
        raise RuntimeError("Geen Crazyradio gevonden")

    sweep = {DEFAULT_ADDRESS} | set(addresses)
    if thorough:
        sweep |= {0xE7E7E7E7E0 + i for i in range(THOROUGH_RANGE)}
    else:
        sweep |= {DEFAULT_ADDRESS + i for i in range(1, QUICK_EXTRA + 1)}
    sweep = sorted(sweep)
    rates = [r for r in RATES if thorough or r[0] in QUICK_RATES]
    deadline = time.time() + SCAN_MAX_TIME[1 if thorough else 0]
    steps = n * SCAN_PASSES * len(sweep) * len(rates)
    done = 0

    found = []

    def add(uri):
        if not any(same_drone(uri, u) for u in found):
            found.append(uri)

    def ping(radio):
        start = time.time()
        ack = radio.send_packet((0xFF,))
        if time.time() - start > SLOW_PACKET:
            raise RuntimeError("De Crazyradio reageert niet goed. Haal hem uit de USB-poort, "
                               "steek hem er weer in en zoek opnieuw")
        return ack is not None and ack.ack

    stopped = False
    for dev in range(n):
        radio = RadioManager.open(dev)
        try:
            # 1. bekende drones rechtstreeks benaderen
            for uri in known_uris:
                m = _URI.match(uri or "")
                if not m:
                    continue
                address = address_of(uri)
                rate = m.group(3).upper()
                code = dict(RATES).get(rate)
                if code is None:
                    continue
                radio.set_channel(int(m.group(2)))
                radio.set_address(_address_bytes(address))
                radio.set_data_rate(getattr(crazyradio.Crazyradio, code))
                for _ in range(PROBE_TRIES):
                    if ping(radio):
                        add(_uri(dev, int(m.group(2)), rate, address))
                        break
            # 2. kanaal voor kanaal afzoeken, met minder herhalingen per pakketje (sneller)
            radio.set_arc(1)
            for _ in range(SCAN_PASSES):
                for address in sweep:
                    radio.set_address(_address_bytes(address))
                    for rate, code in rates:
                        radio.set_data_rate(getattr(crazyradio.Crazyradio, code))
                        for channel in range(126):
                            if time.time() > deadline:
                                stopped = True
                                break
                            radio.set_channel(channel)
                            if ping(radio):
                                add(_uri(dev, channel, rate, address))
                        done += 1
                        progress("", done / steps)
                        if stopped:
                            break
                    if stopped:
                        break
                if stopped:
                    break
        finally:
            try:
                radio.set_arc(LINK_ARC)      # verbonden drones weer met de gewone herhalingen
                radio.close()
            except Exception:
                pass
        if stopped:
            break
    if stopped:
        progress(f"Zoeken gestopt na {SCAN_MAX_TIME[1 if thorough else 0]:.0f} s. Wat tot dan gevonden is, "
                 "staat in de lijst")
    return found


# Ruwe CRTP-pakketjes voor de noodstop: (header, data). Header = poort << 4 | 0x0C | kanaal.
STOP_PACKETS = (
    (0x7C, (0x00,)),          # commander generic: stop-setpoint, motoren uit
    (0x9D, (0x01, 0x00)),     # supervisor: ontarmen (firmware met CRTP-protocol 12 of nieuwer)
    (0xDC, (0x01, 0x00)),     # platform: ontarmen (oudere firmware)
)


def stop_raw(uris, duration=0.4, wait_free=1.5, max_time=2.0):
    """
    Noodstop zonder verbinding op te bouwen: stuurt meteen stop- en ontarmpakketjes naar elke drone.
    Een gewone verbinding (SyncCrazyflie) moet eerst de lijsten met parameters ophalen en dat duurt
    seconden; dit gaat binnen een fractie van een seconde. Bedoeld voor als een script de radio had:
    dat script is dan net gestopt, dus de Crazyradio kan heel even nog bezet zijn (wait_free).
    Een drone met safelink verwacht een wisselend volgnummer in de header (bit 3); daarom gaat elk
    pakketje met beide waarden. Dubbel stoppen of ontarmen kan geen kwaad.
    Stuurt minstens duration seconden; zolang een drone nog geen ack gaf, doorgaan tot max_time.
    Geeft de uri's terug die een ack gaven.
    """
    from cflib.crtp.radiodriver import RadioManager
    from cflib.drivers import crazyradio

    _init_drivers()
    reached = set()
    radios = {}
    end_free = time.time() + wait_free
    try:
        for uri in uris:
            m = _URI.match(uri or "")
            if not m:
                continue
            dev = int(m.group(1))
            while dev not in radios:
                try:
                    radios[dev] = RadioManager.open(dev)
                except Exception:
                    if time.time() > end_free:
                        raise
                    time.sleep(0.05)
        start = time.time()
        while True:
            elapsed = time.time() - start
            if elapsed > max_time or (elapsed > duration and len(reached) >= len(set(uris))):
                break
            for uri in uris:
                m = _URI.match(uri or "")
                if not m or int(m.group(1)) not in radios:
                    continue
                radio = radios[int(m.group(1))]
                code = dict(RATES).get(m.group(3).upper(), "DR_2MPS")
                radio.set_channel(int(m.group(2)))
                radio.set_address(_address_bytes(address_of(uri)))
                radio.set_data_rate(getattr(crazyradio.Crazyradio, code))
                for header, data in STOP_PACKETS:
                    for seq in (0x00, 0x08):
                        ack = radio.send_packet((header & ~0x08 | seq,) + data)
                        if ack is not None and ack.ack:
                            reached.add(uri)
            time.sleep(0.02)
    finally:
        for radio in radios.values():
            try:
                radio.close()
            except Exception:
                pass
    return sorted(reached)


def open_link(name, cfg, on_data, on_lost, on_quality, warn):
    from cflib.crazyflie import Crazyflie
    from cflib.crazyflie.log import LogConfig
    from cflib.crazyflie.syncCrazyflie import SyncCrazyflie

    _init_drivers()
    cf = Crazyflie(rw_cache=config.CACHE_DIR)
    scf = SyncCrazyflie(cfg["uri"], cf=cf)
    scf.open_link()
    try:
        cf.connection_lost.add_callback(on_lost)
        cf.disconnected.add_callback(on_lost)
        if hasattr(cf, "link_quality_updated"):
            cf.link_quality_updated.add_callback(on_quality)

        # Een logblok mag maximaal 26 bytes zijn, daarom drie blokken.
        for label, period, variables in (("pose", config.LOG_PERIOD_MS, POSE_VARS),
                                         ("imu", 100, IMU_VARS),
                                         ("ranges", config.LOG_PERIOD_MS, RANGE_VARS)):
            lc = LogConfig(name=f"{label}_{name}", period_in_ms=period)
            for var, typ in variables:
                if cf.log.toc.get_element_by_complete_name(var) is not None:
                    lc.add_variable(var, typ)
                elif var not in OPTIONAL_VARS:
                    warn(f"{name}: {var} zit niet in de firmware, wordt overgeslagen")
            if not lc.variables:
                continue
            cf.log.add_config(lc)
            lc.data_received_cb.add_callback(lambda ts, data, conf: on_data(data))
            lc.start()
    except Exception:
        scf.close_link()
        raise
    return scf


def watch_log(scf, names, on_data):
    """Logblok met de gekozen variabelen (max 26 bytes, dus hooguit 6 stuks)."""
    from cflib.crazyflie.log import LogConfig
    cf = scf.cf
    lc = LogConfig(name="watch", period_in_ms=100)
    for name in names[:6]:
        if cf.log.toc.get_element_by_complete_name(name) is not None:
            lc.add_variable(name)   # type komt uit de firmware
    if not lc.variables:
        return None
    cf.log.add_config(lc)
    lc.data_received_cb.add_callback(lambda ts, data, conf: on_data(data))
    lc.start()

    class Handle:
        def stop(self):
            try:
                lc.stop()
                lc.delete()
            except Exception:
                pass
    return Handle()
