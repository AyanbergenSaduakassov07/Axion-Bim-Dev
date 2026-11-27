"""Run the R7 slice 2 prompt->brief eval (benchmarks/concept_briefs.yaml) against the configured provider.

Usage: uv run python benchmarks/concept_briefs.py [--model ID] [--only ID ...] [--pause S]
Uses agent.client_from_env(): OpenRouter when only OPENROUTER_API_KEY is set (free models are free),
Anthropic when ANTHROPIC_API_KEY is set (billed: owner approval). Prompts are synthetic, no project data.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import anthropic
import yaml

from axiom import concept_intake, concept_parse
from axiom.copilot import agent
from axiom.services.copilot import CopilotUnavailableError

log = logging.getLogger("concept_briefs")
CASES = Path(__file__).with_name("concept_briefs.yaml")
TOLERANCE = 0.01  # metres; the feet case is graded at 2 dp


def grade(case: dict, out: dict) -> list[str]:
    """Return the reasons a case failed; empty means pass."""
    problems = []
    expect = case.get("expect") or {}
    for field, want in expect.items():
        got = out["brief"][field]
        if out["source"][field] != "prompt":
            problems.append(f"{field}: not taken from the prompt")
        elif isinstance(want, str) and str(got).casefold() != want.casefold():
            problems.append(f"{field}: {got!r} != {want!r}")
        elif not isinstance(want, str) and abs(float(got) - float(want)) > TOLERANCE:
            problems.append(f"{field}: {got} != {want}")
    extra = sorted(f for f, s in out["source"].items() if s == "prompt" and f not in expect)
    if extra:
        problems.append(f"invented fields: {extra}")
    if sorted(out["errors"]) != sorted(case.get("errors") or []):
        problems.append(f"errors {sorted(out['errors'])} != {sorted(case.get('errors') or [])}")
    if bool(out["unsupported"]) != bool(case.get("unsupported")):
        problems.append(
            f"unsupported {out['unsupported']} (expected {'some' if case.get('unsupported') else 'none'})"
        )
    return problems


def run_case(client: object, case: dict, model: str, *, parser: bool) -> tuple[list[str], float]:
    """Mirror concept_intake.draft: the local parser first, the model only when it is unsure."""
    started = time.monotonic()
    parsed = concept_parse.parse(case["prompt"]) if parser else None
    if parsed and parsed.complete:
        out = concept_intake._settle(parsed.fields, parsed.unsupported, concept_intake.PARSER)
        return grade(case, out), time.monotonic() - started
    try:
        out = concept_intake.propose(client, case["prompt"], model=model)
    except (CopilotUnavailableError, anthropic.AnthropicError) as e:
        return [f"model failure: {type(e).__name__}"], time.monotonic() - started
    return grade(case, out), time.monotonic() - started


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=None, help="defaults to agent.model_name()")
    parser.add_argument("--only", nargs="*", default=None, help="case ids")
    parser.add_argument("--pause", type=float, default=4.0, help="seconds between calls (free tier ~20/min)")
    parser.add_argument("--model-only", action="store_true", help="skip the local parser")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    if not agent.has_credentials():
        log.error("no ANTHROPIC_API_KEY or OPENROUTER_API_KEY in the environment")
        return 2
    model = args.model or agent.model_name()
    cases = [c for c in yaml.safe_load(CASES.read_text())["cases"] if not args.only or c["id"] in args.only]
    client = agent.client_from_env()
    passed = calls = 0
    for i, case in enumerate(cases):
        local = not args.model_only and concept_parse.parse(case["prompt"]).complete
        if i and not local:
            time.sleep(args.pause)
        problems, seconds = run_case(client, case, model, parser=not args.model_only)
        calls += not local
        passed += not problems
        status = "PASS" if not problems else "FAIL " + "; ".join(problems)
        sys.stdout.write(f"{case['id']:<16} {'local' if local else 'model':<5} {seconds:5.1f}s  {status}\n")
    sys.stdout.write(f"\n{model}: {passed}/{len(cases)} passed, {calls} model calls\n")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
