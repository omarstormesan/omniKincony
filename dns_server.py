# OmniData v10.0 — dns_server.py — Captive portal DNS
# Responds to ALL DNS queries with the AP IP address.
# This triggers the "Sign in to network" popup on phones/laptops.
import socket, struct, gc

_srv = None
_running = False

def start(ip="192.168.4.20"):
    """Start DNS server in background (non-blocking via poll)."""
    global _srv, _running
    if _running:
        return
    try:
        _srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        _srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        _srv.bind(("0.0.0.0", 53))
        _srv.setblocking(False)
        _running = True
        print("DNS captive portal on :53 ->", ip)
    except Exception as e:
        print("DNS start err:", e)
        _running = False

def poll(ip="192.168.4.20"):
    """Call periodically from main loop to handle DNS queries."""
    if not _running or not _srv:
        return
    try:
        data, addr = _srv.recvfrom(256)
    except OSError:
        return  # no data available
    if len(data) < 12:
        return
    try:
        # Build minimal DNS response
        # Transaction ID + flags (standard response, no error)
        resp = data[:2]  # transaction ID
        resp += b"\x81\x80"  # flags: response, recursion available
        resp += data[4:6]  # questions count
        resp += data[4:6]  # answers count (same as questions)
        resp += b"\x00\x00\x00\x00"  # authority + additional = 0

        # Copy question section
        ptr = 12
        while ptr < len(data):
            if data[ptr] == 0:
                ptr += 5  # null + type(2) + class(2)
                break
            ptr += data[ptr] + 1
        resp += data[12:ptr]

        # Answer: pointer to name + type A + class IN + TTL 60 + IP
        resp += b"\xc0\x0c"  # pointer to name in question
        resp += b"\x00\x01"  # type A
        resp += b"\x00\x01"  # class IN
        resp += b"\x00\x00\x00\x3c"  # TTL 60s
        resp += b"\x00\x04"  # data length 4
        # IP address bytes
        parts = ip.split(".")
        resp += bytes(int(p) for p in parts)

        _srv.sendto(resp, addr)
    except Exception:
        pass
    gc.collect()

def stop():
    global _srv, _running
    _running = False
    if _srv:
        try:
            _srv.close()
        except:
            pass
        _srv = None

def is_running():
    return _running
