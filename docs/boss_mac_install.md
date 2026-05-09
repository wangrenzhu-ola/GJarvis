# Boss Mac one-click installer

`scripts/install-boss-mac.sh` prepares a safe, isolated Boss Mac profile for the Hermes-backed GJarvis entrypoint.

## Safety defaults

- Creates/uses `~/.hermes-gjarvis-boss`, never Infra `~/.hermes`.
- Checks required macOS dependencies (`git`, `python3`) and reports optional helpers (`brew`, `uv`, `bun`, `hermes`) with remediation hints.
- Writes only scaffold/config/template files by default; it does **not** install or start launchd unless explicitly requested.
- Does not collect, echo, or print Feishu/GitHub/model secrets.
- Delegates Feishu QR/binding to Hermes native gateway setup; GJarvis does not reimplement QR onboarding.

## Basic usage

```bash
scripts/install-boss-mac.sh
```

Useful safe checks:

```bash
scripts/install-boss-mac.sh --dry-run
scripts/install-boss-mac.sh --diagnose-launchd
```

Generated profile files include:

```text
~/.hermes-gjarvis-boss/
├── README.md
├── config/
│   ├── gjarvis-boss.env.example
│   └── profile.yaml
├── launchd/
│   └── com.gjarvis.boss.hermes-gateway.plist
└── logs/
```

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
