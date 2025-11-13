import network
import time
import gc
from utils.logger_config import setup_logger
from utils.config_handler import ConfigHandler

HEADER_LINE = "=" * 50
SEPARATOR_LINE = "-" * 50

def format_security(auth_mode):
    return {
        0: "Open", 1: "WEP", 2: "WPA-PSK", 3: "WPA2-PSK",
        4: "WPA/WPA2-PSK", 5: "WPA3-PSK"
    }.get(auth_mode, f"Unknown ({auth_mode})")

def scan_networks(logger):
    logger.info("Starting WiFi network scan")
    wlan = network.WLAN(network.STA_IF)
    if not wlan.active():
        wlan.active(True)
        time.sleep(0.3)

    try:
        logger.info("Scanning for networks...")
        networks = wlan.scan()
        if not networks:
            logger.warning("No networks found")
            return

        networks.sort(key=lambda n: n[3], reverse=True)
        logger.info(f"Found {len(networks)} networks")
        print(f"\n{'SSID':32} | RSSI | Ch | Security")
        print(SEPARATOR_LINE)

        for net in networks:
            try:
                ssid = (net[0] or b"").decode("utf-8", "replace")
                print(f"{ssid[:32]:32} | {net[3]:5} | {net[2]:2} | {format_security(net[4])}")
            except Exception as e:
                logger.error(f"Error displaying network: {e}")
    except Exception as e:
        logger.error(f"Scan error: {e}")
    finally:
        wlan.active(False)

def connect_wifi(logger, ssid, password='', timeout=8):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.disconnect()
    time.sleep(0.2)

    logger.info(f"Connecting to {ssid}")
    wlan.connect(ssid, password)

    start = time.time()
    while time.time() - start < timeout:
        status = wlan.status()
        if status == 5:
            ip = wlan.ifconfig()[0]
            logger.info(f"Connected to {ssid}, IP {ip}")
            return True, wlan
        elif status in (2, 3, 4):
            logger.error(f"Failed (status {status})")
            break
        time.sleep(0.4)

    logger.warning(f"Timeout connecting to {ssid}")
    return False, wlan

def print_connection_info(wlan, logger, ssid=None):
    if not wlan.isconnected():
        logger.warning("Not connected")
        return
    ip, subnet, gateway, dns = wlan.ifconfig()
    logger.info(f"Connected to {ssid or 'unknown'}")
    logger.info(f"IP {ip}  Subnet {subnet}  Gateway {gateway}  DNS {dns}")

def test_wifi():
    logger = setup_logger("wifi_test")
    config = ConfigHandler()
    logger.info("Starting WiFi Test Suite")
    print(HEADER_LINE)

    gc.collect()
    print(HEADER_LINE)
    print("Scanning WiFi Networks")
    print(HEADER_LINE)
    scan_networks(logger)

    nets = config.get("wifi_networks", [])
    if not nets:
        logger.error("No networks configured")
        return False

    print(HEADER_LINE)
    print("Testing WiFi Connection")
    print(HEADER_LINE)

    for net in nets:
        ok, wlan = connect_wifi(logger, net["ssid"], net.get("password", ""))
        if ok:
            print_connection_info(wlan, logger, net["ssid"])
            return True

    logger.error("Failed to connect to any networks")
    return False

if __name__ == "__main__":
    test_wifi()

