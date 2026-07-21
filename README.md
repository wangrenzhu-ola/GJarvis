# GJarvis

GJarvis 是一个 **低门槛 AI Infra Jarvis 助手入口**：把非工程成员的自然语言需求，转换成结构化、可审阅、可追踪的 GitHub Issue 草稿，并给出进入 GCW（Gale/Hermes Compound Workflow）的标准 handoff 指令。

MVP 目标不是替代 Hermes/GCW，而是在它们前面提供一层轻量产品包装：**需求入口 → 结构化建单 → `/gcw <issue-url>` 执行交接**。

## Product Positioning

- **面向用户**：运营、产品、业务协作方、AI Infra 支持团队。
- **核心价值**：用自然语言提交需求，不要求用户理解 Issue 模板、PMO 流程或 GCW 执行细节。
- **MVP 形态**：stdlib-first Python CLI + 可安装 console script + GitHub CLI dry-run/create wrapper。
- **安全默认**：默认只输出草稿或 dry-run 命令；只有显式传入 `--repo` 和 `--yes` 才会调用 `gh issue create`。

## Core Flow

```text
User natural language (CLI / HTTP / Feishu webhook)
  -> GJarvis demand parser
  -> Structured demand card
  -> Markdown GitHub Issue draft
  -> Optional gh issue create (dry-run by default)
  -> /gcw <issue-url>
  -> GCW PMO execution and artifact return
```

结构化字段包括：

- title
- background
- scope / MVP
- acceptance criteria
- non-goals
- priority
- labels
- raw demand
- GCW handoff hint

## Quickstart

> Canonical repository: `wangrenzhu-ola/GJarvis` (`https://github.com/wangrenzhu-ola/GJarvis`). Historical `GaleJarvis` references are legacy only; new installer/docs/issues must use `GJarvis`. See [`docs/repository_canonical.md`](docs/repository_canonical.md).

### 1. Install for local development

```bash
git clone git@github.com:wangrenzhu-ola/GJarvis.git
cd GJarvis
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e '.[dev]'
```

核心代码只依赖 Python 标准库；`pytest` 仅用于开发测试。

### 2. Generate an Issue draft from text

```bash
python -m gjarvis.cli draft \
  "帮我做一个面向运营同学的模型效果日报自动生成工具，需要从评测表读取数据、生成摘要并发到飞书" \
  --source feishu \
  --priority high \
  --requester demo-user
```

安装后也可以使用 console script：

```bash
gjarvis draft "帮我把客户反馈整理成需求池并创建 GitHub Issue" --source feishu
```

若需求较长，可从文件读取：

```bash
gjarvis draft --file demand.txt --priority medium --output issue.md
```

默认输出 Markdown；需要结构化 JSON 时：

```bash
gjarvis draft "需要把自然语言需求转换成 GitHub Issue 草稿" --json
```

### 3. GitHub Issue creation: dry-run by default

先生成 Markdown：

```bash
gjarvis draft "需要一个低门槛需求入口，自动生成结构化 Issue" --output issue.md
```

查看将执行的 GitHub CLI 命令（不会创建远端 Issue）：

```bash
gjarvis create-issue \
  --repo wangrenzhu-ola/GJarvis \
  --title "GJarvis demand intake MVP" \
  --body-file issue.md \
  --label demand \
  --label gcw
```

确认后才真实创建：

```bash
gjarvis create-issue \
  --repo wangrenzhu-ola/GJarvis \
  --title "GJarvis demand intake MVP" \
  --body-file issue.md \
  --label demand \
  --label gcw \
  --yes
```

真实创建依赖本机安装并登录 GitHub CLI：

```bash
gh auth login
```

### 4. Run the HTTP service / Docker runtime

Local HTTP service:

```bash
gjarvis-http --host 0.0.0.0 --port 8080
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/conversation \
  -H 'Content-Type: application/json' \
  -d '{"text":"需要从飞书收集需求并生成 Issue 草稿","repo":"wangrenzhu-ola/GJarvis"}'
```

Docker runtime:

```bash
cp .env.example .env
docker compose up --build
```

Black-box acceptance（构建并启动容器，验证 health、conversation、dry-run Issue create、GCW handoff、Feishu webhook smoke）：

```bash
python scripts/docker/blackbox_acceptance.py
```

Feishu callback/auth/safety/troubleshooting 详见 [`docs/feishu_runtime.md`](docs/feishu_runtime.md)。

### 5. Boss Mac one-click profile scaffold

为 Boss Mac 准备隔离的 Hermes/GJarvis profile（默认只写本地 scaffold，不安装/启动服务，不打印 secrets）：

```bash
scripts/install-boss-mac.sh
```

生成位置为 `~/.hermes-gjarvis-boss`，不会修改 Infra `~/.hermes`。Feishu QR/binding 由 Hermes native gateway setup 完成：

```bash
export HERMES_HOME="$HOME/.hermes-gjarvis-boss"
hermes gateway setup
```

launchd 模板与诊断：

```bash
scripts/install-boss-mac.sh --install-launchd
scripts/install-boss-mac.sh --diagnose-launchd
```

详见 [`docs/boss_mac_install.md`](docs/boss_mac_install.md)。

### 6. GCW Handoff

Issue 创建并审阅后，将 Issue URL 交给 GCW：

```bash
gjarvis gcw-handoff https://github.com/wangrenzhu-ola/GJarvis/issues/123
```

输出：

```text
/gcw https://github.com/wangrenzhu-ola/GJarvis/issues/123
```

把该命令粘贴到 Hermes/GCW 入口，进入 PMO 带队执行流程。

## GCW Handoff Contract

GJarvis 只负责生成结构化需求卡片和 Issue 草稿；GCW 执行链路从 Issue URL 开始。建议 Issue 至少包含：

1. 背景和原始需求
2. MVP 范围
3. 验收标准
4. 非目标
5. 优先级和来源
6. `/gcw <issue-url>` handoff 说明

详见 [`docs/gcw_handoff.md`](docs/gcw_handoff.md)。

## Repository Layout

```text
GJarvis/
├── pyproject.toml
├── README.md
├── docs/
│   ├── architecture.md
│   ├── boss_mac_install.md
│   ├── feishu_runtime.md
│   ├── gcw_handoff.md
│   └── repository_canonical.md
├── scripts/
│   ├── install-boss-mac.sh
│   └── docker/
│       └── blackbox_acceptance.py
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── src/gjarvis/
│   ├── cli.py
│   ├── feishu.py
│   ├── github_client.py
│   ├── http_service.py
│   ├── models.py
│   ├── parser.py
│   ├── renderer.py
│   └── workflow.py
└── tests/
    ├── test_cli_smoke.py
    ├── test_github_client.py
    ├── test_parser.py
    └── test_renderer.py
```

## Boss Query Bot

Read-only query skill pack for Boss David (`skills/boss-query/`). Constraints:

- Table-first output.
- ≤3 sentences, ≤500 chars per response.
- No mutations, no secrets, no deployment.

Quick validation:

```bash
python -m pytest tests/test_boss_query_readonly.py -q
python scripts/sync_skills_to_bot.py --repo-path . --bot-env ./bot-env --dry-run
```

## Validation

```bash
pytest -q
python -m gjarvis.cli draft "帮我做一个需求入口，需要生成 Issue 草稿并输出 GCW handoff" --source cli --priority high
python -m gjarvis.http_service --host 127.0.0.1 --port 8080
python scripts/docker/blackbox_acceptance.py
python -m gjarvis.cli gcw-handoff https://github.com/wangrenzhu-ola/GJarvis/issues/1
```

## Metabase card 5805 MCP

A minimal read-only stdio MCP for optimizer spend reporting is documented in
[`docs/metabase_card_5805_mcp.md`](docs/metabase_card_5805_mcp.md).

## Roadmap

- **MVP+1: LLM/Hermes Parser**：用可配置 LLM/Hermes Gateway backend 增强自然语言结构化质量。
- **MVP+2: Feishu/Weixin Adapter**：从 IM 消息接收需求，复用同一 parser 和 renderer。
- **MVP+3: Confirm-to-create**：用户在 IM 中确认后创建 Issue，并回传 URL。
- **MVP+4: GCW Status Callback**：把 PMO/GCW 执行状态和产物回填到 Issue 或 IM。
- **MVP+5: Knowledge Base Enrichment**：检索企业知识库和历史 Issue，补充背景、风险和验收建议。
- **MVP+6: Permissions and Audit**：引入团队权限、审批、敏感信息过滤和审计日志。

## Non-goals for MVP

- 不实现完整 Feishu/Weixin 多渠道网关。
- 不做复杂权限/审批系统。
- 不要求网络或 GitHub token 才能生成草稿与运行测试。
- 不直接自动触发 GCW；只输出 `/gcw <issue-url>` handoff 指令。
