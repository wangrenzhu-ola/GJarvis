#!/usr/bin/env bash
# Safe one-click installer for the Boss Mac GJarvis/Hermes profile.
# It intentionally scaffolds an isolated HERMES_HOME and delegates Feishu QR
# onboarding to Hermes native gateway setup instead of handling credentials here.

set -euo pipefail
IFS=$'\n\t'

readonly SCRIPT_NAME="$(basename "$0")"
readonly SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

resolve_login_home() {
  python3 - <<'PY' 2>/dev/null || printf '%s\n' "$HOME"
import os
import pwd

print(pwd.getpwuid(os.getuid()).pw_dir)
PY
}

readonly LOGIN_HOME="$(resolve_login_home)"
readonly DEFAULT_PROFILE_DIR="$LOGIN_HOME/.hermes-gjarvis-boss"
readonly DEFAULT_LABEL="com.gjarvis.boss.hermes-gateway"
readonly DEFAULT_REPO="wangrenzhu-ola/GJarvis"
readonly DEFAULT_MODEL="kimi-coding/kimi-k2.6"
readonly BOSS_PACK_MANIFEST_SRC="$REPO_ROOT/skills/boss-pack/manifest.yaml"

PROFILE_DIR="${GJARVIS_BOSS_PROFILE:-$DEFAULT_PROFILE_DIR}"
LABEL="$DEFAULT_LABEL"
DRY_RUN=0
FORCE=0
INSTALL_LAUNCHD=0
LOAD_LAUNCHD=0
DIAGNOSE_LAUNCHD=0
SETUP_FEISHU=0
SKIP_DEPS=0

usage() {
  cat <<USAGE
Usage: $SCRIPT_NAME [options]

Create an isolated Boss Mac Hermes/GJarvis profile at the login user's ~/.hermes-gjarvis-boss.
Default behavior writes only local scaffold files and prints next steps; it does
not install launchd, does not start services, and does not print or collect secrets.

Options:
  --profile-dir PATH       Profile directory (default: $DEFAULT_PROFILE_DIR)
  --dry-run                Show actions without writing files or running setup
  --force                  Overwrite scaffold files managed by this installer
  --install-launchd        Install launchd plist into the login user's ~/Library/LaunchAgents
  --load-launchd           With --install-launchd, bootstrap/kickstart the service
  --diagnose-launchd       Print launchd status/log commands for this profile
  --setup-feishu           Invoke Hermes native gateway setup for QR/binding
  --skip-deps              Skip dependency checks (useful for CI/syntax smoke)
  -h, --help               Show this help

Environment:
  GJARVIS_BOSS_PROFILE     Alternate profile directory
USAGE
}

log() { printf '[gjarvis-boss] %s\n' "$*"; }
warn() { printf '[gjarvis-boss][warn] %s\n' "$*" >&2; }
fail() { printf '[gjarvis-boss][error] %s\n' "$*" >&2; exit 1; }

run() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '[dry-run] %q' "$1"
    shift || true
    local arg
    for arg in "$@"; do printf ' %q' "$arg"; done
    printf '\n'
  else
    "$@"
  fi
}

write_file() {
  local path="$1"
  local mode="$2"
  local tmp
  tmp="$(mktemp)"
  cat > "$tmp"

  if [[ -e "$path" && "$FORCE" -ne 1 ]]; then
    warn "exists, keeping existing file: $path (use --force to overwrite)"
    rm -f "$tmp"
    return 0
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "would write $path"
    rm -f "$tmp"
    return 0
  fi

  mkdir -p "$(dirname "$path")"
  install -m "$mode" "$tmp" "$path"
  rm -f "$tmp"
  log "wrote $path"
}

have() { command -v "$1" >/dev/null 2>&1; }

sync_static_file() {
  local src="$1"
  local dst="$2"
  local mode="$3"

  if [[ ! -f "$src" ]]; then
    fail "missing required source file: $src"
  fi

  if [[ -e "$dst" && "$FORCE" -ne 1 ]]; then
    if cmp -s "$src" "$dst"; then
      log "already up to date: $dst"
    else
      warn "exists, keeping existing file: $dst (use --force to overwrite)"
    fi
    return 0
  fi

  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "would sync $src -> $dst"
    return 0
  fi

  mkdir -p "$(dirname "$dst")"
  install -m "$mode" "$src" "$dst"
  log "synced $dst"
}

check_deps() {
  [[ "$SKIP_DEPS" -eq 1 ]] && return 0

  if [[ "$(uname -s)" != "Darwin" ]]; then
    fail "This installer is for macOS. Detected: $(uname -s)."
  fi

  local missing=0
  for dep in git python3; do
    if have "$dep"; then
      log "found required dependency: $dep ($(command -v "$dep"))"
    else
      warn "missing required dependency: $dep"
      missing=1
    fi
  done

  if [[ "$missing" -ne 0 ]]; then
    cat >&2 <<'REMEDIATION'
Install missing required dependencies, then rerun:
  xcode-select --install          # provides git on a clean Mac
  # or, if Homebrew is available:
  brew install git python@3
REMEDIATION
    exit 2
  fi

  for dep in brew uv bun hermes; do
    if have "$dep"; then
      log "found optional dependency: $dep ($(command -v "$dep"))"
    else
      case "$dep" in
        brew) warn "optional Homebrew not found; install from https://brew.sh/ if needed" ;;
        uv) warn "optional uv not found; install with: brew install uv" ;;
        bun) warn "optional bun not found; install with: brew install oven-sh/bun/bun" ;;
        hermes) warn "Hermes CLI not found on PATH; install Hermes Agent before Feishu QR/gateway setup" ;;
      esac
    fi
  done
}

ensure_profile_dirs() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "would create profile directories under $PROFILE_DIR"
    return 0
  fi
  mkdir -p \
    "$PROFILE_DIR" \
    "$PROFILE_DIR/config" \
    "$PROFILE_DIR/logs" \
    "$PROFILE_DIR/launchd" \
    "$PROFILE_DIR/state" \
    "$PROFILE_DIR/tmp"
  chmod 700 "$PROFILE_DIR" "$PROFILE_DIR/config" "$PROFILE_DIR/state" "$PROFILE_DIR/tmp"
  log "prepared isolated profile: $PROFILE_DIR"
}

write_scaffold() {
  write_file "$PROFILE_DIR/README.md" 0644 <<EOF_README
# GJarvis Boss Hermes Profile

This directory is the isolated Boss Mac profile for GJarvis/Hermes.

- HERMES_HOME: \`$PROFILE_DIR\`
- It intentionally does **not** use or modify Infra \`~/.hermes\`.
- Secrets/tokens are not generated or printed by the installer.
- Built-in Boss Skill Pack policy is installed under \`config/\` for safe-by-default skill selection.

## Boss Skill Pack

The installer records the curated Boss Skill Pack manifest and local policy here:

- \`$PROFILE_DIR/config/boss-skill-pack.manifest.yaml\`
- \`$PROFILE_DIR/config/boss-skill-policy.yaml\`

Defaults allow only A-tier strategy/reporting/knowledge/app-review skills and block high-risk engineering, credential, deployment, remote execution, and red-team capabilities. The policy is a guardrail record only; it does not grant credentials or unrestricted terminal access.

## Feishu QR / binding

Use Hermes native gateway setup from this profile; do not paste secrets into logs:

\`\`\`bash
export HERMES_HOME="$PROFILE_DIR"
hermes gateway setup   # preferred when available
# or: hermes setup     # fallback for older Hermes CLI versions
\`\`\`

After QR/binding, start or inspect the gateway with Hermes native commands:

\`\`\`bash
export HERMES_HOME="$PROFILE_DIR"
hermes gateway status
hermes gateway start
\`\`\`

## launchd

Template plist lives at:

\`$PROFILE_DIR/launchd/$LABEL.plist\`

Install with:

\`\`\`bash
scripts/install-boss-mac.sh --install-launchd
launchctl print "gui/\$(id -u)/$LABEL"
\`\`\`
EOF_README

  write_file "$PROFILE_DIR/config/gjarvis-boss.env.example" 0600 <<'EOF_ENV'
# Copy to gjarvis-boss.env only if Hermes/GJarvis needs extra non-secret settings.
# Keep real secrets out of shell history, chat, screenshots, and git.
GJARVIS_DEFAULT_REPO=wangrenzhu-ola/GJarvis
GJARVIS_BOSS_PROFILE=~/.hermes-gjarvis-boss
# Non-secret HKTMemory/enterprise knowledge defaults. Keep provider credentials out of this file.
HKT_MEMORY_PROVIDER=hktmemory
HKT_MEMORY_READ_ONLY=1
HKT_MEMORY_WRITE_ENABLED=0
# Do not place Feishu app secrets here unless Hermes documentation explicitly asks for it.
# Prefer: HERMES_HOME=~/.hermes-gjarvis-boss hermes gateway setup
EOF_ENV

  write_file "$PROFILE_DIR/config/profile.yaml" 0600 <<EOF_YAML
# GJarvis Boss profile scaffold. Keep credentials in Hermes-managed secure files.
profile: gjarvis-boss
repository: $DEFAULT_REPO
role: boss-mac-demand-intake
hermes_home: $PROFILE_DIR
model:
  default: $DEFAULT_MODEL
safety:
  isolated_from_infra_profile: true
  print_secrets: false
  github_writes_default: false
skills:
  manifest: config/boss-skill-pack.manifest.yaml
  policy: config/boss-skill-policy.yaml
  default_policy: allowlist
  allowed_tiers:
    - A
  blocked_categories:
    - credentials
    - deploy
    - engineering-write
    - remote-execution
    - red-team
feishu:
  setup: hermes-native-gateway-setup
  qr_reimplemented_here: false
enterprise_knowledge:
  provider: hktmemory
  access: read-only
  read_only: true
  write_enabled: false
  credentials_in_profile: false
gjarvis:
  default_repo: $DEFAULT_REPO
  issue_creation: dry-run-unless-explicit
EOF_YAML

  write_file "$PROFILE_DIR/launchd/$LABEL.plist" 0644 <<EOF_PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string>
    <string>-lc</string>
    <string>export HERMES_HOME='$PROFILE_DIR'; export GJARVIS_DEFAULT_REPO='$DEFAULT_REPO'; export PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'; exec hermes gateway start</string>
  </array>
  <key>WorkingDirectory</key>
  <string>$PROFILE_DIR</string>
  <key>StandardOutPath</key>
  <string>$PROFILE_DIR/logs/hermes-gateway.out.log</string>
  <key>StandardErrorPath</key>
  <string>$PROFILE_DIR/logs/hermes-gateway.err.log</string>
  <key>RunAtLoad</key>
  <false/>
  <key>KeepAlive</key>
  <false/>
  <key>EnvironmentVariables</key>
  <dict>
    <key>HERMES_HOME</key>
    <string>$PROFILE_DIR</string>
    <key>GJARVIS_DEFAULT_REPO</key>
    <string>$DEFAULT_REPO</string>
  </dict>
</dict>
</plist>
EOF_PLIST
}

sync_boss_skill_pack() {
  sync_static_file \
    "$BOSS_PACK_MANIFEST_SRC" \
    "$PROFILE_DIR/config/boss-skill-pack.manifest.yaml" \
    0644

  write_file "$PROFILE_DIR/config/boss-skill-policy.yaml" 0600 <<'EOF_POLICY'
# Local Boss profile skill policy generated by scripts/install-boss-mac.sh.
# This file is intentionally non-secret and safe to inspect.
schema_version: 1
profile: gjarvis-boss
source_manifest: config/boss-skill-pack.manifest.yaml
default_policy: allowlist
allowed_tiers:
  - A
allowed_skill_ids:
  - strategic-review
  - executive-report
  - knowledge-synthesis
  - app-review
blocked_categories:
  - credentials
  - deploy
  - engineering-write
  - remote-execution
  - red-team
blocked_capabilities:
  - unrestricted_terminal
  - arbitrary_shell
  - local_command_execution
  - remote_command_execution
  - ssh
  - credential_read
  - credential_write
  - token_management
  - secret_rotation
  - password_reset
  - repository_write
  - code_write
  - dependency_install
  - database_migration
safety:
  copy_secrets_from_existing_profiles: false
  print_secrets_to_logs: false
  unrestricted_terminal_default: false
  credential_operations_default: false
  deployment_operations_default: false
  remote_execution_default: false
EOF_POLICY
}

install_launchd() {
  local src="$PROFILE_DIR/launchd/$LABEL.plist"
  local dst="$LOGIN_HOME/Library/LaunchAgents/$LABEL.plist"
  if [[ ! -f "$src" && "$DRY_RUN" -ne 1 ]]; then
    fail "missing launchd template: $src"
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "would install launchd plist $src -> $dst"
  else
    mkdir -p "$LOGIN_HOME/Library/LaunchAgents"
    install -m 0644 "$src" "$dst"
    log "installed launchd plist: $dst"
  fi

  if [[ "$LOAD_LAUNCHD" -eq 1 ]]; then
    run launchctl bootout "gui/$(id -u)" "$dst" >/dev/null 2>&1 || true
    run launchctl bootstrap "gui/$(id -u)" "$dst"
    run launchctl kickstart -k "gui/$(id -u)/$LABEL"
    log "requested launchd bootstrap/kickstart for $LABEL"
  else
    log "not loading launchd by default. To load: launchctl bootstrap gui/\$(id -u) '$dst'"
  fi
}

diagnose_launchd() {
  cat <<EOF_DIAG
Launchd diagnostics (safe; does not print secrets):
  launchctl print "gui/\$(id -u)/$LABEL"
  tail -n 80 "$PROFILE_DIR/logs/hermes-gateway.out.log"
  tail -n 80 "$PROFILE_DIR/logs/hermes-gateway.err.log"
  HERMES_HOME="$PROFILE_DIR" hermes gateway status
EOF_DIAG
  if [[ "$DRY_RUN" -ne 1 && "$(uname -s)" == "Darwin" ]]; then
    launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null || warn "launchd label not currently loaded: $LABEL"
  fi
}

setup_feishu() {
  if ! have hermes; then
    fail "Hermes CLI not found. Install Hermes Agent, then run: HERMES_HOME='$PROFILE_DIR' hermes gateway setup"
  fi

  cat <<EOF_SETUP
Starting Hermes native gateway setup with isolated HERMES_HOME:
  HERMES_HOME="$PROFILE_DIR" hermes gateway setup

Follow Hermes prompts to complete Feishu/Lark QR login/binding.
This installer will not capture, echo, or store secrets directly.
EOF_SETUP

  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "would run Hermes native gateway setup"
    return 0
  fi

  if HERMES_HOME="$PROFILE_DIR" hermes gateway setup; then
    log "Hermes gateway setup completed"
  else
    warn "'hermes gateway setup' failed; trying 'hermes setup' fallback"
    HERMES_HOME="$PROFILE_DIR" hermes setup
  fi
}

print_next_steps() {
  cat <<EOF_NEXT

GJarvis Boss Mac profile scaffold is ready.

Profile:
  $PROFILE_DIR

Feishu QR/binding (delegated to Hermes native setup):
  export HERMES_HOME="$PROFILE_DIR"
  hermes gateway setup

Launchd template:
  $PROFILE_DIR/launchd/$LABEL.plist

Boss Skill Pack policy:
  $PROFILE_DIR/config/boss-skill-pack.manifest.yaml
  $PROFILE_DIR/config/boss-skill-policy.yaml

Install/diagnose launchd later:
  scripts/install-boss-mac.sh --install-launchd
  scripts/install-boss-mac.sh --diagnose-launchd
  scripts/gjarvis-doctor.sh

Safety notes:
  - Infra profile ~/.hermes was not used or modified.
  - No Feishu/GitHub/model secrets were printed by this installer.
  - Boss Skill Pack defaults to an A-tier allowlist and blocks high-risk skills.
  - GitHub writes remain dry-run unless explicitly enabled in GJarvis commands.
EOF_NEXT
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --profile-dir) PROFILE_DIR="${2:?--profile-dir requires PATH}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    --force) FORCE=1; shift ;;
    --install-launchd) INSTALL_LAUNCHD=1; shift ;;
    --load-launchd) LOAD_LAUNCHD=1; INSTALL_LAUNCHD=1; shift ;;
    --diagnose-launchd) DIAGNOSE_LAUNCHD=1; shift ;;
    --setup-feishu) SETUP_FEISHU=1; shift ;;
    --skip-deps) SKIP_DEPS=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) fail "unknown option: $1" ;;
  esac
done

case "$PROFILE_DIR" in
  "$LOGIN_HOME/.hermes"|"$LOGIN_HOME/.hermes/"*|"$HOME/.hermes"|"$HOME/.hermes/"*) fail "refusing to use Infra Hermes profile path: $PROFILE_DIR" ;;
esac

check_deps
ensure_profile_dirs
write_scaffold
sync_boss_skill_pack

if [[ "$INSTALL_LAUNCHD" -eq 1 ]]; then
  install_launchd
fi
if [[ "$DIAGNOSE_LAUNCHD" -eq 1 ]]; then
  diagnose_launchd
fi
if [[ "$SETUP_FEISHU" -eq 1 ]]; then
  setup_feishu
fi

print_next_steps
