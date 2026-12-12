# FastAPI 全栈 Serverless 项目工程规范

适用场景：**FastAPI + PostgreSQL + Vue 3 全栈项目**，采用 **Docker Custom Container + Serverless** 部署与 **GitHub Actions** 交付。供 AI Agent 在新项目中作为架构、编码与部署规范直接遵循。

---

## 1. 标准项目目录结构

```text
<project-root>/
├── .env                        # 本地唯一配置与密钥真源（Git 忽略）
├── .env.example                # 仅保留实际使用的变量名占位，无废弃项
├── .github/workflows/
│   ├── ci.yml                  # 自动触发：代码检查、类型检查、测试、构建校验
│   └── cd.yml                  # 手动触发：镜像构建推送、数据库迁移、Serverless 发布
├── backend/                    # 纯后端业务与迁移代码（严禁混入任何部署文件）
│   ├── alembic/                # 数据库迁移脚本（含表结构与幂等基础数据）
│   ├── alembic.ini
│   ├── app/
│   │   ├── main.py             # FastAPI 实例组装、CORS 与路由挂载
│   │   ├── api/                # 路由层：参数解析、依赖注入、领域异常映射为 HTTP 状态码
│   │   ├── services/           # 服务层：纯业务逻辑与领域异常（不依赖 FastAPI HTTP 对象）
│   │   ├── infra/              # 基础设施层：数据库 Repository、外部 HTTP/RPC 客户端封装
│   │   ├── db/                 # ORM 模型（models.py）、异步引擎与 Session 管理（session.py）
│   │   ├── schemas/            # Pydantic 请求与响应数据模型
│   │   └── core/               # config.py（环境变量加载）与 constants.py（业务静态常量）
│   ├── tests/                  # API、配置校验、外部 Client Mock 与 Alembic 迁移测试
│   ├── pyproject.toml
│   └── uv.lock
├── frontend/                   # 前端工程（独立部署，不由 FastAPI 托管静态构建产物）
│   ├── src/
│   │   ├── api/                # 后端 HTTP 接口调用封装
│   │   ├── components/         # 单一职责 UI 组件
│   │   ├── composables/        # 状态管理与组合式业务逻辑
│   │   ├── types/              # TypeScript 类型定义
│   │   ├── utils/              # 纯函数工具
│   │   └── styles/             # 全局样式
│   ├── tests/                  # Vitest 单元测试
│   ├── package.json
│   └── package-lock.json
└── deploy/                     # 容器化与 Serverless 发布脚本（与业务源码物理隔离）
    ├── Dockerfile              # 后端生产镜像构建定义（构建上下文指向 backend/）
    ├── Dockerfile.dockerignore
    ├── deploy_serverless.py    # Serverless 资源更新、环境变量注入、健康检查与失败回滚
    └── release.sh              # 本地一键发布：同步根 .env 至远端 Secret 并触发 cd.yml
```

---

## 2. 架构边界与分层约束

- **禁止文件平铺与大文件堆积**：前后端均按上述目录拆分职责，单一文件只承担单一职责，体量增大时及时按模块拆分。
- **后端单向依赖链**：严格遵守 `api → services → infra → db`（`schemas` 与 `core` 为基础横切层），严禁反向依赖或跨层直接操作数据库 Session 编写业务查询。
- **协议层与业务层解耦**：`services/` 仅抛出自定义领域异常（如 `services/exceptions.py`），统一由 `api/` 捕获并映射为 `HTTPException` 或特定 HTTP 状态码。
- **Serverless 无侵入化**：后端以标准 **Custom Container（自定义容器镜像）** 运行在 Serverless 平台，`backend/` 保持纯正 FastAPI 结构，不编写云厂商专有 Handler 适配代码。
- **前后端分离部署**：前端独立构建与托管，直接通过 HTTPS 请求后端 JSON API，不将前端 `dist` 打包进后端容器。

---

## 3. 技术栈与依赖偏好

### 3.1 后端（Python）
- **运行时与包管理**：**Python 3.14+**，统一使用 **`uv`**（`pyproject.toml` + `uv.lock`）。
- **核心栈**：`fastapi[standard]`、`sqlalchemy[asyncio]` + `asyncpg`、`alembic`、`pydantic-settings`、`httpx`。
- **质量与测试**：统一使用 **`ruff`**（lint + format）、**`ty`**（类型检查）、`pytest` + `pytest-asyncio`。
- **依赖声明克制**：
  - 已被框架 extra 传递包含的底层包**不再重复显式声明**（例如 `fastapi[standard]` 已包含 `uvicorn`，`sqlalchemy[asyncio]` 已包含 `greenlet`）。
  - 对接轻量级第三方 REST 接口时，优先在 `infra/` 中基于 `httpx` 做薄客户端封装（测试注入 `httpx.MockTransport`），避免引入重型或非官方 SDK。

### 3.2 前端（Web）
- **核心栈**：**Vue 3 + TypeScript + Vite + Vitest**，界面保持简洁、清晰、美观。
- **包管理**：统一使用 **`npm`**（提交 `package-lock.json`），**不使用 `pnpm`**。

### 3.3 云服务选型倾向
- 优先选用全托管 / Serverless 云产品，同时优先基于标准协议与通用容器形态对接，降低云厂商锁定。

---

## 4. 配置、常量与密钥管理

- **根 `.env` 单一真源**：
  - 所有密钥与环境差异化参数统一存放在项目根目录 `.env`（Git 忽略），`backend/app/core/config.py` 直接读取该文件。
  - **配置与常量严格区分**：`.env` 仅存放密钥、连接地址、跨环境可变参数；固定业务或协议语义的值（如外部路径模板、自定义 Header 名、业务阈值、固定枚举）统一写入 `app/core/constants.py`，**严禁放入 `.env`**。
- **零默认值强校验（Zero Defaults）**：`Settings` 类基于 `pydantic-settings` 定义，**所有环境变量均不设兜底默认值**且拒绝空字符串，缺失配置时在启动阶段直接报错（Fail-Fast）。
- **单一配置链路（拒绝多处重复维护）**：
  - 不创建 `deploy/config.json` 等中间配置文件，也不在 CI/CD 平台手工拆散维护业务环境变量。
  - 固定不变的部署参数（如云区域、镜像仓库地址、Serverless 函数名与规格）直接定义为 `cd.yml` 或 `deploy_serverless.py` 顶部常量。
  - GitHub Repository Secrets 仅维护云平台访问凭证（AK/SK）与单一的 `APP_DOTENV`（整份 `.env` 内容）。
  - `deploy_serverless.py` 直接导入并复用 `backend` 的 `Settings` 解析 `.env`，仅将后端声明所需的配置项注入 Serverless 容器环境，避免重复维护键名列表或泄露无关本地密钥。

---

## 5. 数据库与迁移规范

- **Serverless 连接管理**：异步数据库引擎在 Serverless 环境下使用无连接池模式（如 SQLAlchemy `NullPool`），防止实例冻结与扩缩容导致连接失效或连接数耗尽。
- **Alembic 统一收口**：**禁止编写独立的 `seed.py`**；表结构变更与系统必需的初始基础数据均由 Alembic 迁移脚本管理（初始数据写入须幂等，如 `ON CONFLICT DO NOTHING`）。
- **向前兼容迁移与回滚策略（Expand-and-Contract）**：
  - 数据库迁移在 CD 阶段、新容器部署之前执行（`alembic upgrade head`）。
  - 迁移脚本保持向后兼容；若随后 Serverless 部署或健康检查失败，脚本**自动将 Serverless 服务回滚至上一版本镜像，但绝不自动执行 `alembic downgrade`**。

---

## 6. CI/CD 与发布规范

- **CI 与 CD 物理分离**：
  - `ci.yml`（自动）：`push` / `pull_request` 自动触发，覆盖全部子工程的 lint、format 检查、类型检查、单元测试与构建检查。
  - `cd.yml`（手动）：**仅配置 `workflow_dispatch` 手动触发**，严禁每次 `git push` 自动上线。运行时将 `APP_DOTENV` 临时还原为根 `.env` 供迁移与部署读取，并在 `if: always()` 步骤中删除。
- **一键发布脚本**：通过 `deploy/release.sh` 封装 `gh secret set APP_DOTENV < .env` 与 `gh workflow run cd.yml`。
- **脚本语言分工**：几行命令串联使用 Shell；凡涉及云 API 鉴权调用、JSON 处理、状态轮询、健康检查与失败自动回滚的部署脚本，统一使用 **Python 标准库** 编写。

---

## 7. 代码风格与注释规范

- **业务代码零冗余注释**：`backend/` 与 `frontend/` 依靠分层结构、语义化命名与类型系统自解释，**不添加行内解释性注释与冗余 docstring**。
- **部署/自动化脚本附中文步骤摘要**：在 `deploy/*.py` 等多步骤自动化脚本的文件末尾，用中文按编号（`1. ... 2. ... 3. ...`）列出核心执行流程摘要。
