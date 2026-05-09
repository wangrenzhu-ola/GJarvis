# Boss Mac one-click installer

`scripts/install-boss-mac.sh` prepares a safe, isolated Boss Mac profile for the Hermes-backed GJarvis entrypoint.

## Safety defaults

- Creates/uses `~/.hermes-gjarvis-boss`, never Infra `~/.hermes`.
- Checks required macOS dependencies (`git`, `python3`) and reports optional helpers (`brew`, `uv`, `bun`, `hermes`) with remediation hints.
- Writes only scaffold/config/template files by default; it does **not** install or start launchd unless explicitly requested.
- Does not collect, echo, or print Feishu/GitHub/model secrets.
- Delegates Feishu QR/binding to Hermes native gateway setup; GJarvis does not reimplement QR onboarding.
- Installs the built-in Boss Skill Pack manifest/policy as a safe allowlist record: A-tier strategy, reporting, knowledge synthesis, and app-review skills are allowed; high-risk engineering, credential, deployment, remote execution, and red-team skills are blocked by default.

## Basic usage

```bash
scripts/install-boss-mac.sh
```

Useful safe checks:

```bash
scripts/install-boss-mac.sh --dry-run
scripts/install-boss-mac.sh --diagnose-launchd
scripts/gjarvis-doctor.sh
```

Generated profile files include:

```text
~/.hermes-gjarvis-boss/
├── README.md
├── config/
│   ├── boss-skill-pack.manifest.yaml
│   ├── boss-skill-policy.yaml
│   ├── gjarvis-boss.env.example
│   └── profile.yaml
├── launchd/
│   └── com.gjarvis.boss.hermes-gateway.plist
└── logs/
```

## Boss Skill Pack policy

The source manifest is tracked in the repository at `skills/boss-pack/manifest.yaml`. During install, the script copies it into the isolated profile as `config/boss-skill-pack.manifest.yaml` and writes `config/boss-skill-policy.yaml`.

Default policy:

- allow only A-tier boss-facing skills:
  - `strategic-review`
  - `executive-report`
  - `knowledge-synthesis`
  - `app-review`
- block high-risk categories/capabilities by default:
  - engineering write operations
  - credential/token/secret operations
  - deployment/release/infrastructure operations
  - local or remote unrestricted execution/SSH
  - red-team/offensive security skills

The manifest and generated policy are non-secret guardrail records. They do not copy credentials, grant unrestricted terminal access, or enable deployment/credential operations.

## Feishu QR / binding

After installing Hermes Agent, run Hermes native setup with the isolated profile:

```bash
export HERMES_HOME="$HOME/.hermes-gjarvis-boss"
hermes gateway setup
```

If your Hermes CLI is older, use the fallback recommended by Hermes:

```bash
HERMES_HOME="$HOME/.hermes-gjarvis-boss" hermes setup
```

Do not paste secrets into terminal logs, chat, screenshots, or git-tracked files.

## launchd gateway template

Install the generated launchd plist only when you are ready to run the Hermes gateway from this profile:

```bash
scripts/install-boss-mac.sh --install-launchd
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/com.gjarvis.boss.hermes-gateway.plist"
launchctl kickstart -k "gui/$(id -u)/com.gjarvis.boss.hermes-gateway"
```

Or let the installer bootstrap it explicitly:

```bash
scripts/install-boss-mac.sh --install-launchd --load-launchd
```

Diagnostics:

```bash
scripts/install-boss-mac.sh --diagnose-launchd
HERMES_HOME="$HOME/.hermes-gjarvis-boss" hermes gateway status
```


## Secret-free doctor验收

Story #11 提供 `scripts/gjarvis-doctor.sh`，用于在不打印任何 token/secret 值的前提下检查 Boss Mac profile：

```bash
scripts/gjarvis-doctor.sh
scripts/gjarvis-doctor.sh --profile-dir "$HOME/.hermes-gjarvis-boss" --no-launchctl
```

Doctor 覆盖：profile 隔离、Hermes/GJarvis profile 配置、launchd/gateway 模板与状态、Feishu/Lark 配置标记（仅报告 key 名，不输出值）、HKTMemory/企业知识库只读设置、Boss Skill Pack manifest/policy 安装，以及高风险技能/能力 blocklist。缺少运行时绑定（例如尚未 QR 绑定或尚未加载 launchd）会以 WARN 和修复建议呈现；缺少必需 profile/policy 文件或 blocklist 则为 FAIL。
