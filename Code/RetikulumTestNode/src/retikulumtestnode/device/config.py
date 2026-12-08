# --- Node & App Einstellungen ---
from __future__ import annotations
NODE_NAME = 'BalloonNode1'
APP_NAME = 'ReticulumBridge'
STORAGE_DIR = '/rns'
RNS_CONFIG_PATH = '/rns_config.json'
TELEMETRY_INTERVAL_SEC = 5.0
ANNOUNCE_INTERVAL_SEC = 20.0

# --- WLAN Einstellungen (2.4 GHz!) ---
WIFI_SSID = 'PW5B'
WIFI_PASS = '51823423816189225268'
WIFI_POWER_SAVE = 'auto'  # Deaktiviert automatisch Power-Save, wenn UDPInterface aktiv ist
WIFI_TX_POWER = 13        # Sendeleistung in dBm (None = Firmware-Standard 20 dBm)
