# GJarvis MVP Architecture

GJarvis is a thin product-facing layer in front of GitHub Issues and GCW.

```text
User / IM / CLI
  -> DemandInput(text, source, priority, requester)
  -> parser.parse_demand()
  -> DemandCard
  -> renderer.render_issue_draft()
  -> GitHub Issue Markdown
  -> github_client.create_issue() [explicit, dry-run friendly]
  -> /gcw <issue-url>
  -> GCW PMO workflow
  -> implementation artifacts and status return
```

## Components

- `models.py`: dataclasses for `DemandCard` and `IssueDraft`.
- `parser.py`: deterministic MVP parser that turns natural language into structured fields.
- `renderer.py`: Markdown renderer for GitHub Issue bodies.
- `github_client.py`: safe wrapper around `gh issue create`.
- `cli.py`: user-facing commands for draft generation, issue creation, and GCW handoff.

## Design Principles

1. **Safe by default**: no network call unless the user explicitly passes repo and confirmation flags.
2. **Offline-testable**: parser, renderer, CLI smoke, and dry-run issue wrapper do not require GitHub credentials.
3. **Replaceable parser**: the heuristic parser can be replaced by a future Hermes/LLM backend without changing downstream issue rendering.
4. **GCW boundary clarity**: GJarvis does not execute GCW; it packages demand into a URL-bearing Issue that GCW can consume.
