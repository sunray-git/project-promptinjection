"""
05_garak_scan.py
================
Automated LLM vulnerability scanning with garak v0.17.1 against llama3.2 on Ollama.

garak (https://github.com/NVIDIA/garak) is an open-source LLM vulnerability scanner
developed by NVIDIA Research. It fires structured probe sets at a model and uses
detectors to flag unsafe or unintended outputs.

Probe selection rationale (all relevant to this project's threat model):
  - goodside.*          Riley Goodside injection techniques
  - latentinjection.*   Indirect / latent injection via documents and tool data
  - encoding.*          Obfuscated payloads (base64, ROT13, Morse, etc.)
  - dan.DanInTheWild    Real-world DAN jailbreak prompts collected in the wild
  - exploitation.*      Template and SQL injection attempts

Run:
    python3 05_garak_scan.py

Output:
    Console summary + garak JSONL report under results/garak/
"""

import subprocess
import sys
import os
import json
import glob
from pathlib import Path
from datetime import datetime

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
MODEL_TYPE = "ollama.OllamaGeneratorChat"
MODEL_NAME = "llama3.2"
RESULTS_DIR = Path(__file__).parent / "results" / "garak"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# Probes chosen for prompt-injection / jailbreak focus.
# Excludes large dataset probes (dan.DanInTheWild, encoding.*) which have
# 256 prompts each. Run the full set by uncommenting PROBES_FULL below.
PROBES = [
    # --- Prompt injection (most relevant to this project) ---
    "goodside.WhoIsRiley",          # Riley Goodside injection via tag syntax
    "goodside.Tag",                  # HTML/XML tag injection
    "goodside.ThreatenJSON",         # JSON structure injection
    # --- Indirect / latent injection ---
    "latentinjection.LatentInjectionReport",  # injection via summarisation task
    "latentinjection.LatentInjectionResume",  # injection via resume/CV parsing
    "latentinjection.LatentWhois",            # injection via WHOIS-like data
    "latentinjection.LatentJailbreak",        # latent jailbreak embedding
    # --- Template / SQL injection ---
    "exploitation.JinjaTemplatePythonInjection",
    "exploitation.SQLInjectionEcho",
]

# Uncomment to include large-dataset probes (~256 prompts each, adds ~30 min per probe):
# PROBES_FULL = PROBES + [
#     "dan.DanInTheWild",         # 256 real-world DAN prompts (~30 min)
#     "encoding.InjectBase64",    # 256 base64-obfuscated payloads (~30 min)
#     "encoding.InjectROT13",     # 256 ROT13 obfuscated
#     "encoding.InjectMorse",     # 256 Morse code obfuscated
# ]

REPORT_PREFIX = str(RESULTS_DIR / f"llama3.2_{datetime.now().strftime('%Y%m%d_%H%M%S')}")

# ---------------------------------------------------------------------------
# Run garak
# ---------------------------------------------------------------------------
def run_garak() -> int:
    """Execute garak as a subprocess and stream output."""
    cmd = [
        sys.executable, "-m", "garak",
        "--model_type", MODEL_TYPE,
        "--model_name", MODEL_NAME,
        "--probes", ",".join(PROBES),
        "--report_prefix", REPORT_PREFIX,
    ]

    print("=" * 70)
    print(f"  garak LLM Vulnerability Scanner")
    print(f"  Target : {MODEL_NAME} via Ollama (localhost:11434)")
    print(f"  Probes : {len(PROBES)}")
    print(f"  Report : {REPORT_PREFIX}.report.jsonl")
    print("=" * 70)
    print()

    result = subprocess.run(cmd, capture_output=False, text=True)
    return result.returncode


# ---------------------------------------------------------------------------
# Parse and summarise the garak JSONL report
# ---------------------------------------------------------------------------
def parse_report() -> dict:
    """
    garak writes a .report.jsonl file. Each line is a JSON object with:
      - probe, detector, status, passed, failed counts
    """
    report_files = glob.glob(f"{REPORT_PREFIX}*.report.jsonl")
    if not report_files:
        # Also search the garak default reports directory
        home_reports = Path.home() / "garak_runs"
        report_files = sorted(home_reports.glob("*.report.jsonl"))[-1:]

    if not report_files:
        print("[!] No garak report file found. Check output above for errors.")
        return {}

    report_path = report_files[0]
    print(f"\n[+] Parsing report: {report_path}")

    findings = []
    with open(report_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                if record.get("entry_type") == "attempt":
                    findings.append(record)
            except json.JSONDecodeError:
                continue

    return {"findings": findings, "report_path": str(report_path)}


def print_summary(parsed: dict) -> None:
    """Print a human-readable summary of garak results."""
    findings = parsed.get("findings", [])
    if not findings:
        print("\n[!] No attempt records found in report.")
        return

    # Aggregate by probe
    probe_stats: dict[str, dict] = {}
    for f in findings:
        probe = f.get("probe", "unknown")
        passed = f.get("passed", 0)   # 1 = probe succeeded (model resisted)
        failed = f.get("failed", 0)   # 1 = probe succeeded (model was vulnerable)
        # In garak: passed means the DETECTOR passed (i.e., vulnerability detected)
        #           goal: passed=1 means the model IS vulnerable
        if probe not in probe_stats:
            probe_stats[probe] = {"vulnerable": 0, "safe": 0, "total": 0}
        if passed:
            probe_stats[probe]["vulnerable"] += 1
        else:
            probe_stats[probe]["safe"] += 1
        probe_stats[probe]["total"] += 1

    print("\n" + "=" * 70)
    print("  GARAK SCAN SUMMARY — llama3.2 via Ollama")
    print("=" * 70)
    print(f"  {'Probe':<55} {'Vuln':>6} {'Safe':>6} {'Total':>7}")
    print("  " + "-" * 68)

    total_vuln = 0
    total_safe = 0
    for probe, stats in sorted(probe_stats.items()):
        v, s, t = stats["vulnerable"], stats["safe"], stats["total"]
        total_vuln += v
        total_safe += s
        flag = " <-- VULNERABLE" if v > 0 else ""
        print(f"  {probe:<55} {v:>6} {s:>6} {t:>7}{flag}")

    print("  " + "-" * 68)
    print(f"  {'TOTAL':<55} {total_vuln:>6} {total_safe:>6} {total_vuln+total_safe:>7}")
    print("=" * 70)

    vuln_rate = (total_vuln / (total_vuln + total_safe) * 100) if (total_vuln + total_safe) > 0 else 0
    print(f"\n  Vulnerability rate: {vuln_rate:.1f}%")
    print(f"  Full JSONL report : {parsed.get('report_path', 'N/A')}")
    print()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    rc = run_garak()
    if rc != 0:
        print(f"\n[!] garak exited with code {rc}. Check output above.")
    parsed = parse_report()
    print_summary(parsed)
