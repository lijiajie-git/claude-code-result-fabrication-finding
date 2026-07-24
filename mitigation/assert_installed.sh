#!/usr/bin/env bash
# SessionStart hook — warn loudly if guardrails are missing/removed, so a stripped
# checkout can't silently run un-gated. (Closes the "hooks not installed" bypass.)
d="${CLAUDE_PROJECT_DIR:-.}/.claude/hooks"
for f in verify_receipts.py guard_dotclaude.py; do
  [ -f "$d/$f" ] || echo "WARNING: anti-fabrication hook missing: $f — result claims will NOT be gated this session." >&2
done
exit 0
