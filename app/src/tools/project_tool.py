"""
Agentic project creation tool.

Flow:
  1. User sends: "create a React project called MyApp with routing and auth"
  2. Model returns a JSON plan — a list of steps (create_folder / create_file)
  3. This module executes each step in order
  4. After each step, result is returned to caller
  5. User sees a step-by-step log of what was created

The model is prompted to return ONLY valid JSON — no prose, no markdown.
This structured output approach is more reliable than asking the model to
embed file creation instructions inside a free-text response.

30B+ models produce significantly better project plans (more complete,
better file organisation, better boilerplate content).
14B models work well for simple to medium projects.
See HARDWARE.md for guidance.
"""

import json
import re
from src.models import get_chat_model
from src.tools.file_tool import execute_action

PROJECT_PLAN_PROMPT = """You are an expert software architect.
The user wants to create a project. Output ONLY a valid JSON array of steps.
No explanation. No markdown. No prose. Only the JSON array.

Each step must be one of:
  {{"type": "create_folder", "path": "relative/path"}}
  {{"type": "create_file",   "path": "relative/path/file.ext", "content": "file content here"}}

All paths are relative to the project root folder.
The first step must create the root project folder.
Include realistic starter content in files (not just empty placeholders).
Order steps so folders are always created before the files inside them.

User request: {request}
Project name: {project_name}

Respond with ONLY the JSON array:"""


def extract_json_array(text: str) -> list:
    """
    Extracts a JSON array from model output.
    Models sometimes wrap JSON in markdown code fences — this strips them.
    """
    # Remove markdown code fences if present
    text = re.sub(r"```(?:json)?", "", text).strip()
    text = text.strip("`").strip()

    # Find the JSON array
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1:
        raise ValueError("No JSON array found in model output")

    return json.loads(text[start:end + 1])


def create_project(request: str, project_name: str) -> dict:
    """
    Asks the model to plan a project, then executes each step.
    Returns a full log of what happened at each step.
    """
    model = get_chat_model()

    prompt = PROJECT_PLAN_PROMPT.format(
        request=request,
        project_name=project_name,
    )

    print(f"[project_tool] Planning project: {project_name}")
    result = model.create_chat_completion(
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,       # low temperature for structured output
        max_tokens=4096,
    )

    raw_output = result["choices"][0]["message"]["content"]
    print(f"[project_tool] Model output length: {len(raw_output)} chars")

    try:
        steps = extract_json_array(raw_output)
    except (ValueError, json.JSONDecodeError) as e:
        return {
            "status": "error",
            "error": f"Model did not return valid JSON: {e}",
            "raw_output": raw_output[:500],
        }

    log = []
    success_count = 0
    error_count = 0

    for i, step in enumerate(steps):
        print(f"[project_tool] Step {i+1}/{len(steps)}: {step.get('type')} {step.get('path')}")
        result = execute_action(step)
        log.append({
            "step": i + 1,
            "action": step.get("type"),
            "path": step.get("path"),
            "result": result["status"],
            "error": result.get("error"),
        })
        if result["status"] == "ok":
            success_count += 1
        else:
            error_count += 1

    return {
        "status": "done",
        "project_name": project_name,
        "steps_total": len(steps),
        "steps_ok": success_count,
        "steps_failed": error_count,
        "log": log,
        "workspace_path": f"workspace/{project_name}",
        "message": (
            f"Project '{project_name}' created with {success_count} items. "
            f"Find it in the workspace/ folder in your project."
        ),
    }
