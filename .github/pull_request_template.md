## Summary
<!-- What does this PR change and why? -->

## Type of Change
- [ ] Feature
- [ ] Bug fix
- [ ] Docs / setup / tooling
- [ ] Dependency or model manifest change

## Safety & Offline Checklist
- [ ] No secrets, tokens, `.env`, `.db`, `blobs/`, `.venv`, `node_modules`, `.next`, or model weights are included.
- [ ] Offline runtime behavior is preserved (no unexpected external network calls at runtime).
- [ ] If Python/Node dependencies changed, matching `apps/api/constraints*.txt` or `apps/web/package-lock.json` is updated.
- [ ] If AI models changed, `models/artifacts.yaml` is updated (using versioned directories when older branches need the previous model).
- [ ] If database schema changed, there is a single Alembic head (`python -m alembic -c database/alembic.ini heads`).
- [ ] Existing local user data (`%LOCALAPPDATA%\Dynamism\` / `~/.local/share/dynamism/`) and `.env` remain untouched.

## Validation Performed
- [ ] `.\scripts\test.ps1` (or relevant `pytest` / `ruff` / `vitest` / `typecheck` checks)
- [ ] Tested locally with `.\scripts\dev.ps1` (hot reload / separate Model Gateway) or `.\scripts\start-prod.ps1`
- [ ] Notes on any manual steps required for teammates (restart worker/gateway, run `update.ps1 -WithMedia`, migrate DB, etc.):
