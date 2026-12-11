# FastAPI + MCP + Serverless（阿里云 FC 3.0）架构选型与设计文档

> **文档说明**：本文档整理自面向 Agent 的 MCP 后端服务架构讨论，涵盖技术栈选型、Serverless 形态对比、定时任务与长耗时任务设计、消息队列取舍以及零云厂商绑定的落地工程模板。

---

## 1. 最终架构决策一览

| 架构层次 | 最终选定方案 | 核心理由 |
| :--- | :--- | :--- |
| **后端框架** | `FastAPI` (Python 3.12) | 异步高性能、镜像小、冷启动极快（0.5~2s）、内存起步低（256~512MB） |
| **MCP 开发包** | 官方 Python SDK `mcp`（内置 `FastMCP`） | 官方维护、依赖轻、原生支持 Streamable HTTP 与 `stateless_http=True` |
| **Serverless 平台** | 阿里云 **函数计算 FC 3.0** | 按毫秒计费、无流量 0 费用、同时支持 Web 容器与长耗时异步任务 |
| **交付形态** | **自定义容器（Docker 镜像）** | 标准容器、无代码包体积限制、零框架改造、随时可迁回 ECS / K8s |
| **部署拓扑** | **同一份 Docker 镜像，拆分 2 个 FC 函数** | 函数 A（Web 函数）跑 MCP/API；函数 B（事件/任务函数）跑定时与重任务，资源与故障完全隔离 |
| **定时与后台任务** | **纯 Python CLI + 20 行 FC 薄壳 + FC 异步任务** | 业务代码 100% 平台无关，本地/ECS/K8s 可直接跑 CLI，FC 上白嫖队列、重试与 24h 状态管控 |
| **消息队列（MQ）** | **初期不上 RabbitMQ**；按需演进 | 优先利用 FC 异步调用与最大实例数限流；真有高并发削峰再接 Serverless MNS / RocketMQ |

---

## 2. 整体架构总览

### 2.1 阿里云 FC 3.0 部署架构（目标态）

```mermaid
flowchart TB
    Agent["AI Agent / MCP Client"]
    Cron["FC 定时触发器 / 业务异步调用"]

    subgraph FC["阿里云 FC 3.0（按需拉起，无流量缩容到 0）"]
        subgraph FuncA["函数 A：Web 函数（在线服务）"]
            WebAPI["FastAPI + FastMCP<br/>stateless_http=True · 单实例多并发"]
        end

        subgraph AsyncPlatform["FC 3.0 平台异步任务能力（免自建中间件）"]
            Queue["内部异步队列<br/>生成 TaskID · Enqueued"]
            Monitor["任务状态大盘<br/>查进度 / 手动停止 / 重试 / 最长24h"]
            Queue --> Monitor
        end

        subgraph FuncB["函数 B：事件/任务函数（离线后台）"]
            Adapter["fc_job_adapter.py<br/>20行薄壳: 接收 /invoke"]
            Jobs["app/jobs/*<br/>纯 Python 业务任务"]
            Adapter --> Jobs
        end
    end

    DB["数据库 / 第三方 API / IoT 平台"]

    Agent -- "Streamable HTTP (/agent/mcp)" --> WebAPI
    Cron --> Queue
    Monitor -- "按需拉起容器" --> Adapter
    Jobs -- "返回状态/日志" --> Monitor
    WebAPI --> DB
    Jobs --> DB
```

> **核心特性**：函数 A 与函数 B 指向**同一个阿里云 ACR Docker 镜像**，仅通过覆盖启动命令区分入口。

---

## 3. 关键架构取舍分析（Trade-offs）

### 3.1 MCP 工具开发包选型

| 候选方案 | 包名 | 优点 | 缺点 | 结论 |
| :--- | :--- | :--- | :--- | :--- |
| **官方 SDK（内置 FastMCP）** | `mcp` | 官方维护、依赖轻、冷启动快、原生支持无状态 Streamable HTTP | 企业级周边中间件（如复杂 OAuth）需自行结合 FastAPI 编写 | **✅ 首选** |
| **独立版 FastMCP** | `fastmcp` | 功能更丰富（内置 OAuth/Middleware/Tool 代理、`from_fastapi()`） | 第三方独立演进，依赖略重于官方包 | 备选（需高级特性时切换，API 高度兼容） |
| **REST 自动转 MCP** | `fastapi-mcp` | 可基于 OpenAPI 自动把存量 FastAPI 接口转为 MCP Tool | 直接暴露 CRUD 接口对 Agent 语义不友好、上下文冗余、冷启动有解析开销 | 仅适合海量存量接口快速过渡，**新项目不推荐** |

**Serverless 适配硬性要求**：
1. 必须使用 **Streamable HTTP** 传输协议，弃用依赖长连接与内存态 Session 的旧版 SSE。
2. 必须开启 **`stateless_http=True`**（无状态模式），防止 Serverless 多实例扩缩容导致 Session 丢失；网关不支持流式分块时同步开启 **`json_response=True`**。
3. 必须在 FastAPI 的 `lifespan` 中启动 `mcp.session_manager.run()`。

---

### 3.2 Serverless 形态与阿里云产品选型

#### 函数型（FaaS） vs 容器型（Serverless Container）

| 维度 | 函数型（代码包 / FaaS） | 容器型（Docker 镜像） |
| :--- | :--- | :--- |
| **交付物** | ZIP 代码包 / Git 源码 | 标准 Docker 镜像 |
| **FastAPI 适配** | 往往需要 `mangum` 等事件适配器 | 原生 `uvicorn` 启动，**零代码改造** |
| **依赖与体积** | 有 ZIP 体积上限，C 扩展库打包麻烦 | 支持 GB 级镜像，完全掌控 OS 与底层库 |
| **流式与超时** | 限制较多 | 对 Streamable HTTP 与长耗时支持更好 |
| **厂商锁定** | 较强 | **极低**（标准容器随时迁走） |

#### 阿里云 Serverless 产品对比

- **FC 3.0（✅ 选定）**：按请求/毫秒计费，无流量真正 0 费用；**同时覆盖函数型与容器型**，对 Web 框架、流式响应和 AI/MCP 生态最友好。
- **SAE（Serverless 应用引擎）**：偏企业级 PaaS/微服务托管（自带 Nacos、灰度发布、常驻 Web 应用），适合复杂微服务集群，对于轻量 MCP 后端过重。
- **ECI / ASK**：免节点管理的 K8s，适合已有重度 K8s YAML 体系的团队，此处过度设计。

#### FC 3.0 内部概念区分（两个正交维度）

1. **按交互模型**：**事件函数**（处理异步事件/定时任务） vs **Web 函数**（直接转发标准 HTTP 请求到指定端口，FastAPI 选这个）。
2. **按交付形态**：**内置运行时**（ZIP） vs **自定义运行时**（ZIP + 自定义启动命令） vs **自定义容器**（Docker 镜像）。

**最终组合**：在线服务选 **Web 函数 + 自定义容器**；后台任务选 **事件/任务函数 + 自定义容器**（共用镜像）。

---

### 3.3 后端框架取舍：FastAPI vs Spring Boot

在 FC 3.0 自定义容器上两者都能跑（Java 侧可用 Spring AI MCP），但在 Serverless 场景下差异显著：

| 对比维度 | FastAPI (Python) | Spring Boot (Java / JVM) |
| :--- | :--- | :--- |
| **冷启动速度** | **0.5 ~ 2 秒**（几乎无感） | **5 ~ 15 秒**（JVM + Bean 扫描，Agent 首次调用易卡顿或超时） |
| **内存起步** | **256MB ~ 512MB** | **1GB ~ 2GB+**（按 `内存 × 时长` 计费成本更高） |
| **0 流量 0 费用体验** | 原生完美契合 | 若要消除冷启动，常需配 1 个预留实例（产生常驻费用）或做 GraalVM Native Image |

**决策**：面向 Agent 的独立 MCP 服务首选 **FastAPI**；仅当必须深度复用现有 Java 业务 SDK 时才考虑 Spring Boot（并需配合预留实例或迁往 SAE）。

---

### 3.4 定时任务架构与零绑定设计

#### 为什么绝对不能用进程内定时任务（`APScheduler` / `@Scheduled`）？
1. **会睡死**：无 HTTP 流量时 Serverless 会冻结 CPU 甚至销毁容器，进程内定时器不会触发。
2. **会重复执行**：高并发扩容到 N 个实例时，同一个定时任务会同时执行 N 遍。

#### 三种轻量定时模式对比

| 模式 | 实现方式 | 优点 | 缺点 |
| :--- | :--- | :--- | :--- |
| **模式 1** | FC 内置定时触发器 → 同函数 `POST /invoke` | 零额外产品、不暴露公网 | 在线服务与定时任务混跑，互相影响 |
| **模式 2** | EventBridge 定时规则 → HTTP 回调具体路由 | 代码完全标准 REST、支持一次性定时与重试 | 多管 EventBridge、需自行做好路由鉴权 |
| **模式 3（✅ 选定）** | **同镜像拆 2 个 FC 函数（Web + 任务函数）** | **资源与故障隔离、日志账单清晰、支持 24h 异步任务** | 多维护一个 FC 函数配置 |

#### 零绑定落地方式（结合 CLI 习惯）
- 核心定时逻辑全部写成纯 Python 模块（`app/jobs/`）+ 标准 CLI 入口（`app/cli.py`）。
- 仅在最外层增加一个 ~20 行的薄壳文件 `app/fc_job_adapter.py` 承接 FC 3.0 的 `/invoke`。
- 迁离阿里云时直接忽略或删除该薄壳文件，核心业务代码零改动。

---

### 3.5 长耗时任务：FC 3.0 异步任务（Async Task） vs 自建服务器方案

**本质定位**：FC 3.0 的「异步任务」是**云平台自带的调度与管控能力**，而非业务代码能力。

- **在 FC 3.0 上**：在函数 B 开启「异步任务」开关 + 调大超时（最高 24 小时），定时触发器触发后自动获得：内部排队、`TaskID` 追踪、状态大盘（`Enqueued / Running / Succeeded / Failed`）、手动强制停止、失败自动重试。
- **迁到普通服务器（ECS）的两种等价形态**：
  - **轻量版**：Linux `crontab` 直接执行 `docker run --rm my-image python -m app.cli <job>`（最简，无状态大盘与重试）。
  - **完整版**：自建常驻中间件 `Redis/RabbitMQ + Celery Worker + Celery Beat + Flower`（功能等价，但需常驻机器与运维成本）。

```mermaid
flowchart LR
    subgraph ECS_Light["普通服务器轻量版"]
        Cron["Linux crontab"] --> CLI1["app/cli.py"] --> Job1["app/jobs/*"]
    end

    subgraph ECS_Full["普通服务器完整版（等价 FC 异步任务）"]
        Beat["Celery Beat"] --> Broker["Redis / RabbitMQ"]
        Flower["Flower 状态大盘"] --- Broker
        Broker --> Worker["Celery Worker"] --> Job2["app/jobs/*"]
    end
```

---

### 3.6 削峰填谷与消息队列（RabbitMQ 取舍）

**核心认知**：Serverless 解决了计算层弹性，但**削峰填谷保护的对象变成了脆弱的下游**（如 MySQL 连接池上限、第三方 API/大模型 RPM 限流）。弹性过猛反而容易把下游“弹死”。

**为何不建议自建/购买 RabbitMQ**：
- 常驻集群破坏 Serverless “无流量 0 费用、免运维”的初衷；
- Serverless 容器按请求唤醒，不适合运行长连接常驻 Consumer。

**分阶段演进策略**：
1. **阶段 1（初期 / 中小并发）**：**不引入 MQ**。直接利用 FC 同步调用；有异步/限流需求时，用 **FC 3.0 异步调用 + 设置函数最大实例数**（如限制最多 10 个实例保护数据库）。
2. **阶段 2（IoT 海量突发上报 / 强解耦 / 绝不丢消息）**：接入按条计费的 Serverless 消息服务（**阿里云 MNS** 或 **RocketMQ 5.0 Serverless 版**），通过事件触发器按需拉起 FC 消费；代码侧抽象一层 `publish/consume` 接口，保留迁回 RabbitMQ 的能力。

---

## 4. 推荐工程结构与代码模板

### 4.1 目录结构

```text
my-mcp-service/
├── Dockerfile
├── requirements.txt
└── app/
    ├── main.py             # FastAPI + FastMCP（函数 A：Web 函数入口）
    ├── cli.py              # 标准 CLI 入口（本地 / ECS crontab / K8s CronJob）
    ├── fc_job_adapter.py   # 阿里云 FC 3.0 专用薄壳（函数 B 入口，随时可删）
    └── jobs/
        ├── __init__.py     # 任务注册表
        └── sync_device.py  # 纯 Python 业务任务
```

### 4.2 `requirements.txt`

```text
fastapi>=0.115.0
uvicorn[standard]>=0.30.0
mcp>=1.6.0
```

### 4.3 `app/main.py`（Web + MCP 入口）

```python
from contextlib import AsyncExitStack, asynccontextmanager
from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP

# 无状态 HTTP 模式（Serverless 必备）
mcp = FastMCP(
    "iot-agent-tools",
    stateless_http=True,
    json_response=True,
)


@mcp.tool()
async def query_device_status(device_id: str) -> dict:
    """查询指定设备的实时在线状态与告警信息。"""
    return {"device_id": device_id, "online": True}


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(mcp.session_manager.run())
        yield


app = FastAPI(title="IoT Agent MCP Service", lifespan=lifespan)

# 挂载 MCP（最终端点路径：/agent/mcp）
app.mount("/agent", mcp.streamable_http_app())


@app.get("/health")
async def health():
    return {"status": "ok"}
```

### 4.4 `app/jobs/__init__.py` 与 `app/cli.py`（纯 CLI 任务层）

```python
# app/jobs/__init__.py
from app.jobs.sync_device import run as sync_device

JOBS = {
    "sync_device": sync_device,
}
```

```python
# app/cli.py
import asyncio
import inspect
import sys
from app.jobs import JOBS


async def run_job_async(job_name: str, payload: dict | None = None):
    fn = JOBS.get(job_name)
    if not fn:
        raise ValueError(f"Unknown job: {job_name}, available: {list(JOBS.keys())}")
    if inspect.iscoroutinefunction(fn):
        return await fn(payload or {})
    return fn(payload or {})


if __name__ == "__main__":
    # 本地 / ECS 运行：python -m app.cli sync_device
    asyncio.run(run_job_async(sys.argv[1]))
```

### 4.5 `app/fc_job_adapter.py`（FC 3.0 专用薄壳）

```python
import json
from fastapi import FastAPI, Request
from app.cli import run_job_async

app = FastAPI()


@app.post("/invoke")
async def invoke(request: Request):
    body = await request.json()
    raw_payload = body.get("payload", "{}")
    data = json.loads(raw_payload) if isinstance(raw_payload, str) else raw_payload
    job_name = data.get("job")
    result = await run_job_async(job_name, data)
    return {"status": "ok", "job": job_name, "result": result}
```

### 4.6 `Dockerfile`（单镜像多环境通用）

```dockerfile
FROM python:3.12-slim
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# 默认启动在线 Web + MCP 服务
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "9000"]
```

---

## 5. 多环境部署与平滑迁移对照

| 运行环境 | 在线服务（Web + MCP） | 定时 / 后台任务 |
| :--- | :--- | :--- |
| **本地开发** | `uvicorn app.main:app --reload --port 9000` | `python -m app.cli sync_device` |
| **阿里云 FC 3.0** | **函数 A（Web 函数）**：用默认 `CMD`，开单实例多并发 | **函数 B（事件/任务函数）**：同镜像，启动命令覆盖为 `uvicorn app.fc_job_adapter:app --host 0.0.0.0 --port 9000`；开「异步任务」+ 定时触发器（payload: `{"job": "sync_device"}`） |
| **普通云服务器（ECS）** | `docker run -d -p 9000:9000 my-image` | `crontab`：`docker run --rm my-image python -m app.cli sync_device`（重任务按需加 Redis + Celery） |
| **Kubernetes** | `Deployment` 使用默认 `CMD` | `CronJob` 覆盖 command 为 `["python", "-m", "app.cli", "sync_device"]` |

---

## 6. 上线前避坑检查清单（Checklist）

- [ ] **MCP 无状态**：已确认 `FastMCP(..., stateless_http=True)`，并在 FastAPI `lifespan` 中运行了 `mcp.session_manager.run()`。
- [ ] **接口鉴权**：函数 A 对外暴露的 `/agent/mcp` 已通过 FastAPI Middleware 校验 Bearer Token / API Key。
- [ ] **并发与成本**：函数 A 在 FC 3.0 已开启**单实例多并发**（如 20~50），发挥 FastAPI 异步优势。
- [ ] **下游保护**：已为函数 A/B 设置合理的**最大实例数上限**，防止突发流量打爆 MySQL 连接池或第三方 API 限流。
- [ ] **长耗时隔离**：函数 B 已调大超时时间并开启 FC 3.0 **异步任务**，避免影响在线 MCP 服务。
- [ ] **镜像瘦身**：使用 `python:3.12-slim` + 合理 `.dockerignore` 控制镜像体积，并在 FC 3.0 开启镜像加速以缩短冷启动时间。
