# OmniData v27-A2 v10.0 — Hardware config (KC868-A2 v2.5 / WROOM-32E)
VERSION = "v10.0 hotfix19"
BOARD = "v27-A2"
BOARD_LABEL = "KC868-A2 v2.5"

# --- Ethernet (LAN8720 RMII) ---
ETH_TYPE = "lan8720"
ETH_MDC = 23
ETH_MDIO = 18
ETH_PHY_ADDR = 0
ETH_REF_CLK = 17
ETH_CONFIGS = [
    {"mdc": ETH_MDC, "mdio": ETH_MDIO, "phy_addr": ETH_PHY_ADDR, "ref_clk": ETH_REF_CLK, "label": "rmii-refclk-pin-addr0"},
]

# --- RS485 (UART) ---
UART_ID = 2
UART_TX = 32
UART_RX = 35
UART_BAUD = 9600

# --- Digital I/O ---
DI_PINS = {"DI1": 36, "DI2": 39}
DO_PINS = {"Relay1": 15, "Relay2": 2}

# --- Analog ---
ADC_PINS = {}

# --- 1-Wire ---
ONEWIRE_PINS = {"DS1": 33, "DS2": 14}

# --- I2C ---
I2C_SDA = 4
I2C_SCL = 16

# --- Network defaults ---
DEFAULT_IP = "192.168.10.77"
DEFAULT_SUBNET = "255.255.255.0"
DEFAULT_GW = "192.168.10.1"
DEFAULT_DNS = "192.168.10.1"

# --- AP defaults ---
AP_PREFIX = "OmniData"
AP_PASS = "omni1234"
AP_IP = "192.168.4.20"

# --- Web ---
WEB_PORT = 80
AUTH_USER = "admin"
AUTH_PASS = "Omni2026"
AUTH_TOKEN_HOURS = 8

# --- Theme (Amber for A2) ---
THEME_PRIMARY = "#f59e0b"
THEME_BG = "#1a1a2e"
