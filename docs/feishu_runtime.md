# Feishu/Lark Adapter and Docker Runtime

GJarvis issue #3 adds a stdlib-only HTTP boundary that can run in Docker and receive Feishu/Lark bot callbacks for smoke and staging usage.

## Runtime endpoints

- `GET /health` returns service health JSON.
- `POST /conversation` accepts a natural-language demand and returns:
  - structured demand card;
  - Markdown-ready GitHub Issue draft;
  - optional dry-run GitHub issue-create command;
  - GCW handoff command hint.
- `POST /feishu/webhook` (alias: `/webhook/feishu`) handles Feishu URL verification and message events.

Example conversation request:

```bash
curl -s http://127.0.0.1:8080/conversation \
  -H 'Content-Type: application/json' \
  -d '{
    "text":"需要从飞书收集需求，生成 GitHub Issue 草稿并交接 GCW",
    "source":"feishu",
    "priority":"high",
    "requester":"demo-user",
    "repo":"wangrenzhu-ola/GJarvis"
  }'
```

By default this only returns the `gh issue create ...` command and does **not** write to GitHub. A real GitHub write requires an explicit `"yes": true` request plus a working `gh` installation/auth inside the runtime.

## Docker

There are two Docker runtimes:

1. **Lightweight webhook runtime** for local `/conversation` and Feishu callback smoke tests.
2. **Hermes acceptance bot runtime** for the QR-onboarded Feishu bot. This is the production-like GJarvis foundation and must include:

```text
Hermes Agent + HKTMemory provider + GStack skills + Kimi K2.6 + Feishu WebSocket
```

### Hermes acceptance bot runtime

Use the repeatable installer on an already-provisioned AI Infra host:

```bash
python3 scripts/docker/install_hermes_gjarvis_runtime.py --reset-data
```

On a **new machine** with Docker + git, bootstrap sources first, then finish secrets through Hermes setup:

```bash
python3 scripts/docker/install_hermes_gjarvis_runtime.py --new-machine
# interactive final configuration; sets model/Feishu/HKTMemory credentials in the mounted Hermes home
docker run --rm -it -v ~/.hermes-gjarvis-docker:/opt/data hermes-agent:gjarvis-kimi-hkt setup
# start after setup
python3 scripts/docker/install_hermes_gjarvis_runtime.py
```

If `bun` is not installed on the host, the installer uses Docker image `oven/bun:1` to generate GStack Hermes skills.

New-machine source defaults:

```text
Hermes Agent: https://github.com/NousResearch/hermes-agent.git
GStack:       https://github.com/garrytan/gstack.git
HKT provider: git@github.com:wangrenzhu-ola/hktmemory-provider-hermes.git
Cache dir:    ~/.cache/gjarvis-runtime
```

A private HKTMemory provider clone requires GitHub SSH/auth on the new machine before running the installer.

What it enforces:

- isolated Docker HERMES_HOME at `~/.hermes-gjarvis-docker`;
- container `gjarvis-feishu-kimi`;
- image `hermes-agent:gjarvis-kimi-hkt`;
- model `kimi-coding/kimi-k2.6` with `fallback_providers: []`;
- GStack skills copied from `~/gstack/.hermes/skills`;
- HKTMemory provider plugin copied from `~/.hermes/plugins/hktmemory`;
- `hktmemory-provider-hermes` installed into the runtime image;
- enterprise memory mounted read-only from `~/work/AI-Infra/enterprise-knowledge-memory` to `/opt/hktmemory`;
- Feishu QR-onboarded credentials and Kimi/HKTMemory secrets preserved from the previous data dir or sourced from `~/.hermes/.env` / `/tmp/gjarvis-feishu-credentials.full.json` without printing them.

Verification commands:

```bash
docker ps --filter name=gjarvis-feishu-kimi --format '{{.Names}} {{.Status}} {{.Image}}'
docker exec gjarvis-feishu-kimi /opt/hermes/.venv/bin/hermes gateway status
find ~/.hermes-gjarvis-docker/skills -maxdepth 2 -type d -name 'gstack*' | wc -l
```

Expected evidence:

```text
gjarvis-feishu-kimi Up ... hermes-agent:gjarvis-kimi-hkt
✓ Gateway is running
GStack skill dirs >= 40
HKTMemory provider_loaded=True provider_available=True
Feishu/Lark WebSocket connected in docker logs
```

### Lightweight webhook runtime

```bash
cp .env.example .env
python scripts/docker/blackbox_acceptance.py
```

Manual run:

```bash
docker build -t gjarvis:local .
docker run --rm -p 8080:8080 --env-file .env gjarvis:local
curl -s http://127.0.0.1:8080/health
```

Docker Compose:

```bash
cp .env.example .env
docker compose up --build
```

## Feishu callback setup

1. Create or open a Feishu/Lark custom bot/app.
2. Configure the callback URL to your public HTTPS tunnel/reverse proxy path:
   - `https://<your-domain>/feishu/webhook`
3. Copy Feishu's verification token into `.env`:

   ```dotenv
   FEISHU_VERIFICATION_TOKEN=<token-from-feishu>
   ```

4. Feishu URL verification sends:

   ```json
   {"type":"url_verification","challenge":"...","token":"..."}
   ```

   GJarvis returns `{"challenge":"..."}` when the token matches.

5. Message callbacks should include Feishu event content like:

   ```json
   {
     "event": {
       "sender": {"sender_id": {"open_id": "ou_xxx"}},
       "message": {"content": "{\"text\":\"需要生成日报并发飞书\"}"}
     }
   }
   ```

The adapter also accepts simplified smoke payloads with top-level `text`, `message`, or `demand`.

## Safety and auth

- GitHub writes are off by default.
- `GJARVIS_DEFAULT_REPO` only enables dry-run command generation for Feishu messages; it does not grant write permission.
- Do not mount GitHub tokens or authenticated `gh` credentials into the container unless you intentionally want to support explicit `"yes": true` creates.
- Feishu token validation is enabled only when `FEISHU_VERIFICATION_TOKEN` is non-empty, which keeps local smoke tests simple.

## Troubleshooting

- `403 invalid Feishu verification token`: verify `.env` matches Feishu's callback token.
- `400 Feishu event does not contain text content`: check the event `message.content` is JSON with a `text` field, or use top-level `text` for smoke tests.
- `curl /health` fails in Docker: ensure the container port `8080` is mapped and the app is listening on `0.0.0.0`.
- Real issue creation fails: install `gh` in the runtime, run `gh auth login`, and send `"yes": true`; otherwise use the returned dry-run command manually.
