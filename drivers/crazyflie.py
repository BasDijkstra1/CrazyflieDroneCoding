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
              + [(f"motor.m{i}", "uint16_t") for i in range(1, 5)])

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


def scan(addresses):
    """
    Zoekt op alle kanalen naar drones. Een Crazyradio vindt alleen drones waarvan hij
    het adres kent, daarom wordt gezocht op het standaardadres en op elk adres uit
    de instellingen. Duurt een paar seconden per adres.
    """
    import cflib.crtp
    _init_drivers()
    found = []
    for address in [DEFAULT_ADDRESS] + [a for a in addresses if a != DEFAULT_ADDRESS]:
        for item in cflib.crtp.scan_interfaces(address):
            uri = normalize(item[0], address)
            if uri.startswith("radio://") and uri not in found:
                found.append(uri)
    return found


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
                else:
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
