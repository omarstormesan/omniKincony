# OmniData v10.0 — dio.py — Digital I/O
from machine import Pin, ADC
import config

_inputs = {}
_outputs = {}
_adcs = {}

def init():
    for name, pin_num in config.DI_PINS.items():
        _inputs[name] = Pin(pin_num, Pin.IN)
    for name, pin_num in config.DO_PINS.items():
        _outputs[name] = Pin(pin_num, Pin.OUT, value=0)
    for name, pin_num in getattr(config, "ADC_PINS", {}).items():
        _adcs[name] = ADC(Pin(pin_num))
        _adcs[name].atten(ADC.ATTN_11DB)
    print("DIO OK: {} IN {}, {} OUT {}".format(
        len(_inputs), list(_inputs.keys()),
        len(_outputs), list(_outputs.keys())))

def read_all():
    inputs = {n: p.value() for n, p in _inputs.items()}
    outputs = {n: p.value() for n, p in _outputs.items()}
    analog = {}
    for n, adc in _adcs.items():
        raw = adc.read()
        analog[n] = {"raw": raw, "voltage": round(raw * 3.3 / 4095, 3)}
    return {"inputs": inputs, "outputs": outputs, "analog": analog}

def set_output(channel, value):
    ch = str(channel)
    if ch in _outputs:
        _outputs[ch].value(int(value))
        return True
    # Try numeric match
    for name, pin in _outputs.items():
        if ch == str(config.DO_PINS.get(name, -1)):
            pin.value(int(value))
            return True
    return False
