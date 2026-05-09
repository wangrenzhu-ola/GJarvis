# boss-query SKILL.md

Read-only executive query skill pack for Boss David.
Delivers table-first, ≤3 sentences, ≤500 chars answers.
No mutations, no secrets, no deployment.

## Skills

| Skill | Purpose | Constraints |
|---|---|---|
| epic-status-reporting | Epic progress, risk, ETA | Read-only; no state change |
| demand-pool | Open/closed demand inventory | Read-only; no create/update |
| ai-infra-reporting | Infra health, cost, capacity | Read-only; no deploy/restart |
| kanban-orchestrator | Board view, WIP, blockers | Read-only mode; no move/edit |

## Output Rules

- Table-first formatting for any list or comparison.
- ≤3 sentences prose per answer.
- ≤500 characters total per response.
- No commands, no credentials, no file writes.

## Guard Summary

```yaml
read_only: true
allow_mutations: false
allow_secrets: false
allow_deploy: false
max_response_chars: 500
max_sentences: 3
format_preference: table-first
```
