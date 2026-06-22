# OmniData v27-A2 v10.0 — boot.py
import gc
gc.collect()
gc.threshold(gc.mem_free() // 4 + gc.mem_alloc())

# Disable USB REPL so disconnecting Thonny doesn't break the async loop
try:
    import os
    os.dupterm(None, 0)
except Exception:
    pass
