"""
Sturen met snelheid en hoogte.

Dit is de enige plek waar de vluchtcode met de drone praat. Wil je later een
ander type drone gebruiken, dan schrijf je een klasse met dezelfde twee
functies (hover en stop) en verandert de rest niet.
"""


class HoverCommander:
    def __init__(self, cf_commander):
        self._c = cf_commander

    def hover(self, vx, vy, yaw_rate_ccw, z):
        """vx vooruit, vy links (m/s), yaw_rate_ccw tegen de klok in (graden/s), z in m."""
        # Bij de Crazyflie is een positieve yawrate met de klok mee, daarom het min-teken.
        self._c.send_hover_setpoint(vx, vy, -yaw_rate_ccw, z)

    def stop(self):
        """Motoren uit en de commander vrijgeven."""
        self._c.send_stop_setpoint()
        self._c.send_notify_setpoint_stop()
