import queue


class SyncLogger:
    def __init__(self, crazyflie, log_config):
        self._cf = crazyflie.cf if hasattr(crazyflie, "cf") else crazyflie
        self._configs = log_config if isinstance(log_config, list) else [log_config]
        self._queue = queue.Queue()
        self._connected = False

    def connect(self):
        for c in self._configs:
            self._cf.log.add_config(c)
            c.data_received_cb.add_callback(self._got)
            c.start()
        self._connected = True

    def disconnect(self):
        for c in self._configs:
            c.stop()
            c.data_received_cb.remove_callback(self._got)
        self._connected = False

    def is_connected(self):
        return self._connected

    def _got(self, ts, data, conf):
        self._queue.put([ts, data, conf])

    def __iter__(self):
        return self

    def __next__(self):
        return self._queue.get()

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
