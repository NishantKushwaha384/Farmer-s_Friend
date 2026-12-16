"""Run Kheti Sathi evaluation cases and compare Gemini vs Ollama results."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai.types import Content, Part


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
CASES_PATH = PROJECT_ROOT / "evals" / "cases.json"
RESULTS_DIR = PROJECT_ROOT / "evals" / "results"


def _extract_text(event: Any) -> str:
    """Extract visible text from an ADK event."""
    content = getattr(event, "content", None)
    if content is None:
        return ""
    return "".join(
        getattr(part, "text", "")
        for part in getattr(content, "parts", [])
        if getattr(part, "text", None)
    )


def _extract_tool_calls(event: Any) -> list[str]:
    """Extract function-call names from an ADK event."""
    content = getattr(event, "content", None)
    if content is None:
        return []
    calls: list[str] = []
    for part in getattr(content, "parts", []):
        function_call = getattr(part, "function_call", None)
        if function_call is not None:
            name = getattr(function_call, "name", None)
            if name:
                calls.append(name)
    return calls


async def run_case(
    runner: Runner,
    session_id: str,
    case: dict[str, Any],
) -> dict[str, Any]:
    """Run one case and return its evaluation metrics."""
    started = time.perf_counter()
    response_parts: list[str] = []
    tool_calls: list[str] = []
    error: str | None = None

    try:
        async for event in runner.run_async(
            user_id="eval",
            session_id=session_id,
            new_message=Content(role="user", parts=[Part(text=case["input"])]),
        ):
            response_parts.append(_extract_text(event))
            tool_calls.extend(_extract_tool_calls(event))
    except Exception as error_object:
        error = f"{type(error_object).__name__}: {error_object}"

    response = "\n".join(part for part in response_parts if part).strip()
    lowered = response.lower()
    contains = case.get("expect_contains")
    not_contains = case.get("expect_not_contains")

    passed = error is None
    if passed and contains:
        passed = contains.lower() in lowered
    if passed and not_contains:
        passed = not_contains.lower() not in lowered

    expected_tool = case.get("expect_tool")
    if passed and expected_tool:
        passed = expected_tool in tool_calls

    return {
        "input": case["input"],
        "response": response,
        "tool_calls": list(dict.fromkeys(tool_calls)),
        "expected_tool": expected_tool,
        "contains": contains,
        "not_contains": not_contains,
        "passed": passed,
        "response_time_seconds": round(time.perf_counter() - started, 4),
        "error": error,
    }


async def run_evaluations(model: str) -> dict[str, Any]:
    """Run all eval cases with the selected model mode."""
    os.environ["MODEL_MODE"] = model
    os.environ["USE_MOCKS"] = "true"

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    from kheti_sathi.agent import root_agent

    session_service = InMemorySessionService()
    runner = Runner(
        app_name=f"kheti-sathi-eval-{model}",
        agent=root_agent,
        session_service=session_service,
    )
    session_id = f"eval-{model}-{uuid.uuid4().hex}"
    session_service.create_session_sync(
        app_name=runner.app_name,
        user_id="eval",
        session_id=session_id,
    )

    results = []
    for case in cases:
        results.append(await run_case(runner, session_id, case))

    passed = sum(1 for result in results if result["passed"])
    return {
        "model": model,
        "pass_rate": round(passed / len(results), 4),
        "passed": passed,
        "total": len(results),
        "average_response_time_seconds": round(
            sum(result["response_time_seconds"] for result in results) / len(results),
            4,
        ),
        "results": results,
    }


def _classify_failure(result: dict[str, Any]) -> str:
    """Classify a failed case for reporting."""
    expected = result.get("expected_tool")
    calls = result.get("tool_calls", [])
    if expected and expected not in calls:
        if calls:
            return "tool routing"
        return "missing tool call"
    return "text mismatch"


def compare_results() -> None:
    """Print a side-by-side table and failed-case causes."""
    outputs: dict[str, dict[str, Any]] = {}
    for model in ("gemini", "ollama"):
        path = RESULTS_DIR / f"{model}.json"
        if not path.exists():
            print(f"Missing result: {path}")
            return
        outputs[model] = json.loads(path.read_text(encoding="utf-8"))

    print(f"{'Metric':<28}{'Gemini':<20}{'Ollama':<20}")
    print("-" * 68)
    for metric, key in (
        ("Pass rate", "pass_rate"),
        ("Passed / total", "passed"),
        ("Average response time", "average_response_time_seconds"),
    ):
        gemini = outputs["gemini"][key]
        ollama = outputs["ollama"][key]
        if key == "pass_rate":
            gemini = f"{gemini:.1%}"
            ollama = f"{ollama:.1%}"
        elif key == "average_response_time_seconds":
            gemini = f"{gemini:.3f}s"
            ollama = f"{ollama:.3f}s"
        else:
            total = outputs["gemini"]["total"]
            gemini = f"{gemini}/{total}"
            ollama = f"{ollama}/{outputs['ollama']['total']}"
        print(f"{metric:<28}{gemini:<20}{ollama:<20}")

    for model in ("gemini", "ollama"):
        print(f"\n{model} failed cases:")
        failed = [
            result
            for result in outputs[model]["results"]
            if not result["passed"]
        ]
        if not failed:
            print("  None")
        for result in failed:
            safe_input = result["input"].encode("ascii", "backslashreplace").decode("ascii")
            print(f"  - {_classify_failure(result)}: {safe_input}")


def main() -> None:
    """Parse arguments and either run evaluations or compare saved results."""
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--model", choices=["gemini", "ollama"])
    group.add_argument("--compare", action="store_true")
    arguments = parser.parse_args()

    if arguments.compare:
        compare_results()
        return

    output = asyncio.run(run_evaluations(arguments.model))
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    result_path = RESULTS_DIR / f"{arguments.model}.json"
    result_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({
        "model": arguments.model,
        "pass_rate": output["pass_rate"],
        "passed": output["passed"],
        "total": output["total"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
