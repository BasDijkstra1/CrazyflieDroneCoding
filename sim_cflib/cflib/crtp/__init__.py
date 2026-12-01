"""Nagebootste cflib.crtp: er is geen radio, alleen de simulatie."""
SIM_URI = "radio://0/80/2M/E7E7E7E7E7"


def init_drivers(enable_debug_driver=False, enable_serial_driver=False):
    pass


def scan_interfaces(address=None):
    return [[SIM_URI, "simulatie"]]


def get_interfaces_status():
    return {"radio": "simulatie"}
