# main.py - OmniData v10.0 hotfix19b — Non-blocking MQTT + WDT feed fix
import gc, time
gc.collect()

VERSION = "v10.0-hotfix19"

def main():
    print("[MAIN] OmniData", VERSION)
    gc.collect()

    import config_store
    cfg = config_store.load()

    mqtt_cfg = cfg.get("mqtt", {})
    passive_ms = max(500, mqtt_cfg.get("passive_interval_ms", 2000))
    stress_ms = max(500, mqtt_cfg.get("stress_interval_ms", 500))
    print("[MAIN] Passive: {}ms, Stress: {}ms".format(passive_ms, stress_ms))

    # Network init
    import network_manager
    network_manager.init_ethernet()
    network_manager.init_ap()
    device_id = network_manager.get_device_id()
    print("[MAIN] Device:", device_id, "IP:", network_manager.eth_ip() or "pending")

    # Initialize WDT early — MUST feed every <120s
    _wdt = None
    try:
        from machine import WDT
        _wdt = WDT(timeout=120000)  # 120s hardware watchdog
        _wdt.feed()
        print("[MAIN] WDT initialized (120s)")
    except Exception as e:
        print("[MAIN] WDT init err:", e)

    try:
        import uasyncio as asyncio
    except ImportError:
        import asyncio

    import webserver
    import mem_monitor

    async def run():
        # Start web server FIRST
        await webserver.start_async(80)
        print("[MAIN] Web server started on :80")

        # Feed WDT during deferred init wait
        # Wait 20s for sensors but feed WDT every 5s
        for i in range(4):
            if _wdt:
                _wdt.feed()
            await asyncio.sleep(5)

        import modbus_master
        modbus_master.init()
        print("[MAIN] Modbus UART initialized")
        if _wdt:
            _wdt.feed()

        import modbus_reader
        import delta_publisher
        import mqtt_client
        import dns_server
        import dio

        dio.init()
        dns_server.start()

        if _wdt:
            _wdt.feed()

        # Initial MQTT connect (max 3s block)
        mqtt_ok = False
        if mqtt_cfg.get("enabled", False) and mqtt_cfg.get("broker", ""):
            mqtt_ok = mqtt_client.connect(cfg)
            if mqtt_ok:
                print("[MAIN] MQTT connected")
                try:
                    topic_prefix = "{}/{}/{}/{}".format(
                        mqtt_cfg.get("mqtt_cliente", "omnidata"),
                        mqtt_cfg.get("mqtt_centro", ""),
                        mqtt_cfg.get("mqtt_proveedor", ""),
                        mqtt_cfg.get("mqtt_sistema", "")
                    )
                    cmd_topic = "{}/{}/command".format(topic_prefix, device_id)
                    import mqtt_commands
                    mqtt_client.subscribe(cmd_topic, mqtt_commands.on_message)
                except Exception as e:
                    print("[MAIN] cmd subscribe err:", e)
            else:
                print("[MAIN] MQTT connect failed (will retry)")

        if _wdt:
            _wdt.feed()

        _last_read = time.ticks_ms()
        _read_interval = 2000
        _mqtt_reconnect_last = time.ticks_ms()
        _mqtt_reconnect_interval = 30000
        _status_pub_last = time.ticks_ms()
        _status_pub_interval = 60000
        _wdt_last = time.ticks_ms()
        _dns_last = time.ticks_ms()
        _eth_check_last = time.ticks_ms()
        _eth_check_interval = 30000

        topic_prefix = "{}/{}/{}/{}".format(
            mqtt_cfg.get("mqtt_cliente", "omnidata"),
            mqtt_cfg.get("mqtt_centro", ""),
            mqtt_cfg.get("mqtt_proveedor", ""),
            mqtt_cfg.get("mqtt_sistema", "")
        )

        while True:
            now = time.ticks_ms()

            # WDT feed every 10s — MUST happen regardless of other errors
            if time.ticks_diff(now, _wdt_last) >= 10000:
                _wdt_last = now
                if _wdt:
                    _wdt.feed()

            # Memory watchdog
            mem_monitor.check(now)

            # DNS captive portal poll
            if time.ticks_diff(now, _dns_last) >= 100:
                _dns_last = now
                dns_server.poll()

            # Modbus read cycle
            if time.ticks_diff(now, _last_read) >= _read_interval:
                _last_read = now
                try:
                    readings = await modbus_reader.read_all_async()
                except Exception as e:
                    readings = {}

                # MQTT publish
                if mqtt_client.is_connected():
                    mqtt_client.service(time.time())
                    delta_publisher.publish_readings(
                        readings, mqtt_client, device_id, topic_prefix
                    )

            # ETH link check (every 30s) — detect DHCP expiry and cable disconnects
            if time.ticks_diff(now, _eth_check_last) >= _eth_check_interval:
                _eth_check_last = now
                if _wdt:
                    _wdt.feed()
                eth_up = network_manager.check_eth_link()
                if not eth_up:
                    if mqtt_client.is_connected():
                        print("[MAIN] ETH down — dropping MQTT")
                        mqtt_client.disconnect()
                    # No forzar retry MQTT sin ETH — broker inalcanzable bloquearia 3s
                elif not mqtt_client.is_connected() and mqtt_cfg.get("enabled", False):
                    _mqtt_reconnect_last = now - _mqtt_reconnect_interval  # ETH volvió, forzar retry

            # MQTT reconnect — solo si ETH tiene IP (evita bloqueo 3s cuando broker es inalcanzable)
            if not mqtt_client.is_connected() and mqtt_cfg.get("enabled", False) and network_manager.eth_ip():
                if time.ticks_diff(now, _mqtt_reconnect_last) >= _mqtt_reconnect_interval:
                    _mqtt_reconnect_last = now
                    if _wdt:
                        _wdt.feed()  # Feed before potentially blocking 3s
                    print("[MAIN] MQTT reconnecting...")
                    ok = mqtt_client.connect(cfg)
                    if ok:
                        print("[MAIN] MQTT reconnected OK")
                        try:
                            cmd_topic = "{}/{}/command".format(topic_prefix, device_id)
                            import mqtt_commands
                            mqtt_client.subscribe(cmd_topic, mqtt_commands.on_message)
                        except Exception as e:
                            print("[MAIN] cmd resub err:", e)

            # Status publish every 60s
            if mqtt_client.is_connected() and time.ticks_diff(now, _status_pub_last) >= _status_pub_interval:
                _status_pub_last = now
                delta_publisher.publish_status(mqtt_client, device_id, topic_prefix)

            # Yield to asyncio — web server gets CPU
            await asyncio.sleep_ms(20)

    try:
        asyncio.run(run())
    except Exception as e:
        print("[MAIN] Fatal:", e)
        try:
            import crash_log
            crash_log.log_crash(str(e), time.time())
        except:
            pass
        time.sleep(5)
        import machine
        machine.reset()

main()
