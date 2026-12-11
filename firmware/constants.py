# Wokwi virtual Wi-Fi AP
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASSWORD = ""

# Business MQTT topic templates
TOPIC_TELEMETRY_TPL = "cabinet/{}/telemetry"
TOPIC_CMD_TPL = "cabinet/{}/cmd"

# Hardware pin mapping: (slot_no, adc_pin, servo_pin)
SLOT_PINS = (
    (1, 34, 13),
    (2, 35, 12),
    (3, 32, 14),
)

# Sensor calibration & loop timing
ADC_MAX = 4095.0
MAX_GRAMS = 1000.0
TELEMETRY_INTERVAL_MS = 2000
CHANGE_THRESHOLD_RAW = 40
UNIX_EPOCH_OFFSET = 946684800
