# Canonical Repository and Boss Profile Targets

This project is canonically owned and delivered from:

- GitHub repository: `wangrenzhu-ola/GJarvis`
- Repository URL: `https://github.com/wangrenzhu-ola/GJarvis`
- Default branch: `main`
- Product/runtime name: `GJarvis`

## Historical naming note

Older local worktrees or discussions may refer to `GaleJarvis`. Treat that name as legacy only. New installer, documentation, issue references, and boss-facing commands must use `GJarvis` and `wangrenzhu-ola/GJarvis`.

## Boss Mac installer targets

The Boss Mac installer Epic uses these stable names:

- Boss Hermes profile name: `gjarvis-boss`
- Boss profile directory: `~/.hermes-gjarvis-boss`
- Installer path: `scripts/install-boss-mac.sh`
- Doctor path: `scripts/gjarvis-doctor.sh`
- Boss skill pack manifest: `skills/boss-pack/manifest.yaml`
- Boss install guide: `docs/boss-install.md`

## Safety baseline

- Do not reuse Infra's default `~/.hermes` runtime or credentials for the boss profile.
- Do not print tokens, API keys, app secrets, or private Git remotes in installer/doctor output.
- HKTMemory enterprise knowledge should be mounted/configured read-only for the boss profile.
- High-risk engineering, credential, deployment, remote execution, and red-team skills must be blocked by default unless a later reviewed story explicitly changes that policy.
