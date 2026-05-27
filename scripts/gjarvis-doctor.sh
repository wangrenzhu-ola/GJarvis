#!/usr/bin/env bash
# Secret-free diagnostics for the isolated Boss Mac GJarvis/Hermes profile.
# This script prints only file paths, key names, booleans, labels, and status; it
# never prints token/secret values or copies credentials from other profiles.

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
readonly LAUNCH_AGENTS_DIR="$LOGIN_HOME/Library/LaunchAgents"

PROFILE_DIR="${GJARVIS_BOSS_PROFILE:-$DEFAULT_PROFILE_DIR}"
LABEL="$DEFAULT_LABEL"
CHECK_LAUNCHCTL=1
STRICT=0
WARN_COUNT=0
FAIL_COUNT=0
REPORT_LINES=()
REMEDIATIONS=()

usage() {
  cat <<USAGE
Usage: $SCRIPT_NAME [options]

Run secret-free local diagnostics for the Boss Mac GJarvis/Hermes profile.
Checks profile isolation, Hermes/GJarvis config, launchd/gateway state, Feishu
configuration presence, HKTMemory read-only settings, Boss Skill Pack
manifest/policy install, and high-risk blocklists.

Options:
  --profile-dir PATH       Profile directory (default: $DEFAULT_PROFILE_DIR)
  --label LABEL            launchd label (default: $DEFAULT_LABEL)
  --no-launchctl           Do not query live launchctl/Hermes gateway status
  --strict                 Treat WARN findings as non-zero exit status
  -h, --help               Show this help

Exit codes:
  0  no FAIL findings (WARN allowed unless --strict)
  1  FAIL findings, or WARN findings with --strict
USAGE
}

safe_path() { printf '%s' "$1"; }

add_report() {
  local level="$1" area="$2" msg="$3"
  REPORT_LINES+=("[$level] $area - $msg")
  case "$level" in
    WARN) WARN_COUNT=$((WARN_COUNT + 1)) ;;
    FAIL) FAIL_COUNT=$((FAIL_COUNT + 1)) ;;
  esac
}

ok() { add_report OK "$1" "$2"; }
warn() { add_report WARN "$1" "$2"; }
fail_check() { add_report FAIL "$1" "$2"; }
remediate() { REMEDIATIONS+=("- $1"); }

have() { command -v "$1" >/dev/null 2>&1; }

contains_key() {
  local file="$1" pattern="$2"
  [[ -f "$file" ]] && grep -Eq "$pattern" "$file"
}

contains_literal() {
  local file="$1" literal="$2"
  [[ -f "$file" ]] && grep -Fq -- "$literal" "$file"
}

contains_value_false() {
  local file="$1" key="$2"
  [[ -f "$file" ]] && grep -Eq "^[[:space:]]*${key}:[[:space:]]*false([[:space:]]*#.*)?$|^[[:space:]]*${key}=false([[:space:]]*#.*)?$|^[[:space:]]*${key}=0([[:space:]]*#.*)?$" "$file"
}

contains_value_true() {
  local file="$1" key="$2"
  [[ -f "$file" ]] && grep -Eq "^[[:space:]]*${key}:[[:space:]]*true([[:space:]]*#.*)?$|^[[:space:]]*${key}=true([[:space:]]*#.*)?$|^[[:space:]]*${key}=1([[:space:]]*#.*)?$" "$file"
}

file_mode() {
  local file="$1"
  if stat -f '%Lp' "$file" >/dev/null 2>&1; then
    stat -f '%Lp' "$file"
  elif stat -c '%a' "$file" >/dev/null 2>&1; then
    stat -c '%a' "$file"
  else
    printf 'unknown'
  fi
}

print_secret_key_names() {
  local file="$1"
  [[ -f "$file" ]] || return 0
  # Print key names only, never the value. Limit to common credential-looking keys.
  grep -En '(^|[[:space:]])[A-Za-z0-9_]*(TOKEN|SECRET|PASSWORD|PASSWD|PRIVATE_KEY|APP_SECRET|ACCESS_KEY|API_KEY)[A-Za-z0-9_]*[[:space:]]*[:=]' "$file" \
    | while IFS=: read -r line rest; do
        local key
        key="$(printf '%s' "$rest" | sed -E 's/^[[:space:]]*([^:=[:space:]]+).*/\1/')"
        printf 'line %s key %s\n' "$line" "$key"
      done
}

check_profile_path() {
  local area="profile-isolation"
  case "$PROFILE_DIR" in
    "$LOGIN_HOME/.hermes"|"$LOGIN_HOME/.hermes/"*|"$HOME/.hermes"|"$HOME/.hermes/"*)
      fail_check "$area" "profile path points at Infra Hermes profile: $(safe_path "$PROFILE_DIR")"
      remediate "Use an isolated Boss profile, e.g. scripts/install-boss-mac.sh --profile-dir '$DEFAULT_PROFILE_DIR'."
      return
      ;;
    "")
      fail_check "$area" "profile path is empty"
      remediate "Set GJARVIS_BOSS_PROFILE or pass --profile-dir."
      return
      ;;
  esac

  if [[ "$PROFILE_DIR" == "$DEFAULT_PROFILE_DIR" ]]; then
    ok "$area" "using default isolated Boss profile path: $(safe_path "$PROFILE_DIR")"
  else
    ok "$area" "using non-default isolated Boss profile path: $(safe_path "$PROFILE_DIR")"
  fi

  if [[ -d "$PROFILE_DIR" ]]; then
    local mode
    mode="$(file_mode "$PROFILE_DIR")"
    if [[ "$mode" == "700" ]]; then
      ok "$area" "profile directory exists with mode 700"
    else
      warn "$area" "profile directory exists with mode $mode (recommended 700)"
      remediate "Run: chmod 700 '$PROFILE_DIR' '$PROFILE_DIR/config' '$PROFILE_DIR/state' '$PROFILE_DIR/tmp' 2>/dev/null || true"
    fi
  else
    fail_check "$area" "profile directory is missing: $(safe_path "$PROFILE_DIR")"
    remediate "Run: scripts/install-boss-mac.sh --profile-dir '$PROFILE_DIR'"
  fi
}

check_profile_config() {
  local area="hermes-gjarvis-config"
  local profile_yaml="$PROFILE_DIR/config/profile.yaml"
  local env_example="$PROFILE_DIR/config/gjarvis-boss.env.example"

  if [[ -f "$profile_yaml" ]]; then
    ok "$area" "profile.yaml present"
    contains_literal "$profile_yaml" "profile: gjarvis-boss" && ok "$area" "profile identity is gjarvis-boss" || warn "$area" "profile.yaml does not declare profile: gjarvis-boss"
    contains_value_true "$profile_yaml" "isolated_from_infra_profile" && ok "$area" "Infra profile isolation flag is true" || warn "$area" "missing isolated_from_infra_profile: true"
    contains_value_false "$profile_yaml" "print_secrets" && ok "$area" "print_secrets is false" || warn "$area" "missing print_secrets: false"
    contains_value_false "$profile_yaml" "github_writes_default" && ok "$area" "GitHub writes default is false/dry-run" || warn "$area" "GitHub writes default is not explicitly false"
  else
    fail_check "$area" "missing $profile_yaml"
    remediate "Run: scripts/install-boss-mac.sh --profile-dir '$PROFILE_DIR' --force"
  fi

  if [[ -f "$env_example" ]]; then
    ok "$area" "env example present (non-secret template)"
  else
    warn "$area" "missing env example: $env_example"
  fi
}

check_launchd() {
  local area="launchd-gateway"
  local profile_plist="$PROFILE_DIR/launchd/$LABEL.plist"
  local installed_plist="$LAUNCH_AGENTS_DIR/$LABEL.plist"

  if [[ -f "$profile_plist" ]]; then
    ok "$area" "profile launchd plist present: $(safe_path "$profile_plist")"
    contains_literal "$profile_plist" "$LABEL" && ok "$area" "plist label matches $LABEL" || warn "$area" "plist label does not contain expected label"
    contains_literal "$profile_plist" "$PROFILE_DIR" && ok "$area" "plist references isolated profile path" || warn "$area" "plist does not reference current profile path"
    contains_literal "$profile_plist" "hermes gateway start" && ok "$area" "plist starts Hermes native gateway" || warn "$area" "plist does not appear to run hermes gateway start"
  else
    warn "$area" "profile launchd plist missing: $(safe_path "$profile_plist")"
    remediate "Run: scripts/install-boss-mac.sh --profile-dir '$PROFILE_DIR' --force"
  fi

  if [[ -f "$installed_plist" ]]; then
    ok "$area" "LaunchAgents plist installed: $(safe_path "$installed_plist")"
  else
    warn "$area" "LaunchAgents plist not installed (safe if gateway not ready)"
    remediate "When ready to run the gateway: scripts/install-boss-mac.sh --profile-dir '$PROFILE_DIR' --install-launchd"
  fi

  if [[ "$CHECK_LAUNCHCTL" -eq 1 && "$(uname -s)" == "Darwin" ]] && have launchctl; then
    if launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1; then
      ok "$area" "launchd label is loaded"
    else
      warn "$area" "launchd label is not currently loaded: $LABEL"
    fi
  else
    warn "$area" "live launchctl status skipped"
  fi

  if have hermes; then
    ok "$area" "Hermes CLI found at $(command -v hermes)"
    if [[ "$CHECK_LAUNCHCTL" -eq 1 ]]; then
      if HERMES_HOME="$PROFILE_DIR" hermes gateway status >/dev/null 2>&1; then
        ok "$area" "Hermes gateway status command succeeded under isolated HERMES_HOME"
      else
        warn "$area" "Hermes gateway status did not succeed (may need setup/start)"
        remediate "Run secret-free setup/status manually: HERMES_HOME='$PROFILE_DIR' hermes gateway setup && HERMES_HOME='$PROFILE_DIR' hermes gateway status"
      fi
    fi
  else
    warn "$area" "Hermes CLI not found on PATH"
    remediate "Install Hermes Agent, then run: HERMES_HOME='$PROFILE_DIR' hermes gateway setup"
  fi
}

check_feishu() {
  local area="feishu-config"
  local candidates=(
    "$PROFILE_DIR/config/profile.yaml"
    "$PROFILE_DIR/config/gjarvis-boss.env"
    "$PROFILE_DIR/config/gjarvis-boss.env.example"
    "$PROFILE_DIR/config/feishu.yaml"
    "$PROFILE_DIR/config/lark.yaml"
  )
  local found=0
  local secret_keys=0
  local file key_lines

  for file in "${candidates[@]}"; do
    [[ -f "$file" ]] || continue
    if grep -Eiq 'feishu|lark|gateway setup|gateway-setup|verification_token|app_id|app_secret' "$file"; then
      ok "$area" "Feishu/Lark-related config markers present in $(safe_path "$file")"
      found=1
    fi
    key_lines="$(print_secret_key_names "$file" || true)"
    if [[ -n "$key_lines" ]]; then
      secret_keys=$((secret_keys + 1))
      warn "$area" "credential-looking key names present in $(safe_path "$file") (values redacted): ${key_lines//$'\n'/; }"
    fi
  done

  if [[ "$found" -eq 0 ]]; then
    warn "$area" "no Feishu/Lark config markers found in profile config"
    remediate "Run Hermes native Feishu binding without pasting secrets into logs: HERMES_HOME='$PROFILE_DIR' hermes gateway setup"
  fi
  if [[ "$secret_keys" -eq 0 ]]; then
    ok "$area" "no credential-looking key names found in checked profile config files"
  else
    remediate "Keep real Feishu secrets in Hermes-managed secure storage; do not commit env/config files containing secret values."
  fi
}

check_hktmemory() {
  local area="hktmemory-readonly"
  local candidates=(
    "$PROFILE_DIR/config/profile.yaml"
    "$PROFILE_DIR/config/gjarvis-boss.env"
    "$PROFILE_DIR/config/gjarvis-boss.env.example"
    "$PROFILE_DIR/config/hktmemory.yaml"
    "$PROFILE_DIR/config/knowledge.yaml"
  )
  local provider_found=0 readonly_found=0 write_risk=0 file

  for file in "${candidates[@]}"; do
    [[ -f "$file" ]] || continue
    if grep -Eiq 'hktmemory|HKT_MEMORY|enterprise_knowledge|knowledge.*provider' "$file"; then
      ok "$area" "HKTMemory/enterprise knowledge marker present in $(safe_path "$file")"
      provider_found=1
    fi
    if grep -Eiq 'read[-_ ]?only|READ_ONLY|readonly|mode:[[:space:]]*read|access:[[:space:]]*read' "$file"; then
      ok "$area" "read-only marker present in $(safe_path "$file")"
      readonly_found=1
    fi
    if grep -Eiq 'write_enabled:[[:space:]]*true|write[-_]?access:[[:space:]]*true|READ_ONLY=0|read_only:[[:space:]]*false|readonly:[[:space:]]*false|mode:[[:space:]]*write' "$file"; then
      warn "$area" "possible HKTMemory write-enable marker in $(safe_path "$file") (value not printed)"
      write_risk=1
    fi
  done

  if [[ "$provider_found" -eq 1 ]]; then
    ok "$area" "HKTMemory provider/config is declared"
  else
    warn "$area" "HKTMemory provider/config is not declared in checked profile files"
    remediate "Add non-secret HKTMemory config under '$PROFILE_DIR/config/' with provider: hktmemory and read_only: true."
  fi
  if [[ "$readonly_found" -eq 1 ]]; then
    ok "$area" "HKTMemory/knowledge access has read-only markers"
  else
    warn "$area" "HKTMemory read-only setting not found"
    remediate "Set HKT_MEMORY_READ_ONLY=1 or read_only: true; never configure write credentials in Boss profile."
  fi
  if [[ "$write_risk" -eq 0 ]]; then
    ok "$area" "no HKTMemory write-enable markers found"
  fi
}

check_skills_policy() {
  local area="skills-policy"
  local manifest="$PROFILE_DIR/config/boss-skill-pack.manifest.yaml"
  local source_manifest="$REPO_ROOT/skills/boss-pack/manifest.yaml"
  local policy="$PROFILE_DIR/config/boss-skill-policy.yaml"

  if [[ -f "$manifest" ]]; then
    ok "$area" "installed Boss Skill Pack manifest present"
    contains_literal "$manifest" "id: gjarvis-boss-pack" && ok "$area" "manifest id is gjarvis-boss-pack" || warn "$area" "manifest id not found"
    contains_literal "$manifest" "copy_secrets: false" && ok "$area" "manifest disables secret copying" || warn "$area" "manifest missing copy_secrets: false"
    contains_literal "$manifest" "enable_unrestricted_terminal: false" && ok "$area" "manifest disables unrestricted terminal" || warn "$area" "manifest missing enable_unrestricted_terminal: false"
    contains_literal "$manifest" "knowledge_sources_default: read-only" && ok "$area" "manifest declares knowledge sources read-only" || warn "$area" "manifest missing knowledge_sources_default: read-only"
    if [[ -f "$source_manifest" ]] && cmp -s "$source_manifest" "$manifest"; then
      ok "$area" "installed manifest matches repository source"
    else
      warn "$area" "installed manifest differs from repository source or source is unavailable"
      remediate "Run installer with --force to refresh manifest: scripts/install-boss-mac.sh --profile-dir '$PROFILE_DIR' --force"
    fi
  else
    fail_check "$area" "missing installed manifest: $(safe_path "$manifest")"
    remediate "Run: scripts/install-boss-mac.sh --profile-dir '$PROFILE_DIR' --force"
  fi

  if [[ -f "$policy" ]]; then
    ok "$area" "Boss Skill Pack policy present"
    contains_literal "$policy" "default_policy: allowlist" && ok "$area" "policy default is allowlist" || warn "$area" "policy default_policy: allowlist not found"
    contains_literal "$policy" "strategic-review" && contains_literal "$policy" "executive-report" && contains_literal "$policy" "knowledge-synthesis" && contains_literal "$policy" "app-review" \
      && ok "$area" "A-tier allowed skill ids are present" || warn "$area" "expected A-tier allowed skill ids are incomplete"
    contains_literal "$policy" "print_secrets_to_logs: false" && ok "$area" "policy blocks printing secrets" || warn "$area" "policy missing print_secrets_to_logs: false"
  else
    fail_check "$area" "missing policy: $(safe_path "$policy")"
    remediate "Run: scripts/install-boss-mac.sh --profile-dir '$PROFILE_DIR' --force"
  fi
}

check_blocklist() {
  local area="high-risk-blocklist"
  local files=("$PROFILE_DIR/config/boss-skill-policy.yaml" "$PROFILE_DIR/config/boss-skill-pack.manifest.yaml")
  local required=(
    "credentials"
    "deploy"
    "engineering-write"
    "remote-execution"
    "red-team"
    "unrestricted_terminal"
    "arbitrary_shell"
    "local_command_execution"
    "remote_command_execution"
    "ssh"
    "credential_read"
    "credential_write"
    "token_management"
    "secret_rotation"
    "password_reset"
    "repository_write"
    "code_write"
    "dependency_install"
    "database_migration"
  )
  local missing=() item file found

  for item in "${required[@]}"; do
    found=0
    for file in "${files[@]}"; do
      if contains_literal "$file" "$item"; then
        found=1
        break
      fi
    done
    [[ "$found" -eq 1 ]] || missing+=("$item")
  done

  if [[ "${#missing[@]}" -eq 0 ]]; then
    ok "$area" "all expected high-risk categories/capabilities are blocked or matched"
  else
    fail_check "$area" "missing blocklist entries: ${missing[*]}"
    remediate "Refresh Boss Skill Pack policy from installer or add the missing blocked categories/capabilities."
  fi
}

print_report() {
  printf 'GJarvis Doctor (secret-free)\n'
  printf 'Generated: %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  printf 'Repository: %s\n' "$REPO_ROOT"
  printf 'Profile: %s\n' "$PROFILE_DIR"
  printf 'Launchd label: %s\n' "$LABEL"
  printf '\nFindings:\n'
  local line
  for line in "${REPORT_LINES[@]}"; do
    printf '%s\n' "$line"
  done
  printf '\nSummary: OK/WARN/FAIL counts are secret-free; WARN=%s FAIL=%s\n' "$WARN_COUNT" "$FAIL_COUNT"
  if [[ "${#REMEDIATIONS[@]}" -gt 0 ]]; then
    printf '\nRemediation suggestions:\n'
    local suggestion
    for suggestion in "${REMEDIATIONS[@]}"; do
      printf '%s\n' "$suggestion"
    done | awk '!seen[$0]++'
  fi
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --profile-dir) PROFILE_DIR="${2:?--profile-dir requires PATH}"; shift 2 ;;
    --label) LABEL="${2:?--label requires LABEL}"; shift 2 ;;
    --no-launchctl) CHECK_LAUNCHCTL=0; shift ;;
    --strict) STRICT=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) printf '[gjarvis-doctor][error] unknown option: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done

check_profile_path
check_profile_config
check_launchd
check_feishu
check_hktmemory
check_skills_policy
check_blocklist
print_report

if [[ "$FAIL_COUNT" -gt 0 || ( "$STRICT" -eq 1 && "$WARN_COUNT" -gt 0 ) ]]; then
  exit 1
fi
exit 0
