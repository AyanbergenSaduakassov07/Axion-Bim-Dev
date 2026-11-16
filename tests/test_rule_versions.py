"""Intentional rule changes require reviewing the version and updating this baseline."""

import hashlib
import inspect
import json
from pathlib import Path

from axiom.quantities import plausibility
from axiom.rules.engine import builtin_rules


def test_rule_implementation_versions_match_reviewed_baseline():
    rules = {r.meta.id: (r.meta.version, r.fn) for r in builtin_rules()}
    rules[plausibility.META.id] = (plausibility.META.version, plausibility._check)
    actual = {
        key: [version, hashlib.sha256(inspect.getsource(fn).encode()).hexdigest()]
        for key, (version, fn) in rules.items()
    }
    expected = Path(__file__).parent / "fixtures" / "expected" / "rule_implementations.json"
    assert actual == json.loads(expected.read_text()), (
        "Rule source changed: review semantics, bump the rule version for behavior changes, "
        "and deliberately update the reviewed baseline. The audit build hash also covers helpers/constants."
    )
