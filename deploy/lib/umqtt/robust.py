# umqtt/robust.py — Auto-reconnecting MQTT client
# PATCHED hotfix19: limited retries to prevent blocking
import time
from .simple import MQTTClient as _MQTTClient

class MQTTClient(_MQTTClient):
    DELAY = 2
    DEBUG = False
    MAX_RETRIES = 1  # hotfix19: only 1 retry (total 2 attempts max)

    def delay(self, i):
        time.sleep(self.DELAY)

    def reconnect(self):
        """Try to reconnect with limited attempts. Raises on failure."""
        i = 0
        while i <= self.MAX_RETRIES:
            try:
                return super().connect(False)
            except OSError as e:
                i += 1
                if i > self.MAX_RETRIES:
                    raise  # Let caller handle it
                self.delay(i)

    def publish(self, topic, msg, retain=False, qos=0):
        try:
            return super().publish(topic, msg, retain, qos)
        except OSError:
            self.reconnect()
            return super().publish(topic, msg, retain, qos)

    def wait_msg(self):
        try:
            return super().wait_msg()
        except OSError:
            self.reconnect()
            return super().wait_msg()
