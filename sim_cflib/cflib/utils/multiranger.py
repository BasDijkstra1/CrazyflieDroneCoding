from cflib._wereld import world


class Multiranger:
    """Zoals cflib.utils.multiranger: afstanden in meter, None als hij niets ziet."""

    def __init__(self, crazyflie, rate_ms=100, zranger=False):
        self._zranger = zranger

    def _r(self, key):
        return world().ranges()[key]

    @property
    def front(self):
        return self._r("front")

    @property
    def back(self):
        return self._r("back")

    @property
    def left(self):
        return self._r("left")

    @property
    def right(self):
        return self._r("right")

    @property
    def up(self):
        return self._r("up")

    @property
    def down(self):
        z = world().z
        return z if z < 4.0 else None

    def start(self):
        pass

    def stop(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass
