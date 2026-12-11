# 三格压力传感智能柜：端到端开发计划与学习里程碑

> 日期：2026-12-11  
> 关联架构文档：[smart-cabinet-iot-plan.md](./smart-cabinet-iot-plan.md)  
> 适用目标：由 Agent 端到端自动完成编码、测试与部署；**仅在真正有助于理解「IoT 硬件/协议」与「Serverless 事件驱动架构」的关键认知边界停下**，不在你已熟练掌握的常规全栈开发环节做无效切分。

---

## 1. 里程碑裁剪与设计原则

结合你已熟练掌握 **Vue 3 + FastAPI + PostgreSQL + LangChain / Pydantic AI** 的背景，原方案中的 4 个实施阶段若机械拆成 4 次停顿，反而会割裂体感。因此按**「完成功能是否比半成品更利于理解」**重新裁剪：

### 1.1 明确合并（不单独停顿）的节点

1. ❌ **不在「写完 FastAPI 后端、未写 Vue 前端」时停下**
   * **原因**：FastAPI + PG + Vue 均在你的舒适区内；没有前端面板只看 `curl` JSON 极其抽象。把 Vue 3 可视化柜格面板一并交付，你才能一边直观拨动传感器/点开关门，一边观察底层链路。
2. ❌ **不在「仅本地跑通后端、未上阿里云 FC」时停下**
   * **原因**：EMQX Cloud Serverless 位于公网（杭州），其 Webhook **无法回调本机 `127.0.0.1`**。停在纯本地阶段会导致上行链路（传感器变化 → 自动入库 → 网页刷新）断裂，只能靠假请求模拟。直接部署上阿里云 FC 3.0 打通真实公网闭环后再停下，对着完整运转的系统复盘 Serverless 机制，理解效果最好。

### 1.2 最终确定的里程碑全景

整个 V1 项目收敛为 **2 个核心停顿里程碑（M1、M2）**，外加 **1 个二期 AIoT 进阶里程碑（M3）**：

```mermaid
flowchart LR
    M1["里程碑 M1\n端侧硬件仿真 + 裸 MQTT 闭环\n(Wokwi ESP32 ↔ EMQX)"]
    STOP1(["🛑 停顿学习 #1\n吃透 GPIO/ADC/PWM、\n嵌入式主循环与裸 MQTT"])
    M2["里程碑 M2\nServerless 上云 + 全栈可视化闭环\n(PG + FastAPI + 阿里云 FC + Webhook + Vue 3)"]
    STOP2(["🛑 停顿学习 #2\n吃透 Serverless 推拉解耦、\nFC 3.0 冷启动与 NullPool 连接管理"])
    M3["里程碑 M3 (二期进阶)\nAIoT 智能物联接入\n(FastMCP + Pydantic AI / LangChain)"]

    M1 --> STOP1 --> M2 --> STOP2 -.->|"V1 吃透后开启"| M3
```

---

## 2. 里程碑 M1：端侧硬件仿真与裸 MQTT 通信闭环

> **核心定位**：剥离一切 Web、HTTP 与数据库代码，纯粹聚焦你最陌生的**硬件电路引脚、MicroPython 嵌入式运行模型与裸 MQTT 协议交互**。

### 2.1 Agent 端到端交付清单

1. **电路仿真定义 (`firmware/diagram.json` & `firmware/wokwi.toml`)**
   * 配置 `board-esp32-devkit-c-v4` 主控板。
   * 接入 3 个滑动电位器 (`wokwi-slide-potentiometer`) 至 **ADC1** 引脚 `GPIO 34 / 35 / 32`（避开开启 Wi-Fi 后失效的 ADC2），连接 `3V3` 与 `GND`。
   * 接入 3 个舵机 (`wokwi-servo`) 至 PWM 引脚 `GPIO 13 / 12 / 14`，连接 `5V` 与 `GND`。
2. **配置校验与业务常量分离 (`firmware/tools/config.py` & `firmware/src/constants.py`)**
   * `firmware/tools/config.py` 使用标准库严格加载根目录 `.env`（无默认值，缺项即报错），由 `tools/build_flash.py` 在打包期序列化为芯片闪存内的 `/device_config.json`；业务 Topic 模板与 GPIO 引脚等静态常量独立存放于 `firmware/src/constants.py`（`pydantic-settings` 留待 M2 服务端 `backend/` 中作为真正的运行时配置使用）。
3. **MicroPython 固件实现 (`firmware/main.py`)**
   * 连接虚拟 Wi-Fi `Wokwi-GUEST`。
   * 初始化 3 路 `ADC`（12-bit `0~4095`，`ATTN_11DB` 全量程映射为 `0~1000g` 压力值）与 3 路 `50Hz PWM` 舵机控制（`0°` 关锁 / `90°` 开锁）。
   * 基于 `umqtt.simple` 建立 `8883` 端口 TLS 连接（携带 SNI `server_hostname` 接入 EMQX Cloud Serverless 杭州节点），业务 Topic 固定为代码常量 `cabinet/{device_id}/telemetry` 与 `cabinet/{device_id}/cmd`。
   * 实现单线程非阻塞主循环：高频调用 `client.check_msg()` 响应下行开关锁指令（动作后立即触发一次 `telemetry` 回传），每 `2s` 定时上报一次全量 3 格状态。注释保持极简英文。
4. **Agent 自动化联调自测**
   * 通过 `wokwi-cli` / Wokwi MCP 启动 ESP32 仿真。
   * 调用 EMQX API / EMQX MCP 验证：`cabinet-01` 在线、成功收到上行 `telemetry` 报文、通过 `/api/v5/publish` 下发 `open/close` 指令后设备立即执行并回传 `is_open: true/false`。

### 2.2 验收标准（DoD）

* [x] Wokwi 仿真无报错启动，串口输出 Wi-Fi 连接成功与 EMQX TLS 握手成功日志。
* [x] EMQX 在线客户端列表可见 `cabinet-01` (`connected`)。
* [x] 向 `cabinet/cabinet-01/cmd` 发送开门指令，1 秒内收到 `cabinet/cabinet-01/telemetry` 状态变更为开启的回传 JSON。

### 2.3 🛑 停顿学习重点与动手实验

* **重点阅读与理解**：
  1. `firmware/diagram.json`：物理元器件三根线（电源 `VCC`、地线 `GND`、信号线 `SIG`）是如何接到 ESP32 对应 GPIO 的。
  2. `firmware/main.py` 中的 `ADC` 与 `PWM`：为什么模拟传感器读出来是 `0~4095` 的整数？为什么舵机角度不是传度数，而是改变 `50Hz` 方波的脉冲占空比（Duty Cycle）？
  3. 嵌入式主循环 vs Web 后端：没有操作系统多进程和 FastAPI 事件循环时，`while True` 里为什么不能直接 `time.sleep(2)`（会导致整整 2 秒收不到开门指令），而要用 `ticks_ms()` 差值轮询配合 `check_msg()`？
* **3 分钟动手微实验**：
  * 打开 Wokwi 仿真界面配合 EMQX 控制台自带的 **WebSocket 客户端工具**，不借助任何后端代码，亲手订阅 `cabinet/cabinet-01/telemetry`，拖动滑动电位器看原始数值跳变；再手发一条 `{"cmd_id":"test-1","slot_no":2,"action":"open"}` 到 `cabinet/cabinet-01/cmd`，观察 2 号舵机摆臂旋转 90°。

---

## 3. 里程碑 M2：Serverless 事件驱动架构与全栈可视化闭环

> **核心定位**：Agent 一鼓作气完成「PostgreSQL 建表 + FastAPI 后端 + 阿里云 FC 3.0 部署 + Vue 3 前端面板」并打通 EMQX 数据集成，停下时你将拥有一套**完整可交互的云端可视化系统**，对照活系统深入理解 **Serverless × IoT 的推拉解耦架构**。

### 3.1 Agent 端到端交付清单

1. **数据库初始化与 FastAPI 后端 (`backend/`)**
   * 在 PostgreSQL 17.12 (`iot_cabinet`) 初始化 `cabinet_slots`（预置 1/2/3 号格初始记录）、`telemetry_logs`、`command_logs` 三张表及索引。
   * 针对 Serverless 运行特征配置 SQLAlchemy 异步引擎：采用 **`NullPool`**（每次请求按需用完即放，避免 FC 实例并发扩缩容耗尽 PG 连接数或跨事件循环报错）。
   * 实现完整 API：
     * `GET /api/health`：健康检查与数据库连通性探测
     * `GET /api/slots`：返回 3 个柜格最新门锁状态与压力值
     * `GET /api/slots/{slot_no}/history?limit=50`：返回指定柜格历史压力时序数据
     * `GET /api/commands?limit=20`：返回最近开关门操作审计记录
     * `POST /api/slots/{slot_no}/command`：写入 `command_logs` 并调用 EMQX REST API `POST /api/v5/publish` 下发指令
     * `POST /api/iot/webhook`：校验请求头 `X-Webhook-Secret == IOT_WEBHOOK_SECRET`，幂等更新 `cabinet_slots` 并追加 `telemetry_logs`
   * 配置 CORS 中间件，编写自动化接口测试验证全部端点。
2. **阿里云 FC 3.0 上云部署 (`cn-beijing`, 账号 `1773496458933586`)**
   * `backend/` 使用独立 `pyproject.toml` + `uv`（Python 3.12）管理虚拟环境，通过自定义部署脚本 `backend/tools/deploy_fc.py` 执行 `uv export --no-dev` + `uv pip install --python-platform x86_64-manylinux_2_28 --python-version 3.12` 交叉打包 Debian 12 Linux 二进制依赖（规避 macOS 本地编译扩展在云端报错）。
   * 部署 FastAPI 至北京区阿里云 FC 3.0（`iot-cabinet-api`，使用 `custom.debian12` + 官方公共层 `Python312`），公网 HTTPS 触发器地址：`https://iot-cabinet-api-wigudfyygi.cn-beijing.fcapp.run`（网关放行 CORS `OPTIONS` 预检，敏感 Webhook 接口由应用层 `X-Webhook-Secret` 鉴权）。
   * 公网实测 FC HTTPS URL 的 `/api/health`、EMQX 信封格式签名 `/api/iot/webhook` 入库、以及 `/command` 真实下发到 EMQX 并驱动 Wokwi 仿真回传均全部通过。
3. **Vue 3 + TypeScript + Vite 可视化监控与控制面板 (`frontend/`)**
   * 单职责模块组织（`api/cabinetApi.ts`、`composables/useCabinetDashboard.ts`、`utils/formatters.ts` 与独立展示组件），搭配 9 项 Vitest 单元/组件测试。
   * 三格智能柜横向卡片：门锁状态徽章、一键开关门按钮（防抖并在等待设备回传期间锁定状态）、实时压力克数 `g` + 原始 ADC 值 + 空置/有物指示、SVG 迷你历史压力趋势图。
   * 顶部实时 Serverless RTT 延迟显示与自动同步开/关控制（便于直观察看 FC 冷启动与缩容归零现象），底部展示最近开关门指令审计日志列表。
4. **EMQX Cloud Webhook 衔接（上线后 1 分钟填入控制台）**
   * *注（已实测确认）*：EMQX Cloud Serverless 多租户版的 REST API 禁用了 `/rules` 与 `/connectors` 接口（返回 `403`），数据集成规则需在 EMQX Cloud 网页控制台创建。
   * 请在 EMQX Cloud 控制台「数据集成 → Webhook」填入以下 3 项即可实现全自动上行推送：
     * **请求 URL**：`POST https://iot-cabinet-api-wigudfyygi.cn-beijing.fcapp.run/api/iot/webhook`
     * **自定义请求头**：`X-Webhook-Secret` = 根目录 `.env` 中的 `IOT_WEBHOOK_SECRET` 值
     * **规则 SQL / 监听 Topic**：`SELECT * FROM "cabinet/+/telemetry"`

### 3.2 验收标准（DoD）

* [x] 阿里云 FC 3.0 函数在 `cn-beijing` 在线，公网 `GET /api/health` 返回 `200 OK` 且数据库状态正常。
* [x] 通过自动化闭环实测与浏览器实测：`POST /api/slots/{slot_no}/command` → EMQX → Wokwi ESP32 舵机动作与压力采样回传 → `/api/iot/webhook` 入库 PostgreSQL → Vue 3 网页状态与审计日志实时更新（零 CORS 错误）。
* [ ] *人工收尾 1 分钟配置*：在 EMQX Cloud 控制台创建 Webhook 规则指向 `https://iot-cabinet-api-wigudfyygi.cn-beijing.fcapp.run/api/iot/webhook`，即可在不借助任何代理脚本的情况下随时拖动 Wokwi 电位器在前端实时查看变化。

### 3.3 🛑 停顿学习重点与动手实验

* **重点阅读与理解（跳过熟悉的 Vue/CRUD，直击 Serverless + IoT 核心）**：
  1. **有状态物联 vs 无状态计算的桥接模式**：对照 EMQX Webhook 配置与 `backend/` 中的 `/api/iot/webhook` + `/command`，彻底吃透为什么 Serverless 不能写 `mqtt.subscribe()` 常驻协程，以及「上行靠 Broker Webhook Push、下行靠 Broker REST Publish」的标准云原生 IoT 范式。
  2. **阿里云 FC 3.0 运行机制**：查看部署配置与阿里云 FC 控制台监控，理解 HTTP 请求如何唤醒函数实例、空闲后如何缩容归零（Scale-to-Zero），以及 macOS 开发机向 Linux `x86_64` Serverless 交付二进制依赖（如 `asyncpg`）的打包要点。
  3. **Serverless 数据库连接管理**：查看数据库引擎初始化代码，理解为什么传统常驻服务的连接池（`QueuePool`）在函数瞬间扩容或实例冻结复用时会引发连接泄漏/断连，以及 `NullPool`（以及未来高并发下结合 PgBouncer / RDS Proxy）的取舍。
* **3 分钟动手微实验**：
  * **观察 Scale-to-Zero 与冷启动**：停止网页轮询并关闭 Wokwi 仿真静置几分钟，待阿里云 FC 实例缩容为 `0` 后，重新发起一次请求，对比首包冷启动耗时与后续热实例（毫秒级）响应耗时。
  * **观察 Webhook 鉴权与容错**：在 EMQX 数据集成监控面板查看规则命中次数与 Webhook 200 成功计数。

---

## 4. 里程碑 M3（二期进阶 / V1 吃透后按需启动）：AIoT 智能物联 — MCP + Agent 接入

> **核心定位**：当你完成 M1 与 M2 的学习后，用来验证这套架构**软硬解耦**的最大红利——**ESP32 固件一行不改**，直接把物理世界接入你熟悉的 Agent 生态。

### 4.1 规划内容概览

1. **MCP Server 封装 (`mcp_server/` 或集成于后端)**：
   * 基于 `FastMCP` 暴露语义化工具：`list_cabinet_slots()`（查询各格门锁与压力是否有物）、`operate_cabinet_slot(slot_no, action)`（执行开关门，并在 `command_logs.source` 标记为 `mcp_agent`）。
2. **Agent 智控验证（Pydantic AI / LangChain）**：
   * 实现自然语言业务编排，例如：*「帮我找一个目前空着（没有重物压力）的柜子并打开门」* → Agent 自动读取 3 格传感器压力值 → 判定空置格号 → 下发开门指令 → 在 Wokwi 与 Vue 面板同步看到柜门开启，且审计日志清晰区分 `web` 与 `mcp_agent` 操作来源。

---

## 5. 后续向 Agent 下达执行的指令方式

计划确认后，你每次只需发一句话即可让 Agent 端到端推进并在对应节点自动停下等你学习：

1. 启动第一阶段：**「按 `development-milestones.md` 执行里程碑 M1，完成后停下给我讲解学习要点」**
2. 学完 M1 后启动第二阶段：**「继续执行里程碑 M2，端到端部署跑通后停下」**
