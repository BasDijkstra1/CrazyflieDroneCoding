"""
Drivers: de verbinding met de drone zelf.

  crazyflie.py   echte Crazyflie via de Crazyradio (cflib)
  sim.py         nepdrone in een nepkamer, om zonder drones te testen
  sim_world.py   de nepkamer

Een ander type drone aansluiten: maak een bestand met een functie open_link()
die hetzelfde teruggeeft als crazyflie.open_link (zie de uitleg daar), en kies
het hieronder. De rest van de code verandert niet.
"""


def scan(sim, addresses, known_uris=(), thorough=False, progress=lambda text: None):
    """Zoekt drones in de buurt. Geeft een lijst met adressen (radio://...) terug."""
    if sim:
        from drivers.sim import scan as _scan
    else:
        from drivers.crazyflie import scan as _scan
    return _scan(addresses, known_uris, thorough, progress)


def open_link(name, cfg, sim, on_data, on_lost, on_quality, warn):
    if sim:
        from drivers.sim import open_link as _open
    else:
        from drivers.crazyflie import open_link as _open
    return _open(name, cfg, on_data, on_lost, on_quality, warn)


def param_names(scf):
    """Alle parameters die deze drone kent, als 'groep.naam'."""
    toc = getattr(getattr(scf.cf.param, "toc", None), "toc", None) or {}
    return sorted(f"{g}.{n}" for g, names in toc.items() for n in names)


def log_names(scf):
    """Alle logvariabelen die deze drone kent, als 'groep.naam'."""
    if hasattr(scf, "body"):   # simulator: alles wat de nepdrone meestuurt
        return sorted(scf.body._sample())
    toc = getattr(getattr(scf.cf.log, "toc", None), "toc", None) or {}
    return sorted(f"{g}.{n}" for g, names in toc.items() for n in names)


def watch_log(scf, names, on_data):
    """Extra logvariabelen laten meesturen. Geeft een object met stop() terug, of None."""
    if hasattr(scf, "body"):
        return None   # de simulator stuurt al alles mee
    from drivers.crazyflie import watch_log as _watch
    return _watch(scf, names, on_data)
