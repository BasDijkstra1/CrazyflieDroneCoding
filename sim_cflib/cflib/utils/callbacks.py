class Caller:
    def __init__(self):
        self.callbacks = []

    def add_callback(self, cb):
        if cb not in self.callbacks:
            self.callbacks.append(cb)

    def remove_callback(self, cb):
        if cb in self.callbacks:
            self.callbacks.remove(cb)

    def call(self, *args):
        for cb in list(self.callbacks):
            cb(*args)
