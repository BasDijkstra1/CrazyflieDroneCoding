"""
Camerabeeld van het AI-deck via wifi.

Het AI-deck moet het voorbeeld "wifi-img-streamer" (aideck-gap8-examples) draaien.
Verbind de pc met de wifi van het AI-deck (standaard IP 192.168.4.1, poort 5000),
of laat het AI-deck met jouw netwerk verbinden en vul dat IP-adres in.

Protocol (CPX over TCP), zoals in opencv-viewer.py van Bitcraze:
  pakketkop   4 bytes '<HBB'  lengte, routing, functie
  beeldkop    lengte-2 bytes '<BHHBBI'  magic 0xBC, breedte, hoogte, diepte, formaat, grootte
  daarna stukjes (elk met een pakketkop) tot het hele beeld binnen is
  formaat 0 = ruw (Bayer), anders JPEG
"""

import io
import socket
import struct
import threading
import time

import numpy as np
from PIL import Image


def bayer_to_rgb(raw, width, height):
    """Eenvoudige omzetting: elk blokje van 2x2 pixels (B G / G R) wordt één kleurpixel."""
    img = np.frombuffer(raw, dtype=np.uint8)[: width * height].reshape(height, width)
    h, w = height // 2 * 2, width // 2 * 2
    img = img[:h, :w].astype(np.uint16)
    b = img[0::2, 0::2]
    g = (img[0::2, 1::2] + img[1::2, 0::2]) // 2
    r = img[1::2, 1::2]
    return np.dstack([r, g, b]).astype(np.uint8)


class CameraStream:
    def __init__(self):
        self.host = None
        self.port = None
        self.running = False
        self.error = ""
        self.frames = 0
        self.fps = 0.0
        self.size = None
        self.jpeg = None
        self._sock = None
        self._thread = None

    def snapshot(self):
        return {"running": self.running, "error": self.error, "frames": self.frames,
                "fps": round(self.fps, 1), "size": self.size, "host": self.host, "port": self.port}

    def start(self, host, port):
        self.stop()
        self.host, self.port = host, int(port)
        self.error, self.frames, self.fps, self.jpeg = "", 0, 0.0, None
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self.running = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def _rx(self, size):
        data = bytearray()
        while len(data) < size:
            chunk = self._sock.recv(size - len(data))
            if not chunk:
                raise ConnectionError("AI-deck heeft de verbinding gesloten")
            data.extend(chunk)
        return bytes(data)

    def _run(self):
        try:
            self._sock = socket.create_connection((self.host, self.port), timeout=4)
            self._sock.settimeout(4)
            last = time.time()
            while self.running:
                length, _, _ = struct.unpack("<HBB", self._rx(4))
                header = self._rx(length - 2)
                if len(header) < 11 or header[0] != 0xBC:
                    continue   # geen beeldkop, overslaan
                magic, width, height, depth, fmt, size = struct.unpack("<BHHBBI", header[:11])
                stream = bytearray()
                while len(stream) < size:
                    length, _, _ = struct.unpack("<HBB", self._rx(4))
                    stream.extend(self._rx(length - 2))
                if fmt == 0:
                    img = Image.fromarray(bayer_to_rgb(bytes(stream), width, height))
                    out = io.BytesIO()
                    img.save(out, format="JPEG", quality=85)
                    self.jpeg = out.getvalue()
                else:
                    self.jpeg = bytes(stream)
                self.size = [width, height]
                self.frames += 1
                now = time.time()
                self.fps = 0.8 * self.fps + 0.2 * (1.0 / max(now - last, 1e-3))
                last = now
        except (OSError, ConnectionError, struct.error) as e:
            if self.running:
                self.error = (f"Geen beeld van {self.host}:{self.port}. Is de pc verbonden met de "
                              f"wifi van het AI-deck en draait het voorbeeld wifi-img-streamer? ({e})")
        finally:
            self.running = False
