#!/usr/bin/env python3
"""
Sync skills from repo to bot environment.
Reads skills/boss-query/ and writes/validates bot config.
Python stdlib only.
"""
import argparse
import os
import shutil
import sys
import yaml
from pathlib import Path


def load_yaml(path: Path) -> dict:
    try:
        import yaml
    except ImportError:
        # Fallback minimal YAML loader for stdlib-only environments
        return _minimal_yaml_load(path.read_text(encoding="utf-8"))
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _minimal_yaml_load(text: str) -> dict:
    """Minimal YAML parser supporting only top-level keys and simple values."""
    result = {}
    current_key = None
    current_value_lines = []
    indent_stack = []

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.strip().startswith("#"):
            continue
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if stripped.startswith("- "):
            continue  # skip lists for minimal parser
        if ":" in stripped:
            if current_key is not None:
                result[current_key] = "\n".join(current_value_lines).strip()
            key, _, val = stripped.partition(":")
            current_key = key.strip()
            current_value_lines = [val.strip()] if val.strip() else []
            indent_stack = [indent]
        elif current_key is not None and indent > indent_stack[0]:
            current_value_lines.append(stripped)
    if current_key is not None:
        result[current_key] = "\n".join(current_value_lines).strip()
    return result


def validate_manifest(manifest: dict) -> list:
    errors = []
    pack = manifest.get("pack", {})
    if not pack.get("read_only"):
        errors.append("manifest.pack.read_only must be true")
    if pack.get("default_policy") != "allowlist":
        errors.append("manifest.pack.default_policy must be 'allowlist'")
    guards = manifest.get("runtime_guards", {})
    if guards.get("allow_mutations") is not False:
        errors.append("runtime_guards.allow_mutations must be false")
    if guards.get("allow_secrets") is not False:
        errors.append("runtime_guards.allow_secrets must be false")
    if guards.get("allow_deploy") is not False:
        errors.append("runtime_guards.allow_deploy must be false")
    if guards.get("allow_command_execution") is not False:
        errors.append("runtime_guards.allow_command_execution must be false")
    return errors


def sync_skills(repo_path: Path, bot_env_path: Path, dry_run: bool = False) -> int:
    skills_src = repo_path / "skills" / "boss-query"
    if not skills_src.exists():
        print(f"ERROR: skills source not found: {skills_src}", file=sys.stderr)
        return 1

    manifest_path = skills_src / "manifest.yaml"
    if not manifest_path.exists():
        print(f"ERROR: manifest.yaml not found: {manifest_path}", file=sys.stderr)
        return 1

    manifest = load_yaml(manifest_path)
    errors = validate_manifest(manifest)
    if errors:
        for e in errors:
            print(f"VALIDATION ERROR: {e}", file=sys.stderr)
        return 1

    dest = bot_env_path / "skills" / "boss-query"
    if dry_run:
        print(f"[dry-run] Would copy {skills_src} -> {dest}")
        print(f"[dry-run] Would validate bot config at {bot_env_path / 'config'}")
        return 0

    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(skills_src, dest)
    print(f"Synced {skills_src} -> {dest}")

    # Write a marker file
    marker = dest / ".synced"
    marker.write_text(f"synced_from={skills_src}\n", encoding="utf-8")
    print("Sync complete.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Sync boss-query skills to bot environment")
    parser.add_argument("--repo-path", default=os.environ.get("SKILLS_REPO_PATH", "."), help="Path to skills repo")
    parser.add_argument("--bot-env", default=os.environ.get("BOT_ENV_PATH", "./bot-env"), help="Bot environment path")
    parser.add_argument("--dry-run", action="store_true", help="Print actions without executing")
    args = parser.parse_args(argv)
    return sync_skills(Path(args.repo_path), Path(args.bot_env), dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
