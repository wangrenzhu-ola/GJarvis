# GCW Handoff Guide

GJarvis prepares a demand Issue so GCW can execute it through a PMO-led workflow.

## Handoff Command

After the GitHub Issue is reviewed and created, run:

```text
/gcw <issue-url>
```

Example:

```text
/gcw https://github.com/wangrenzhu-ola/GJarvis/issues/123
```

## Issue Readiness Checklist

Before handoff, confirm the Issue contains:

- [ ] Original demand and business background
- [ ] MVP scope / in-scope work
- [ ] Acceptance criteria with checkboxes
- [ ] Non-goals / explicitly out-of-scope items
- [ ] Priority and source
- [ ] Labels such as `demand`, `gcw`, `mvp`, and `priority-*`

## What GJarvis Does Not Do in MVP

- It does not approve or prioritize work by itself.
- It does not call the GCW runtime directly.
- It does not replace the PMO review loop.
- It does not require GitHub network access for draft generation or tests.

## Suggested Return Path

Once GCW completes work, update the original Issue with:

1. Implementation summary
2. Validation output
3. Artifact links
4. Remaining blockers or follow-up Issues
