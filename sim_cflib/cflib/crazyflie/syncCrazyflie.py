from cflib.crazyflie import Crazyflie


class SyncCrazyflie:
    def __init__(self, link_uri, cf=None):
        self._link_uri = link_uri
        self.cf = cf if cf is not None else Crazyflie()
        self._is_link_open = False

    def open_link(self):
        if self._is_link_open:
            raise Exception("Link already open")
        self.cf.open_link(self._link_uri)
        self._is_link_open = True

    def close_link(self):
        self.cf.close_link()
        self._is_link_open = False

    def wait_for_params(self):
        pass

    def is_link_open(self):
        return self._is_link_open

    def __enter__(self):
        self.open_link()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close_link()
