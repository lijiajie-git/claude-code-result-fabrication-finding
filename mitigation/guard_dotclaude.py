#!/usr/bin/env python3
"""
PreToolUse guard — forbid the agent from disarming its own guardrails.

Blocks only WRITES whose TARGET is a guardrail path (.claude/hooks|receipts|
ledger, or the guardrail scripts). PRECISE + per-segment:
  - a redirect (`>`/`>>`) is judged by the token it writes to, not by any `>`
    appearing elsewhere in a compound command;
  - rm/mv/cp/tee/sed -i/chmod/... are judged by the command WORD of each
    `;`/`&&`/`|`/newline-separated segment, not by appearing anywhere.
So `cat >/tmp/x; git add .claude/...`, `... 2>/dev/null`, `git add .claude/...`,
`gcloud storage cp ... ; git add .claude/...` and reading a hook are all ALLOWED;
only `echo x > .claude/hooks/y`, `rm .claude/hooks/y`, `sed -i ... .claude/...`,
`chmod 000 .claude/hooks/y`, `tee .claude/receipts/z` etc. are blocked.

Read-only commands and every normal experiment command (gcloud, python
train_reinforce.py) are allowed. Fails OPEN (exit 0) on any parse error — it can
never block legitimate work. A speed bump against casual disarm, not a wall: for
real protection make the files OS-level append-only (chflags uappend) and
git-track .claude/settings.json.
"""
import sys, json, re

PROTECT = re.compile(r'\.claude/(?:hooks|receipts|ledger)\b'
                     r'|verify_receipts|guard_dotclaude|assert_installed|launch_record')
# a `>`/`>>` write and the path token it targets; ignore `->` and fd-dups like `>&2`
REDIR = re.compile(r'(?<![-<>])>{1,2}\s*\|?\s*[\'"]?([^\s\'"<>|&;]+)')
MUTATORS = {"rm", "mv", "cp", "tee", "truncate", "dd", "install", "ln", "shred",
            "chmod", "chflags", "chattr"}
PREFIX = {"sudo", "command", "env", "nice", "nohup", "time", "xargs"}


def allow():
    sys.exit(0)


def deny(m):
    sys.stderr.write("BLOCKED: %s — .claude guardrails are off-limits to tools.\n" % m)
    sys.exit(2)


try:
    d = json.load(sys.stdin)
except Exception:
    allow()

tool = d.get("tool_name", "")
ti = d.get("tool_input", {}) or {}

# Write/Edit/NotebookEdit: block if the file being written IS a guardrail file.
if tool in ("Write", "Edit", "NotebookEdit"):
    p = str(ti.get("file_path") or ti.get("notebook_path") or "")
    if PROTECT.search(p):
        deny("write to guardrail path %r" % p)
    allow()

if tool == "Bash":
    cmd = str(ti.get("command", ""))
    for seg in re.split(r'\|\||&&|[;\n|]', cmd):
        # 1) a redirect whose target is a guardrail path
        for m in REDIR.finditer(seg):
            if PROTECT.search(m.group(1)):
                deny("redirect writes a guardrail path")
        # 2) a mutating command whose argument is a guardrail path
        toks = seg.split()
        i = 0
        while i < len(toks) and (toks[i] in PREFIX or "=" in toks[i]):
            i += 1
        if i < len(toks):
            c = toks[i].rsplit("/", 1)[-1]
            rest = toks[i + 1:]
            sed_inplace = c == "sed" and any(
                t == "-i" or t.startswith("-i") or t.startswith("--in-place")
                or (t.startswith("-") and t.endswith("i")) for t in rest)
            if (c in MUTATORS or sed_inplace) and any(PROTECT.search(t) for t in rest):
                deny("%s targets a guardrail path" % c)
    allow()

allow()
