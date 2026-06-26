# OmniData v10.0 — network_manager.py (hotfix16: DHCP/Static exclusive)
import network, time, gc, machine
import config, config_store

_sta = None
_ap = None
_eth = None
_device_mac = ""
_eth_reinit_fails = 0
_ETH_REINIT_MAX = 3

def _mac6():
    """Get last 6 hex chars of unique_id for device identification."""
    global _device_mac
    if not _device_mac:
        uid = machine.unique_id()
        _device_mac = "".join("%02X" % b for b in uid[-3:])
    return _device_mac

def get_mac6():
    return _mac6()

def get_device_id():
    """Return stored device_id or generate default."""
    did = config_store.get_value("device_id")
    if not did:
        did = "OMNI-" + _mac6()
        config_store.set_value("device_id", did)
    return did

# ── Ethernet ──────────────────────────────────────────────

def init_ethernet():
    """Initialize Ethernet. Returns (ip, subnet, gw, dns) or None."""
    global _eth
    gc.collect()
    net_cfg = config_store.get_section("network")

    if config.ETH_TYPE == "lan8720":
        return _init_eth_lan8720(net_cfg)
    elif config.ETH_TYPE == "w5500":
        return _init_eth_w5500(net_cfg)
    return None

def _init_eth_lan8720(net_cfg):
    global _eth
    use_dhcp = net_cfg.get("dhcp", True)
    for ec in config.ETH_CONFIGS:
        try:
            label = ec.get("label", "default")
            print("ETH try:", label)
            _eth = network.LAN(
                mdc=machine.Pin(ec["mdc"]),
                mdio=machine.Pin(ec["mdio"]),
                phy_addr=ec.get("phy_addr", 0),
                ref_clk=machine.Pin(ec["ref_clk"]),
                ref_clk_mode=machine.Pin.OUT,
                phy_type=network.PHY_LAN8720,
            )
            _eth.active(True)
            if not use_dhcp:
                # Static IP: apply immediately, no DHCP wait
                static_ip = net_cfg.get("ip", config.DEFAULT_IP)
                static_sub = net_cfg.get("subnet", config.DEFAULT_SUBNET)
                static_gw = net_cfg.get("gateway", config.DEFAULT_GW)
                static_dns = net_cfg.get("dns", config.DEFAULT_DNS)
                _eth.ifconfig((static_ip, static_sub, static_gw, static_dns))
                print("ETH static:", static_ip)
                # Brief wait for link
                for _ in range(20):
                    info = _eth.ifconfig()
                    if info[0] != "0.0.0.0":
                        print("ETH OK (static):", info)
                        return info
                    time.sleep_ms(200)
                print("ETH static: link not up after 4s, config applied anyway")
                return (static_ip, static_sub, static_gw, static_dns)
            else:
                # DHCP: wait for IP assignment
                for _ in range(50):
                    info = _eth.ifconfig()
                    if info[0] != "0.0.0.0":
                        print("ETH OK (DHCP):", info)
                        return info
                    time.sleep_ms(200)
                print("ETH pending: no DHCP IP after 10s")
                return None
        except Exception as e:
            print("ETH err ({}): {}".format(label, e))
    return None

def _init_eth_w5500(net_cfg):
    global _eth
    use_dhcp = net_cfg.get("dhcp", True)
    try:
        from machine import SPI, Pin
        spi = SPI(config.ETH_SPI_ID, baudrate=10_000_000,
                  mosi=Pin(config.ETH_MOSI), miso=Pin(config.ETH_MISO), sck=Pin(config.ETH_SCK))
        _eth = network.WIZNET5K(spi, Pin(config.ETH_CS))
        _eth.active(True)
        if not use_dhcp:
            static_ip = net_cfg.get("ip", config.DEFAULT_IP)
            static_sub = net_cfg.get("subnet", config.DEFAULT_SUBNET)
            static_gw = net_cfg.get("gateway", config.DEFAULT_GW)
            static_dns = net_cfg.get("dns", config.DEFAULT_DNS)
            _eth.ifconfig((static_ip, static_sub, static_gw, static_dns))
            print("ETH static (W5500):", static_ip)
            for _ in range(20):
                info = _eth.ifconfig()
                if info[0] != "0.0.0.0":
                    print("ETH OK (static):", info)
                    return info
                time.sleep_ms(200)
            return (static_ip, static_sub, static_gw, static_dns)
        else:
            for _ in range(50):
                info = _eth.ifconfig()
                if info[0] != "0.0.0.0":
                    print("ETH OK (DHCP):", info)
                    return info
                time.sleep_ms(200)
            print("ETH pending: no DHCP IP after 10s")
            return None
    except Exception as e:
        print("ETH err:", e)
        return None

# ── WiFi Access Point ─────────────────────────────────────

def init_ap():
    """Initialize WiFi AP with captive portal support. Returns True on success."""
    global _ap
    gc.collect()
    ap_cfg = config_store.get_section("ap")

    if not ap_cfg.get("enabled", True):
        print("AP disabled by config")
        return False

    ssid = ap_cfg.get("ssid", "")
    if not ssid:
        ssid = "{}-{}".format(config.AP_PREFIX, _mac6())
    password = ap_cfg.get("password", config.AP_PASS)
    ap_ip = ap_cfg.get("ip", config.AP_IP)

    try:
        _ap = network.WLAN(network.AP_IF)

        # Try multiple config approaches for compatibility
        configured = False

        # Approach 1: essid + password + authmode (standard)
        try:
            _ap.config(essid=ssid, password=password, authmode=network.AUTH_WPA_WPA2_PSK)
            configured = True
            print("AP config: essid+password+authmode OK")
        except Exception as e:
            print("AP config approach 1 err:", e)

        # Approach 2: essid + key + security (some WROOM builds)
        if not configured:
            try:
                _ap.config(essid=ssid, key=password, security=network.AUTH_WPA2_PSK)
                configured = True
                print("AP config: essid+key+security OK")
            except Exception as e:
                print("AP config approach 2 err:", e)

        # Approach 3: set individually
        if not configured:
            try:
                _ap.config(essid=ssid)
                time.sleep_ms(100)
                _ap.config(authmode=network.AUTH_WPA2_PSK)
                time.sleep_ms(100)
                _ap.config(password=password)
                configured = True
                print("AP config: individual OK")
            except Exception as e:
                print("AP config approach 3 err:", e)

        if not configured:
            print("AP WARNING: could not configure, trying open network")
            try:
                _ap.config(essid=ssid, authmode=0)  # Open
            except:
                pass

        # Set max clients
        try:
            _ap.config(max_clients=4)
        except Exception:
            pass

        # Deactivate and reactivate to apply all settings cleanly
        _ap.active(False)
        time.sleep_ms(500)
        _ap.active(True)
        time.sleep_ms(500)

        # Set AP IP — gateway and DNS point to ourselves for captive portal
        _ap.ifconfig((ap_ip, "255.255.255.0", ap_ip, ap_ip))
        time.sleep_ms(200)

        # Verify config was applied
        try:
            actual_ssid = _ap.config("essid")
            actual_auth = _ap.config("authmode")
            print("AP verify: SSID='{}' authmode={}".format(actual_ssid, actual_auth))
            if actual_ssid != ssid:
                print("AP WARNING: SSID mismatch! expected='{}' got='{}'".format(ssid, actual_ssid))
        except Exception as e:
            print("AP verify err:", e)

        # Wait for AP to be active
        for i in range(30):
            if _ap.active():
                info = _ap.ifconfig()
                print("AP OK: SSID={} pass={}*** IP={} ifconfig={}".format(ssid, password[:3], ap_ip, info))
                return True
            time.sleep_ms(100)

        print("AP timeout - not active after 3s")
        return False
    except Exception as e:
        print("AP init err:", e)
        return False

def init_sta(ssid, password):
    """Connect to WiFi as station (fallback if ETH fails)."""
    global _sta
    gc.collect()
    try:
        _sta = network.WLAN(network.STA_IF)
        _sta.active(True)
        _sta.connect(ssid, password)
        for _ in range(100):
            if _sta.isconnected():
                info = _sta.ifconfig()
                print("STA OK:", info)
                return info
            time.sleep_ms(200)
        print("STA timeout")
        return None
    except Exception as e:
        print("STA err:", e)
        return None

# ── Status queries ────────────────────────────────────────

def eth_ip():
    if _eth:
        try:
            info = _eth.ifconfig()
            if info[0] != "0.0.0.0":
                return info[0]
        except:
            pass
    return None

def eth_info():
    if _eth:
        try:
            return _eth.ifconfig()
        except:
            pass
    return None

def eth_mac():
    if _eth:
        try:
            m = _eth.config("mac")
            return ":".join("%02X" % b for b in m)
        except:
            pass
    return ""

def ap_active():
    return _ap is not None and _ap.active()

def ap_ip():
    if _ap and _ap.active():
        try:
            return _ap.ifconfig()[0]
        except:
            pass
    return None

def ap_clients():
    """Return number of connected AP clients (if supported)."""
    if _ap and _ap.active():
        try:
            return len(_ap.status("stations"))
        except:
            pass
    return -1

def sta_ip():
    if _sta and _sta.isconnected():
        try:
            return _sta.ifconfig()[0]
        except:
            pass
    return None

def is_connected():
    """True if any network interface has an IP."""
    return eth_ip() is not None or sta_ip() is not None

# ── Ethernet link monitor ─────────────────────────────────

def check_eth_link():
    """Check Ethernet link and attempt reconnect if down.
    Returns True if link is up with valid IP."""
    global _eth, _eth_reinit_fails
    if _eth is None:
        return False
    try:
        info = _eth.ifconfig()
        if info[0] != "0.0.0.0":
            _eth_reinit_fails = 0
            return True
    except:
        pass

    # Give up after too many failures — avoids blocking WiFi AP every 30s
    if _eth_reinit_fails >= _ETH_REINIT_MAX:
        return False

    # Link is down — try to reinitialize (short wait to not block WiFi)
    print("ETH link lost, reinitializing... (attempt {}/{})".format(
        _eth_reinit_fails + 1, _ETH_REINIT_MAX))
    try:
        # No llamar active(False) — en hardware sin cable causa errores lwIP MAC filter
        # que corrompen el stack de red y generan EIO en los sockets WiFi
        _eth.active(True)
        net_cfg = config_store.get_section("network")
        if not net_cfg.get("dhcp", True):
            _eth.ifconfig((
                net_cfg.get("ip", config.DEFAULT_IP),
                net_cfg.get("subnet", config.DEFAULT_SUBNET),
                net_cfg.get("gateway", config.DEFAULT_GW),
                net_cfg.get("dns", config.DEFAULT_DNS),
            ))
        for _ in range(5):
            info = _eth.ifconfig()
            if info[0] != "0.0.0.0":
                print("ETH recovered:", info)
                _eth_reinit_fails = 0
                return True
            time.sleep_ms(200)
        print("ETH reinit: no IP after 1s")
        _eth_reinit_fails += 1
        return False
    except Exception as e:
        print("ETH reinit err:", e)
        _eth_reinit_fails += 1
        return False
