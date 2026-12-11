# Wi-Fi 接入配置
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASSWORD = ""

# MQTT 业务 Topic 模板
TOPIC_TELEMETRY_TPL = "cabinet/{}/telemetry"  # 设备上行：上报各柜格状态与传感器读数
TOPIC_CMD_TPL = "cabinet/{}/cmd"  # 云端下行：接收指定柜格的控制指令

# 柜格硬件引脚映射：(格号, 压力传感器 ADC 引脚, 门锁舵机 PWM 引脚)
# ESP32 开启 Wi-Fi 后会占用 ADC2 控制器，模拟传感器必须使用 ADC1 引脚（GPIO 32~39）
SLOT_PINS = (
    (1, 34, 13),
    (2, 35, 12),
    (3, 32, 14),
)

# 传感器量程与上报节拍
ADC_MAX = 4095.0  # 12 位 ADC 最大采样值（2^12 - 1），对应 3.3V 满量程
MAX_GRAMS = 1000.0  # 满量程对应的标定最大称重（克）
TELEMETRY_INTERVAL_S = 2  # 定时遥测上报周期（秒）

# MicroPython 在 ESP32 上的时钟起点为 2000-01-01，比 Unix 纪元（1970-01-01）少 946684800 秒
UNIX_EPOCH_OFFSET = 946684800
