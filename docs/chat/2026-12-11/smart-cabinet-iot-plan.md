# 三格压力传感智能柜 IoT + Serverless 架构与实施方案

> 日期：2026-12-11  
> 目标：面向全栈工程师的 IoT + Serverless 实战项目，先跑通「Wokwi ESP32 仿真 → EMQX Cloud Serverless (MQTT) → 阿里云 FC (FastAPI) → PostgreSQL 17.12 → Vue 3 前端」纯 IoT 闭环，零厂商绑定，后续平滑接入 MCP + Agent（LangChain / Pydantic AI）以及真实硬件。

---

## 1. 总体系统架构

在 Serverless（阿里云 FC 函数计算）环境下，后端实例会按请求自动扩缩容并缩容至 0，因此**不能**在 FastAPI 中维护常驻的 MQTT `subscribe` 客户端连接，而是采用标准的 **事件驱动（Push / OpenAPI）架构**：

```mermaid
flowchart LR
    subgraph Hardware["硬件层 (Wokwi ESP32 + MicroPython)"]
        ESP32["ESP32 主控\nWokwi-GUEST Wi-Fi"]
        POT["3x 滑动电位器\n模拟压力传感器 (ADC)"]
        SERVO["3x 舵机 Servo\n模拟柜门电磁锁 (PWM)"]
        POT --> ESP32
        ESP32 --> SERVO
    end

    subgraph EMQX["物联网接入层 (EMQX Cloud Serverless · 杭州)"]
        MQTT["MQTT Broker (TLS 8883)\nb1650b06.ala.cn-hangzhou.emqxsl.cn"]
        RULE["数据集成 / Webhook\n监听 cabinet/+/telemetry"]
        REST["EMQX REST API v5\nPOST /api/v5/publish"]
        MQTT --> RULE
        REST --> MQTT
    end

    subgraph AliyunBJ["计算与存储层"]
        FC["阿里云 FC 3.0 函数计算 (cn-beijing)\nFastAPI 后端"]
        RDS[("PostgreSQL 17.12\n独立库 iot_cabinet / 隔离账号")]
        FC <-->|"asyncpg 直连"| RDS
    end

    subgraph Frontend["前端层"]
        VUE["Vue 3 监控与控制面板\n3 格状态 / 压力实时数值 / 开关门"]
    end

    ESP32 -->|"MQTT PUB (TLS)\ncabinet/cabinet-01/telemetry"| MQTT
    MQTT -->|"MQTT SUB (TLS)\ncabinet/cabinet-01/cmd"| ESP32
    RULE -->|"HTTPS Webhook POST\n/api/iot/webhook"| FC
    FC -->|"HTTPS POST /publish\n(Basic Auth API Key)"| REST
    VUE <-->|"HTTPS REST API"| FC
```

### 1.1 关键设计说明

1. **零厂商绑定 & 地域说明**：
   * **MQTT 接入层**：采用 **EMQX Cloud Serverless（中国站 · 杭州）**，标准 MQTT + 普通账号密码 + 标准 REST API / Webhook，永久免费额度（每月 100 万连接分钟 + 1GB 流量 + 100 万次规则动作），未来如需迁移至自有服务器 Docker EMQX，仅需修改 `.env` 中的 Host 即可无缝切换。
   * **计算与存储**：后端计算（阿里云 FC 3.0）部署在 **北京 (`cn-beijing`)**；数据库复用现有 **PostgreSQL 17.12** 实例（`43.140.218.98:18086`），已新建独立库 `iot_cabinet` 与独立隔离账号 `iot_cabinet_app`（零新增费用，同样可随时改 `DATABASE_URL` 无缝切换）。
2. **软硬解耦设计（为后续真实硬件与 MCP Agent 铺路）**：
   * 云端与设备之间仅通过标准 JSON 载荷 + 固定 Topic 通信。
   * 后期从 Wokwi 仿真（电位器 + 舵机）替换为真实硬件（ESP32 + HX711 称重压力传感器 + 12V 电磁锁/继电器）时，**云端 FastAPI、数据库、Vue 前端和未来的 MCP Agent 均无需修改代码**。

---

## 2. MQTT 通信协议设计

### 2.1 Topic 规划（标准 MQTT Topic）

| 方向 | Topic | 用途 |
| :--- | :--- | :--- |
| 设备上报（上行） | `cabinet/cabinet-01/telemetry` | 定时（如每 2 秒）或状态变更时上报 3 个格子的门锁状态与压力值 |
| 云端下发（下行） | `cabinet/cabinet-01/cmd` | 云端下发指定格子的开锁/关锁指令 |

### 2.2 消息载荷（JSON Schema）

**上行数据 (`telemetry`)**：
```json
{
  "device_id": "cabinet-01",
  "ts": 1765450000,
  "slots": [
    { "slot_no": 1, "is_open": false, "pressure_raw": 1240, "pressure_grams": 302.8 },
    { "slot_no": 2, "is_open": true,  "pressure_raw": 0,    "pressure_grams": 0.0   },
    { "slot_no": 3, "is_open": false, "pressure_raw": 3890, "pressure_grams": 950.0 }
  ]
}
```

**下行指令 (`cmd`)**：
```json
{
  "cmd_id": "uuid-v4",
  "slot_no": 1,
  "action": "open"
}
```
> `action` 取值：`"open"`（开门/舵机转至 90°）或 `"close"`（关门/舵机归位 0°）。设备执行动作后立即触发一次 `telemetry` 上报，形成状态闭环。

---

## 3. Wokwi 硬件仿真方案（ESP32 + MicroPython）

### 3.1 元器件与引脚分配

| 逻辑模块 | Wokwi 仿真元件 | ESP32 GPIO | 信号类型 | 后期真实硬件替代 |
| :--- | :--- | :--- | :--- | :--- |
| 主控板 | `board-esp32-devkit-c-v4` | — | Wi-Fi (`Wokwi-GUEST`) | 实体 ESP32-WROOM / ESP32-S3 |
| 1 号格压力传感器 | 滑动电位器 (`wokwi-slide-potentiometer`) | `GPIO 34` (ADC1_CH6) | 模拟输入 (0~4095) | FSR402 薄膜压力传感器 / HX711 |
| 2 号格压力传感器 | 滑动电位器 (`wokwi-slide-potentiometer`) | `GPIO 35` (ADC1_CH7) | 模拟输入 (0~4095) | FSR402 / HX711 |
| 3 号格压力传感器 | 滑动电位器 (`wokwi-slide-potentiometer`) | `GPIO 32` (ADC1_CH4) | 模拟输入 (0~4095) | FSR402 / HX711 |
| 1 号格门锁 | 舵机 (`wokwi-servo`) | `GPIO 13` | PWM (50Hz) | 继电器 + 12V 电磁锁 |
| 2 号格门锁 | 舵机 (`wokwi-servo`) | `GPIO 12` | PWM (50Hz) | 继电器 + 12V 电磁锁 |
| 3 号格门锁 | 舵机 (`wokwi-servo`) | `GPIO 14` | PWM (50Hz) | 继电器 + 12V 电磁锁 |

> 注：ESP32 的 ADC2 引脚在开启 Wi-Fi 后不可用，因此 3 路压力传感器全部选用 **ADC1** 引脚（GPIO 32 / 34 / 35）。

### 3.2 EMQX 标准 MQTT 连接鉴权（MicroPython）

ESP32 通过标准 `umqtt.simple` 直连 EMQX Cloud Serverless（TLS 端口 `8883`），无需任何厂商私有签名算法：
* `broker`: `b1650b06.ala.cn-hangzhou.emqxsl.cn`
* `port`: `8883` (`ssl=True`)
* `client_id`: `cabinet-01`
* `user` / `password`: 已通过 EMQX REST API 创建的内置认证账号 `cabinet-01`（密码见 `.env`）

---

## 4. 数据库设计（PostgreSQL 17.12）

数据库名：`iot_cabinet`

1. **`cabinet_slots`（3 个格子的当前最新状态表，读多写快）**
   * `slot_no` (`SMALLINT PRIMARY KEY`, 1/2/3)
   * `device_id` (`VARCHAR(64) NOT NULL`)
   * `is_open` (`BOOLEAN NOT NULL DEFAULT FALSE`)
   * `pressure_raw` (`INTEGER NOT NULL DEFAULT 0`)
   * `pressure_grams` (`DOUBLE PRECISION NOT NULL DEFAULT 0.0`)
   * `updated_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`)
2. **`telemetry_logs`（传感器时序历史表，用于折线图趋势展示）**
   * `id` (`BIGSERIAL PRIMARY KEY`)
   * `device_id` (`VARCHAR(64) NOT NULL`)
   * `slot_no` (`SMALLINT NOT NULL`)
   * `is_open` (`BOOLEAN NOT NULL`)
   * `pressure_raw` (`INTEGER NOT NULL`)
   * `pressure_grams` (`DOUBLE PRECISION NOT NULL`)
   * `recorded_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`)
   * 索引：`(slot_no, recorded_at DESC)`
3. **`command_logs`（开关门操作审计日志表）**
   * `cmd_id` (`UUID PRIMARY KEY`)
   * `device_id` (`VARCHAR(64) NOT NULL`)
   * `slot_no` (`SMALLINT NOT NULL`)
   * `action` (`VARCHAR(16) NOT NULL`) — `open` / `close`
   * `source` (`VARCHAR(32) NOT NULL DEFAULT 'web'`) — 后续可扩展 `mcp_agent`
   * `status` (`VARCHAR(16) NOT NULL DEFAULT 'sent'`)
   * `created_at` (`TIMESTAMPTZ NOT NULL DEFAULT NOW()`)

---

## 5. 后端 API 设计（FastAPI + 阿里云 FC 3.0）

| 方法 | 路径 | 说明 |
| :--- | :--- | :--- |
| `GET` | `/api/health` | 健康检查（含数据库连接状态） |
| `GET` | `/api/slots` | 获取 3 个格子的最新状态与压力数值 |
| `GET` | `/api/slots/{slot_no}/history?limit=50` | 获取指定格子的历史压力趋势数据 |
| `GET` | `/api/commands?limit=20` | 获取最近的开关门控制指令审计日志 |
| `POST` | `/api/slots/{slot_no}/command` | 下发开关门指令（Body: `{"action": "open" \| "close"}`），调用 EMQX REST API `/api/v5/publish` 并记录日志 |
| `POST` | `/api/iot/webhook` | 接收 EMQX 数据集成 Webhook 转发的设备上报数据（校验自定义 Header `X-Webhook-Secret`），更新 `cabinet_slots` 并写入 `telemetry_logs` |

---

## 6. 前端界面设计（Vue 3 + Vite）

* **三格智能柜可视化面板**：3 张卡片横向排列，直观呈现 1/2/3 号格：
  * 门锁状态徽章（开启 / 关闭）+ 一键「开门 / 关门」开关按钮
  * 实时压力读数（克数 `g` + 原始 ADC 值）与进度条/状态指示（空置 / 有物）
  * 压力变化迷你趋势图（基于 `/history` 接口）
* **数据刷新**：每 1.5~2 秒自动轮询 `/api/slots`（操作按钮后立即乐观刷新 + 二次同步）。
* **操作日志面板**：展示最近的开关门操作记录。

---

## 7. 规划的项目目录结构（下一步开发时创建）

```text
IoT学习/
├── .env                          # 阿里云资源、数据库、IoT 三元组、Wokwi Token（已加入 .gitignore）
├── .env.example                  # 环境变量模板（不含真实密钥）
├── .gitignore
├── opencode.json                 # OpenCode 项目级 MCP 配置（wokwi + emqx）
├── .vscode/extensions.json       # 推荐项目级 Wokwi 插件
├── .agents/
│   └── plugins/iot/              # Antigravity 项目级 MCP 插件（wokwi + emqx）
├── docs/
│   └── chat/2026-12-11/
│       ├── smart-cabinet-iot-plan.md
│       └── development-milestones.md
├── firmware/                     # Wokwi ESP32 MicroPython 仿真工程
│   ├── .python-version           # Python 3.14 (uv 独立虚拟环境)
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── wokwi.toml
│   ├── diagram.json
│   ├── src/                      # 芯片端 MicroPython 代码（自动打包进 vfs.bin）
│   │   ├── constants.py
│   │   ├── hardware.py
│   │   ├── network_wifi.py
│   │   ├── mqtt_client.py
│   │   └── main.py
│   └── tools/                    # 宿主机打包与配置校验（Mac Python 3.14）
│       └── build_flash.py
├── backend/                      # FastAPI + SQLAlchemy/asyncpg + Aliyun FC 部署
│   ├── .python-version           # Python 3.12（与阿里云 FC Python312 公共层版本一致）
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── app/
│   │   ├── constants.py
│   │   ├── config.py
│   │   ├── models.py
│   │   ├── database.py           # NullPool Serverless 异步引擎
│   │   ├── schemas.py
│   │   ├── emqx_client.py
│   │   ├── repository.py
│   │   ├── main.py
│   │   └── routers/
│   │       ├── health.py
│   │       ├── slots.py
│   │       ├── commands.py
│   │       └── webhook.py
│   ├── tools/
│   │   ├── init_db.py
│   │   └── deploy_fc.py          # x86_64 依赖打包 + OSS 临时中转 + FC 3.0 发布
│   └── tests/
└── frontend/                     # Vue 3 + Vite + TypeScript 前端控制台
    ├── package.json
    ├── pnpm-workspace.yaml
    ├── .env.development / .env.production
    ├── src/
    │   ├── types/cabinet.ts
    │   ├── utils/formatters.ts
    │   ├── api/cabinetApi.ts
    │   ├── composables/useCabinetDashboard.ts
    │   ├── styles/main.css
    │   ├── components/
    │   │   ├── CabinetHeader.vue
    │   │   ├── PressureSparkline.vue
    │   │   ├── SlotCard.vue
    │   │   └── CommandLogTable.vue
    │   ├── App.vue
    │   └── main.ts
    └── tests/
```

---

## 8. 前置资源与密钥准备清单

| 项目 | 状态 | 详情 |
| :--- | :--- | :--- |
| 阿里云账号 & CLI | ✅ 就绪 | Profile `1773496458933586`（主账号，已验证） |
| 北京 VPC & VSwitch | ✅ 已创建 | `vpc-2zeudj07e2ifleczifz9k` / `vsw-2ze1gpd8p185nm6i2h9ap` (`cn-beijing-i`) |
| PostgreSQL 17.12 数据库 | ✅ 已就绪 | 复用 `43.140.218.98:18086`，已建独立库 `iot_cabinet` + 独立普通账号 `iot_cabinet_app`（原 RDS 测试实例已释放，¥0 额外费用） |
| EMQX Cloud Serverless（杭州） | ✅ 已就绪 | `b1650b06.ala.cn-hangzhou.emqxsl.cn:8883`，API Key 已验证，已通过 API 创建设备账号 `cabinet-01`（原阿里云 IoT 与 RAM 子账号已清理） |
| 阿里云 FC 3.0 服务 (`cn-beijing`) | ✅ 已部署 | 函数 `iot-cabinet-api`（`custom.debian12` + `Python312` 公共层），公网地址：`https://iot-cabinet-api-wigudfyygi.cn-beijing.fcapp.run` |
| Wokwi & EMQX 项目级 MCP | ✅ 已就绪 | 已精简为 Antigravity（`.agents/plugins/iot/`）+ OpenCode（`opencode.json`），均自动读取 `.env` |

---

## 9. 实施进度与路线图

1. ✅ **阶段 1 — 硬件仿真跑通（M1）**：在 `firmware/` 完成电路定义与模块化 MicroPython 固件，验证 ESP32 TLS 直连 EMQX（杭州）并收发遥测/开关锁报文。
2. ✅ **阶段 2 — FastAPI 后端与数据库（M2）**：初始化 PostgreSQL 表结构，完成 REST API、EMQX 信封解包 Webhook 与 REST 下行控制逻辑（18 项单测通过）。
3. ✅ **阶段 3 — Vue 3 前端面板（M2）**：完成三格状态卡片、SVG 压力趋势图、RTT 延迟观测、自动同步开关与指令审计日志表（9 项单测与生产构建通过，浏览器端零 CORS 实测通过）。
4. ✅ **阶段 4 — 阿里云 FC 3.0 上云与链路验证（M2）**：通过 `backend/tools/deploy_fc.py` 部署 FastAPI 至北京区 FC（`https://iot-cabinet-api-wigudfyygi.cn-beijing.fcapp.run`）并完成端到端实测；**待操作**：在 EMQX Cloud 控制台「数据集成 → Webhook」配置规则，使设备上报自动实时推送至 FC。
5. ⏳ **阶段 5（二期规划）— AIoT 升级（M3）**：待吃透 M1/M2 后启动，基于 FastMCP 封装柜门控制与压力查询工具，接入 LangChain / Pydantic AI Agent；后续替换为真实 ESP32 + 电磁锁 + 压力传感器硬件。
