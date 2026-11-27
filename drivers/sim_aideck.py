"""
Nep-AI-deck: stuurt testbeelden via TCP, in hetzelfde protocol als het echte AI-deck.
Wordt gestart in simulatie. Verbind de camera dan met 127.0.0.1 en poort PORT.
"""

import socket
import struct
import threading
import time

import numpy as np

PORT = 5055
WIDTH, HEIGHT = 324, 244
_started = False


def _frame(t):
    """Ruw Bayer-beeld: kleurvlakken met een bewegende balk."""
    y, x = np.mgrid[0:HEIGHT, 0:WIDTH]
    img = ((x * 255 // WIDTH) ^ (y * 255 // HEIGHT)).astype(np.uint8)
    bar = int((t * 60) % WIDTH)
    img[:, max(bar - 6, 0):bar + 6] = 255
    return img.tobytes()


def _serve(conn):
    try:
        while True:
            raw = _frame(time.time())
            header = struct.pack("<BHHBBI", 0xBC, WIDTH, HEIGHT, 1, 0, len(raw))
            conn.sendall(struct.pack("<HBB", len(header) + 2, 0x09, 0x00) + header)
            for i in range(0, len(raw), 1000):
                part = raw[i:i + 1000]
                conn.sendall(struct.pack("<HBB", len(part) + 2, 0x09, 0x00) + part)
            time.sleep(0.1)
    except OSError:
        pass
    finally:
        conn.close()


def start():
    """Start de nepserver één keer. Geeft de poort terug."""
    global _started
    if _started:
        return PORT
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", PORT))
    srv.listen(4)
    _started = True

    def accept():
        while True:
            conn, _ = srv.accept()
            threading.Thread(target=_serve, args=(conn,), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    return PORT
