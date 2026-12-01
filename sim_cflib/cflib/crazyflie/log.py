import threading
import time

from cflib._wereld import world
from cflib.utils.callbacks import Caller


class LogVariable:
    def __init__(self, name, fetch_as="float"):
        self.name = name
        self.fetch_as = fetch_as


class LogConfig:
    def __init__(self, name, period_in_ms):
        self.name = name
        self.period_in_ms = period_in_ms
        self.variables = []
        self.data_received_cb = Caller()
        self.started_cb = Caller()
        self.error_cb = Caller()
        self.cf = None
        self.valid = True
        self._running = False

    def add_variable(self, name, fetch_as="float"):
        world().log_value(name)          # bestaat hij niet, dan meteen een duidelijke fout
        self.variables.append(LogVariable(name, fetch_as))

    def create(self):
        pass

    def start(self):
        if self._running:
            return
        self._running = True
        threading.Thread(target=self._run, daemon=True).start()
        self.started_cb.call(self, True)

    def stop(self):
        self._running = False

    def delete(self):
        self._running = False

    def _run(self):
        t0 = time.time()
        while self._running:
            time.sleep(max(self.period_in_ms, 10) / 1000)
            if not self._running:
                return
            data = {v.name: world().log_value(v.name) for v in self.variables}
            self.data_received_cb.call(int((time.time() - t0) * 1000), data, self)


class Log:
    def __init__(self, cf):
        self.cf = cf
        self.log_blocks = []
        self.toc = None

    def add_config(self, logconf):
        logconf.cf = self.cf
        self.log_blocks.append(logconf)

    def reset(self):
        for b in self.log_blocks:
            b.stop()
        self.log_blocks = []
