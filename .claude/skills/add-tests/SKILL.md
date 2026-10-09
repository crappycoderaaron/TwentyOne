---
name: add-tests
description: Write pytest tests for the code changed in the current diff and run them. Use when asked to add tests, cover a change with tests, or test new code.
---

# Add tests for changed code

Write tests for what changed, following the test convention in `AGENTS.md`, then run them
and report the result.

## 1. Find what changed

```bash
git diff HEAD --name-only -- app/src
git diff master...HEAD --name-only -- app/src    # if on a branch
```

If the user named files or functions, test those instead. Read each changed function in full
and list the behaviours worth testing: the normal path, edge cases, and error paths.

## 2. Set up the environment (first time only)

Read the Test section of `AGENTS.md`. If `.venv/bin/python` does not run, recreate the venv:

```bash
rm -rf .venv && python3 -m venv .venv
.venv/bin/pip install -r app/requirements.txt pytest httpx
```

If `app/tests/conftest.py` does not exist, create it. It must stub the heavy native
dependencies before any `src` module is imported:

```python
import sys
import types
from unittest.mock import MagicMock

llama_cpp = types.ModuleType("llama_cpp")
llama_cpp.Llama = MagicMock(name="Llama")
sys.modules.setdefault("llama_cpp", llama_cpp)

chromadb = types.ModuleType("chromadb")
chromadb.HttpClient = MagicMock(name="HttpClient")
sys.modules.setdefault("chromadb", chromadb)
```

Add shared fixtures there too, for example a `workspace` fixture that does
`monkeypatch.setattr("src.tools.file_tool.WORKSPACE_DIR", tmp_path)` and returns `tmp_path`.

## 3. Write the tests

- One file per source module: `app/tests/test_<module>.py` (e.g. `test_file_tool.py`,
  `test_ingest.py`). Add to an existing file rather than creating a second one.
- Never load a real model, contact Chroma, or touch `/app`, `/models` or the real `workspace/`.
  Monkeypatch the function where it is used: `src.main.get_chat_model`, `src.main.retrieve`,
  `src.ingest.embed_text`, `src.ingest.get_chroma`, and so on.
- For endpoints use `TestClient(src.main.app)`; fake the model with an object whose
  `create_chat_completion` returns `{"choices": [{"message": {"content": "..."}}]}`.
- For `safe_resolve` and anything writing files, include an escape attempt (`../x`, an
  absolute path) and assert it is rejected.
- Pure functions (`chunk_text`, `choose_role`, `build_prompt`, `extract_json_array`) get
  direct, table-style tests with `pytest.mark.parametrize`.
- Assert on behaviour and return values, not on implementation details like print output.

## 4. Run

```bash
cd app && ../.venv/bin/python -m pytest -q
```

If a test fails, work out whether the test or the code is wrong. Fix the test if the test is
wrong. If the code is wrong, do not change it silently: report the bug with the failing test
as evidence and ask before fixing.

## 5. Report

List the test files added or changed and which behaviours they cover, then paste the final
pytest summary line. State clearly if anything was skipped or still fails.
