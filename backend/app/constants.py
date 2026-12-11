# MQTT 下行指令与上行遥测主题模板（业务语义保留在代码常量中，不放入环境变量）
TOPIC_CMD_TPL = "cabinet/{device_id}/cmd"
TOPIC_TELEMETRY_FILTER = "cabinet/+/telemetry"

# 首次建表时预置的柜格编号
INITIAL_SLOT_NOS: tuple[int, ...] = (1, 2, 3)

# 判定柜格有物的压力阈值（克）
OCCUPIED_THRESHOLD_GRAMS = 20.0

# EMQX Webhook 请求头鉴权字段
WEBHOOK_SECRET_HEADER = "X-Webhook-Secret"
