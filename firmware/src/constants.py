# Wokwi virtual Wi-Fi AP
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASSWORD = ""

# MQTT business topics
TOPIC_TELEMETRY_TPL = "cabinet/{}/telemetry"
TOPIC_CMD_TPL = "cabinet/{}/cmd"

# (slot_no, adc_gpio, servo_gpio)
SLOT_PINS = (
    (1, 34, 13),
    (2, 35, 12),
    (3, 32, 14),
)

ADC_MAX = 4095.0
MAX_GRAMS = 1000.0
TELEMETRY_INTERVAL_S = 2
UNIX_EPOCH_OFFSET = 946684800
