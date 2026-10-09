---
name: review
description: Review the current git diff against the rules in AGENTS.md and list problems grouped by severity. Use when asked to review changes, check a diff, or look over work before committing.
---

# Review the current diff

Check uncommitted and branch changes against `AGENTS.md` and report problems by severity.
This is read-only: do not edit files unless the user asks for fixes afterwards.

## 1. Gather the diff

```bash
git status --short
git diff HEAD                 # staged + unstaged vs last commit
git diff master...HEAD        # commits on this branch, if not on master
```

If the user named a commit range or files, review that instead. Ignore `.idea/` changes
unless they are the only change. If there is nothing to review, say so and stop.

## 2. Read the rules

Read `AGENTS.md` in full. For each changed file, read enough of the surrounding file to
judge it in context; a diff hunk alone is not enough.

## 3. Check

Go through every changed hunk. Things specific to this repo to look for:

- Paths written to disk that do not go through `file_tool.safe_resolve` (workspace escape).
- `os.environ` read outside `config.py`; new setting missing from `.env.example`.
- A model or Chroma client created at import time instead of a lazy `get_*()`; anything that
  breaks the chat/vision swap so two large models could be resident.
- Tool functions raising instead of returning `{"status": "error", ...}`.
- New dependency missing from `app/requirements.txt` or `.devcontainer/Dockerfile.devcontainer`,
  or test-only deps added to `app/requirements.txt`.
- A change to one of `Dockerfile.{nvidia,amd,cpu}` or `docker-compose.*.yml` that the other
  backends also need.
- Committed secrets, `.env`, `*.gguf`, or files under the mounted data directories.
- Hard-coded `/app/...` paths duplicated instead of reusing an existing constant.
- Plus ordinary bugs: wrong logic, unhandled `None`, broken imports, mismatched request models.

Also flag where the code violates a convention in `AGENTS.md`, quoting the rule.

## 4. Report

Group findings by severity, most severe first. Omit empty groups.

- **Critical**: security holes, data loss, crashes on a normal request, a broken build.
- **High**: wrong behaviour, AGENTS.md rule broken in a way that will cause bugs.
- **Medium**: missing tests, missing `.env.example` / requirements entries, cross-backend drift.
- **Low**: style and naming mismatches with the surrounding code, comments.

Each finding is one line plus a short explanation if needed:

```
- app/src/main.py:42: /issue writes to a hard-coded path instead of ISSUES_FILE from ingest.py.
```

Only report problems you checked against the actual code. End with a one-line verdict:
ready to commit, or what must be fixed first.
