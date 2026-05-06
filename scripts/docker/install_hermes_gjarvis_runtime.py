#!/usr/bin/env python3
"""Install the GJarvis Feishu acceptance runtime as a clean Hermes Docker env.

Required foundation enforced by this installer:
- Hermes Agent Docker image
- Kimi K2.6 provider configuration
- HKTMemory provider plugin + package + enterprise-memory mount
- GStack skills installed into the isolated HERMES_HOME

The script intentionally does not print secrets. It can preserve secrets from a
previous data dir while still resetting the clean runtime directory.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable

try:
    import yaml
except ImportError as exc:  # pragma: no cover
    raise SystemExit("PyYAML is required: python3 -m pip install pyyaml") from exc

DEFAULT_DATA_DIR = "~/.hermes-gjarvis-docker"
DEFAULT_CONTAINER = "gjarvis-feishu-kimi"
DEFAULT_BASE_IMAGE = "hermes-agent:gjarvis-kimi"
DEFAULT_RUNTIME_IMAGE = "hermes-agent:gjarvis-kimi-hkt"
DEFAULT_MODEL = "kimi-k2.6"
DEFAULT_PROVIDER = "kimi-coding"
DEFAULT_KIMI_BASE_URL = "https://api.kimi.com/coding"
DEFAULT_NAMESPACE = "ai_infra_enterprise_knowledge"
DEFAULT_BOT_NAME = "Infra工程大脑"
DEFAULT_CACHE_DIR = "~/.cache/gjarvis-runtime"
DEFAULT_HERMES_AGENT_URL = "https://github.com/NousResearch/hermes-agent.git"
DEFAULT_GSTACK_URL = "https://github.com/garrytan/gstack.git"
DEFAULT_HKT_PROVIDER_URL = "git@github.com:wangrenzhu-ola/hktmemory-provider-hermes.git"

SECRET_KEYS = {
    "KIMI_API_KEY",
    "FEISHU_APP_ID",
    "FEISHU_APP_SECRET",
    "FEISHU_VERIFICATION_TOKEN",
    "FEISHU_ENCRYPT_KEY",
    "HKT_MEMORY_API_KEY",
    "HKT_MEMORY_BASE_URL",
    "HKT_MEMORY_MODEL",
}
REQUIRED_KEYS = [
    "KIMI_API_KEY",
    "FEISHU_APP_ID",
    "FEISHU_APP_SECRET",
    "HKT_MEMORY_API_KEY",
    "HKT_MEMORY_BASE_URL",
    "HKT_MEMORY_MODEL",
]


def expand(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()


def run(cmd: list[str], *, check: bool = True, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    printable = " ".join(shlex.quote(x) for x in cmd)
    print(f"$ {printable}")
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.stdout:
        print(proc.stdout.rstrip())
    if check and proc.returncode != 0:
        raise SystemExit(f"command failed ({proc.returncode}): {printable}")
    return proc


def parse_env(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    for raw in path.read_text(errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        data[key.strip()] = value
    return data


def quote_env_value(value: str) -> str:
    if value == "":
        return ""
    if any(ch.isspace() for ch in value) or any(ch in value for ch in ['"', "'", "#"]):
        return '"' + value.replace('"', '\\"') + '"'
    return value


def write_env(path: Path, env: dict[str, str]) -> None:
    lines = [f"{key}={quote_env_value(value)}" for key, value in env.items()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n")
    os.chmod(path, 0o600)


def load_feishu_credentials(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    doc = json.loads(path.read_text())
    # Hermes onboarding result shape varies by version. Support common forms.
    candidates = [doc, doc.get("result") or {}, doc.get("credentials") or {}, doc.get("result_safe") or {}]
    out: dict[str, str] = {}
    mapping = {
        "app_id": "FEISHU_APP_ID",
        "app_secret": "FEISHU_APP_SECRET",
        "verification_token": "FEISHU_VERIFICATION_TOKEN",
        "encrypt_key": "FEISHU_ENCRYPT_KEY",
        "domain": "FEISHU_DOMAIN",
    }
    for candidate in candidates:
        for src, dst in mapping.items():
            if candidate.get(src) and not out.get(dst):
                out[dst] = str(candidate[src])
    return out


def ensure_repo(path: Path, url: str, *, branch: str = "main", bootstrap: bool = False) -> Path:
    if (path / ".git").is_dir():
        run(["git", "fetch", "--depth", "1", "origin", branch], cwd=path)
        run(["git", "checkout", branch], cwd=path)
        run(["git", "reset", "--hard", f"origin/{branch}"], cwd=path)
        return path
    if not bootstrap:
        raise SystemExit(f"missing repo {path}; pass --bootstrap-missing or --new-machine")
    path.parent.mkdir(parents=True, exist_ok=True)
    run(["git", "clone", "--single-branch", "--depth", "1", "--branch", branch, url, str(path)])
    return path


def ensure_gstack_skills(gstack_repo: Path, *, bootstrap: bool = False) -> Path:
    skills = gstack_repo / ".hermes" / "skills"
    if list(skills.glob("gstack*/SKILL.md")):
        return skills
    if not bootstrap:
        raise SystemExit(f"missing generated gstack skills: {skills}; pass --bootstrap-missing or --new-machine")
    if shutil.which("bun"):
        run(["bun", "install", "--frozen-lockfile"], cwd=gstack_repo)
        run(["bun", "run", "gen:skill-docs", "--host", "hermes"], cwd=gstack_repo)
    else:
        # Use Docker so a fresh machine only needs Docker + git for gstack doc generation.
        run([
            "docker", "run", "--rm",
            "-v", f"{gstack_repo}:/work",
            "-w", "/work",
            "oven/bun:1",
            "bash", "-lc",
            "bun install --frozen-lockfile && bun run gen:skill-docs --host hermes",
        ])
    if not list(skills.glob("gstack*/SKILL.md")):
        raise SystemExit("gstack skill generation did not produce gstack*/SKILL.md")
    return skills


def image_exists(image: str) -> bool:
    proc = subprocess.run(["docker", "image", "inspect", image], text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc.returncode == 0


def ensure_base_image(base_image: str, hermes_agent_dir: Path | None) -> None:
    if image_exists(base_image):
        print(f"base image exists: {base_image}")
        return
    if not hermes_agent_dir or not (hermes_agent_dir / "Dockerfile").exists():
        raise SystemExit(f"missing base image {base_image}; pass --hermes-agent-dir to build it")
    run(["docker", "build", "-t", base_image, str(hermes_agent_dir)])


def build_runtime_image(runtime_image: str, base_image: str, provider_dir: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="gjarvis-hkt-build-") as td:
        build_dir = Path(td)
        shutil.copytree(provider_dir, build_dir / "hktmemory-provider-hermes", ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
        (build_dir / "Dockerfile").write_text(
            f"FROM {base_image}\n"
            "COPY hktmemory-provider-hermes /opt/hktmemory-provider-hermes\n"
            "RUN uv pip install --python /opt/hermes/.venv/bin/python /opt/hktmemory-provider-hermes\n"
        )
        run(["docker", "build", "-t", runtime_image, str(build_dir)])


def copy_gstack_skills(source: Path, dest_root: Path) -> int:
    if not source.is_dir():
        raise SystemExit(f"missing generated gstack skills: {source}")
    skills_dir = dest_root / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    for child in source.iterdir():
        dest = skills_dir / child.name
        if child.is_dir():
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(child, dest, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        elif child.is_file():
            shutil.copy2(child, dest)
    count = sum(1 for _ in skills_dir.glob("gstack*/SKILL.md"))
    if count < 5:
        raise SystemExit(f"gstack skills install suspicious: only {count} gstack SKILL.md files")
    return count


def resolve_hkt_plugin_dir(hkt_plugin_dir: Path, hkt_provider_dir: Path) -> Path:
    if (hkt_plugin_dir / "__init__.py").exists():
        return hkt_plugin_dir
    packaged = hkt_provider_dir / "src" / "hktmemory_provider_hermes" / "hermes_plugin" / "hktmemory"
    if (packaged / "__init__.py").exists():
        return packaged
    raise SystemExit(f"missing HKTMemory Hermes plugin; checked {hkt_plugin_dir} and {packaged}")


def copy_hkt_plugin(source: Path, dest_root: Path) -> None:
    if not (source / "__init__.py").exists():
        raise SystemExit(f"missing HKTMemory Hermes plugin __init__.py: {source}")
    dest = dest_root / "plugins" / "hktmemory"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))


def write_config(data_dir: Path, args: argparse.Namespace) -> None:
    cfg_path = data_dir / "config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text()) if cfg_path.exists() else {}
    if not isinstance(cfg, dict):
        cfg = {}
    cfg["model"] = {
        "default": args.model,
        "provider": args.provider,
        "base_url": args.kimi_base_url,
        "context_length": args.context_length,
    }
    cfg["fallback_providers"] = []
    cfg["memory"] = {
        "enabled": True,
        "provider": "hktmemory",
        "user_profile_enabled": False,
    }
    cfg.setdefault("gateway", {})
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))


def write_soul(data_dir: Path, bot_name: str) -> None:
    (data_dir / "SOUL.md").write_text(
        f"# {bot_name} / GJarvis\n\n"
        "你是 GJarvis，一个运行在 Hermes Agent 上的 AI Infra 需求入口智能体。\n"
        "必须使用 HKTMemory enterprise memory 做企业知识召回，使用 GStack skills 做 founder/CEO/工程/安全视角评估。\n"
        "默认输出应面向 GitHub Issue 草稿、GCW handoff、验收标准和风险拆解。\n"
        "模型运行在 Kimi K2.6；不要依赖 Codex fallback。\n",
        encoding="utf-8",
    )


def collect_env(args: argparse.Namespace, preserved_env: dict[str, str]) -> dict[str, str]:
    env: dict[str, str] = {}
    env.update(parse_env(expand(args.source_env)))
    env.update(preserved_env)  # previous runtime wins for Feishu app created by QR onboarding
    if args.feishu_credentials:
        env.update(load_feishu_credentials(expand(args.feishu_credentials)))

    clean = {k: env[k] for k in SECRET_KEYS if env.get(k)}
    clean.update(
        {
            "FEISHU_DOMAIN": env.get("FEISHU_DOMAIN") or "feishu",
            "FEISHU_CONNECTION_MODE": "websocket",
            "FEISHU_ALLOW_ALL_USERS": env.get("FEISHU_ALLOW_ALL_USERS") or "true",
            "FEISHU_ALLOWED_USERS": env.get("FEISHU_ALLOWED_USERS") or "",
            "FEISHU_GROUP_POLICY": env.get("FEISHU_GROUP_POLICY") or "open",
            "FEISHU_HOME_CHANNEL": env.get("FEISHU_HOME_CHANNEL") or "",
            "FEISHU_HOME_CHANNEL_NAME": env.get("FEISHU_HOME_CHANNEL_NAME") or args.bot_name,
            "HERMES_INFERENCE_PROVIDER": args.provider,
            "HERMES_INFERENCE_MODEL": args.model,
            "HERMES_HKTMEMORY_DIR": "/opt/hktmemory",
            "HERMES_HKTMEMORY_NAMESPACE": args.hkt_namespace,
            "HERMES_HKTMEMORY_READ_ONLY": "1",
        }
    )
    missing = [key for key in REQUIRED_KEYS if not clean.get(key)]
    if missing and not args.allow_missing_secrets:
        raise SystemExit("missing required secret/config keys: " + ", ".join(missing))
    if missing:
        print("missing secrets/config keys; run hermes setup next: " + ", ".join(missing))
    return clean


def start_container(args: argparse.Namespace, data_dir: Path, enterprise_memory_dir: Path) -> None:
    run(["docker", "rm", "-f", args.container], check=False)
    run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            args.container,
            "--restart",
            "unless-stopped",
            "-v",
            f"{data_dir}:/opt/data",
            "-v",
            f"{enterprise_memory_dir}:/opt/hktmemory:ro",
            args.runtime_image,
            "gateway",
            "run",
            "--replace",
        ]
    )


def wait_for_gateway(args: argparse.Namespace, attempts: int = 12, delay_seconds: float = 5.0) -> None:
    """Wait for the gateway PID file/status to appear after first-start skill sync."""
    import time

    last = ""
    for _ in range(attempts):
        proc = run(
            ["docker", "exec", args.container, "/opt/hermes/.venv/bin/hermes", "gateway", "status"],
            check=False,
        )
        last = proc.stdout or ""
        if proc.returncode == 0 and "Gateway is running" in last:
            return
        time.sleep(delay_seconds)
    raise SystemExit("gateway did not become ready after install; last status:\n" + last)


def verify(args: argparse.Namespace, data_dir: Path) -> None:
    print("\nVerification:")
    run(["docker", "ps", "--filter", f"name={args.container}", "--format", "{{.Names}} {{.Status}} {{.Image}}"])
    provider_check = (
        "set -a; . /opt/data/.env; set +a; "
        "/opt/hermes/.venv/bin/python - <<'PY'\n"
        "import importlib.util, os, sqlite3\n"
        "from plugins.memory import load_memory_provider\n"
        "print('hktmemory_provider_hermes', bool(importlib.util.find_spec('hktmemory_provider_hermes')))\n"
        "print('hkt_plugin', os.path.exists('/opt/data/plugins/hktmemory/__init__.py'))\n"
        "print('hkt_dir', os.getenv('HERMES_HKTMEMORY_DIR'))\n"
        "print('hkt_namespace', os.getenv('HERMES_HKTMEMORY_NAMESPACE'))\n"
        "for k in ['KIMI_API_KEY','FEISHU_APP_SECRET','HKT_MEMORY_API_KEY','HKT_MEMORY_BASE_URL','HKT_MEMORY_MODEL']:\n"
        "    print(k, 'SET' if os.getenv(k) else 'unset')\n"
        "con=sqlite3.connect('/opt/hktmemory/vector_store.db'); print('vectors', con.execute('select count(*) from vectors').fetchone()[0]); con.close()\n"
        "p=load_memory_provider('hktmemory'); print('provider_loaded', bool(p)); print('provider_available', p.is_available() if p else None)\n"
        "PY"
    )
    run(["docker", "exec", args.container, "/bin/bash", "-lc", provider_check])
    wait_for_gateway(args)

    gstack_count = sum(1 for _ in (data_dir / "skills").glob("gstack*/SKILL.md"))
    total_skills = sum(1 for _ in (data_dir / "skills").rglob("SKILL.md"))
    print(f"skills_total={total_skills} gstack_skills={gstack_count}")
    if gstack_count < 5:
        raise SystemExit("verification failed: gstack skills missing")


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR)
    parser.add_argument("--container", default=DEFAULT_CONTAINER)
    parser.add_argument("--base-image", default=DEFAULT_BASE_IMAGE)
    parser.add_argument("--runtime-image", default=DEFAULT_RUNTIME_IMAGE)
    parser.add_argument("--hermes-agent-dir", default="~/work/hermes-agent")
    parser.add_argument("--gstack-skills", default="~/gstack/.hermes/skills")
    parser.add_argument("--hkt-provider-dir", default="~/work/hktmemory-provider-hermes")
    parser.add_argument("--hkt-plugin-dir", default="~/.hermes/plugins/hktmemory")
    parser.add_argument("--enterprise-memory-dir", default="~/work/AI-Infra/enterprise-knowledge-memory")
    parser.add_argument("--source-env", default="~/.hermes/.env")
    parser.add_argument("--feishu-credentials", default="/tmp/gjarvis-feishu-credentials.full.json")
    parser.add_argument("--provider", default=DEFAULT_PROVIDER)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--kimi-base-url", default=DEFAULT_KIMI_BASE_URL)
    parser.add_argument("--context-length", type=int, default=200000)
    parser.add_argument("--hkt-namespace", default=DEFAULT_NAMESPACE)
    parser.add_argument("--bot-name", default=DEFAULT_BOT_NAME)
    parser.add_argument("--cache-dir", default=DEFAULT_CACHE_DIR)
    parser.add_argument("--hermes-agent-url", default=DEFAULT_HERMES_AGENT_URL)
    parser.add_argument("--gstack-url", default=DEFAULT_GSTACK_URL)
    parser.add_argument("--hkt-provider-url", default=DEFAULT_HKT_PROVIDER_URL)
    parser.add_argument("--bootstrap-missing", action="store_true", help="clone/generate missing Hermes, gstack, and HKTMemory provider sources")
    parser.add_argument("--new-machine", action="store_true", help="bootstrap missing sources and allow secrets to be filled later by hermes setup")
    parser.add_argument("--allow-missing-secrets", action="store_true", help="build foundation even when API/bot secrets are not configured yet")
    parser.add_argument("--run-setup", action="store_true", help="after building, run interactive `hermes setup` inside the image")
    parser.add_argument("--reset-data", action="store_true", help="remove the existing data dir after preserving its .env secrets")
    parser.add_argument("--no-start", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.new_machine:
        args.bootstrap_missing = True
        args.allow_missing_secrets = True
        args.no_start = True

    data_dir = expand(args.data_dir)
    cache_dir = expand(args.cache_dir)
    hermes_agent_dir = expand(args.hermes_agent_dir)
    gstack_skills = expand(args.gstack_skills)
    hkt_provider_dir = expand(args.hkt_provider_dir)
    hkt_plugin_dir = expand(args.hkt_plugin_dir)
    enterprise_memory_dir = expand(args.enterprise_memory_dir)

    if args.bootstrap_missing:
        if not (hermes_agent_dir / "Dockerfile").exists():
            hermes_agent_dir = cache_dir / "hermes-agent"
        if not (hkt_provider_dir / "pyproject.toml").exists():
            hkt_provider_dir = cache_dir / "hktmemory-provider-hermes"
        if not gstack_skills.is_dir():
            gstack_repo = cache_dir / "gstack"
        else:
            gstack_repo = gstack_skills.parent.parent
        ensure_repo(hermes_agent_dir, args.hermes_agent_url, bootstrap=True)
        ensure_repo(hkt_provider_dir, args.hkt_provider_url, bootstrap=True)
        ensure_repo(gstack_repo, args.gstack_url, bootstrap=True)
        gstack_skills = ensure_gstack_skills(gstack_repo, bootstrap=True)
        hkt_plugin_dir = resolve_hkt_plugin_dir(hkt_plugin_dir, hkt_provider_dir)

    preserved = parse_env(data_dir / ".env")
    if args.reset_data and data_dir.exists():
        shutil.rmtree(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    env = collect_env(args, preserved)
    write_env(data_dir / ".env", env)
    write_config(data_dir, args)
    write_soul(data_dir, args.bot_name)
    gstack_count = copy_gstack_skills(gstack_skills, data_dir)
    copy_hkt_plugin(hkt_plugin_dir, data_dir)

    if not (enterprise_memory_dir / "vector_store.db").exists():
        if args.allow_missing_secrets:
            enterprise_memory_dir.mkdir(parents=True, exist_ok=True)
            print(f"enterprise vector DB not found yet: {enterprise_memory_dir / 'vector_store.db'}; hermes setup/provider ingest can populate it later")
        else:
            raise SystemExit(f"missing enterprise vector DB: {enterprise_memory_dir / 'vector_store.db'}")

    ensure_base_image(args.base_image, hermes_agent_dir)
    build_runtime_image(args.runtime_image, args.base_image, hkt_provider_dir)

    if not args.no_start:
        start_container(args, data_dir, enterprise_memory_dir)
        verify(args, data_dir)

    print("\nInstalled GJarvis Hermes runtime")
    print(f"data_dir={data_dir}")
    print(f"container={args.container}")
    print(f"image={args.runtime_image}")
    print(f"model={args.provider}/{args.model}")
    print(f"memory_provider=hktmemory namespace={args.hkt_namespace}")
    print(f"gstack_skills={gstack_count}")
    print("secrets=preserved/masked")
    print("\nNext-step setup command for a new machine:")
    print(f"docker run --rm -it -v {data_dir}:/opt/data {args.runtime_image} setup")
    print("After setup/secrets are complete, start with:")
    print(f"python3 scripts/docker/install_hermes_gjarvis_runtime.py")
    if args.run_setup:
        run(["docker", "run", "--rm", "-it", "-v", f"{data_dir}:/opt/data", args.runtime_image, "setup"], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
