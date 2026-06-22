# OmniData v10.0 — modbus_master.py — UART RS485 init
from machine import UART, Pin
import config, gc

_uart = None

def init():
    global _uart
    gc.collect()
    _uart = UART(config.UART_ID, baudrate=config.UART_BAUD,
                 tx=Pin(config.UART_TX), rx=Pin(config.UART_RX),
                 timeout=100, timeout_char=50)
    print("UART RS485 OK (TX={} RX={})".format(config.UART_TX, config.UART_RX))

def get_uart():
    return _uart

def close():
    global _uart
    if _uart:
        _uart.deinit()
        _uart = None
