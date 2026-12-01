class CRTPPort:
    CONSOLE, PARAM, COMMANDER, MEM, LOGGING, LOCALIZATION, COMMANDER_GENERIC = 0x00, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07
    SETPOINT_HL, PLATFORM, LINKCTRL, ALL = 0x08, 0x0D, 0x0F, 0xFF


class CRTPPacket:
    def __init__(self, header=0, data=None):
        self.header = header
        self.data = data or b""
        self.port = 0
        self.channel = 0

    def set_header(self, port, channel):
        self.port, self.channel = port, channel
