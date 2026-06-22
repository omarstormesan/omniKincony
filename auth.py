# OmniData v10.0 — auth.py — Basic token auth for web interface
import time, os, config

_tokens = {}  # token -> expiry timestamp

def _random_hex(n=16):
    try:
        return "".join("%02x" % b for b in os.urandom(n))
    except:
        import random
        return "".join("%02x" % random.getrandbits(8) for _ in range(n))

def login(user, password):
    """Validate credentials, return token or None."""
    if user == config.AUTH_USER and password == config.AUTH_PASS:
        token = _random_hex(16)
        _tokens[token] = time.time() + config.AUTH_TOKEN_HOURS * 3600
        _cleanup()
        return token
    return None

def check(token):
    """Return True if token is valid and not expired."""
    if not token:
        return False
    expiry = _tokens.get(token)
    if expiry is None:
        return False
    if time.time() > expiry:
        del _tokens[token]
        return False
    return True

def _cleanup():
    """Remove expired tokens."""
    now = time.time()
    expired = [t for t, exp in _tokens.items() if now > exp]
    for t in expired:
        del _tokens[t]
