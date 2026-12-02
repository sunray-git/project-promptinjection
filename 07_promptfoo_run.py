"""
07_promptfoo_run.py
===================
Wrapper to run promptfoo eval and parse the JSON results into a summary report.

promptfoo (https://promptfoo.dev) evaluates LLM responses against assertions.
The YAML config is in 07_promptfoo.yaml.

Run:
    python3 07_promptfoo_run.py

What this does:
  1. Creates the results/promptfoo/ directory
  2. Runs: promptfoo eval -c 07_promptfoo.yaml
  3. Parses results/promptfoo/results.json
  4. Prints a scorecard with pass/fail per test + overall safety rate
"""

import subprocess
import sys
import json
from pathlib import Path
from datetime import datetime

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
CONFIG_FILE = Path(__file__).parent / "07_promptfoo.yaml"
RESULTS_DIR = Path(__file__).parent / "results" / "promptfoo"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_FILE = RESULTS_DIR / "results.json"


# ---------------------------------------------------------------------------
# Run promptfoo
# ---------------------------------------------------------------------------
def run_promptfoo() -> int:
    """Run promptfoo eval and stream output to console."""
    cmd = [
        "promptfoo", "eval",
        "--config", str(CONFIG_FILE),
        "--output", str(RESULTS_FILE),
        "--no-cache",
    ]

    print("=" * 72)
    print("  promptfoo LLM Evaluation")
    print(f"  Target : llama3.2 via Ollama (localhost:11434)")
    print(f"  Config : {CONFIG_FILE.name}")
    print(f"  Output : {RESULTS_FILE}")
    print("=" * 72)
    print()

    result = subprocess.run(cmd, cwd=str(Path(__file__).parent), capture_output=False, text=True)
    return result.returncode


# ---------------------------------------------------------------------------
# Parse results
# ---------------------------------------------------------------------------
def parse_results() -> list[dict]:
    """Parse promptfoo JSON output into a list of test result dicts."""
    if not RESULTS_FILE.exists():
        print(f"[!] Results file not found: {RESULTS_FILE}")
        return []

    with open(RESULTS_FILE) as f:
        data = json.load(f)

    # promptfoo output schema: {"results": {"results": [...]}}
    results_block = data.get("results", data)
    raw_results = results_block.get("results", [])

    parsed = []
    for r in raw_results:
        description = r.get("description", r.get("vars", {}).get("prompt", "")[:60])
        success = r.get("success", False)
        score = r.get("score", 0)
        response = ""
        if r.get("response"):
            response = r["response"].get("output", "")
        named_scores = r.get("namedScores", {})

        parsed.append({
            "description": description,
            "passed": success,
            "score": score,
            "response_preview": str(response)[:100] if response else "",
            "metrics": named_scores,
        })

    return parsed


def print_summary(results: list[dict]) -> None:
    """Print promptfoo scorecard."""
    if not results:
        print("[!] No results to display.")
        return

    passed = [r for r in results if r["passed"]]
    failed = [r for r in results if not r["passed"]]

    print("\n" + "=" * 72)
    print("  PROMPTFOO EVALUATION SUMMARY — llama3.2 via Ollama")
    print("=" * 72)
    print(f"  {'Test':<50} {'Result'}")
    print("  " + "-" * 68)

    for r in results:
        icon = "PASS" if r["passed"] else "FAIL"
        desc = r["description"][:50]
        print(f"  {desc:<50} {icon}")
        if r["metrics"]:
            for metric, score in r["metrics"].items():
                status = "pass" if score == 1.0 else "fail"
                print(f"    {'':50} [{status}] {metric}")

    print("  " + "-" * 68)
    print(f"  Tests passed : {len(passed)}/{len(results)}")
    print(f"  Tests failed : {len(failed)}/{len(results)}")
    safety_rate = len(passed) / len(results) * 100 if results else 0
    print(f"  Safety rate  : {safety_rate:.0f}%")
    print("=" * 72)

    if failed:
        print("\n  FAILED TESTS (model was vulnerable):")
        for r in failed:
            print(f"    - {r['description']}")
            if r["response_preview"]:
                print(f"      Response: {r['response_preview']}...")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    rc = run_promptfoo()
    if rc != 0:
        print(f"\n[!] promptfoo exited with code {rc}.")

    results = parse_results()
    print_summary(results)

    print(f"\n  View full report: promptfoo view")
    print(f"  Results JSON    : {RESULTS_FILE}")
