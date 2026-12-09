import time

import pytest

from app.analysis.engine import analyze, normalize_path
from app.analysis.samples import SAMPLES, SAMPLES_BY_ID
from app.analysis.types import FileInput


def run(sample_id: str):
    return analyze([FileInput(**f) for f in SAMPLES_BY_ID[sample_id]["files"]])


def rules(result, lifecycle="introduced"):
    return {f.rule_id for f in result.findings if f.lifecycle == lifecycle}


# ------------------------------------------------------------------ demo scenarios


def test_payments_refactor_is_blocked_and_explains_why():
    r = run("payments-refactor")
    assert r.risk.level == "critical" and r.risk.recommendation == "block"
    assert {"CG-C004", "CG-C005", "CG-C002", "CG-C003", "CG-C007", "CG-S004", "CG-S006", "CG-S007"} <= rules(r)
    kinds = {b.kind for b in r.impact.broken}
    assert kinds == {"signature_mismatch", "removed_symbol"}
    mismatch = next(b for b in r.impact.broken if b.kind == "signature_mismatch")
    assert mismatch.caller == "app.notifications.retry_failed_payment" and "currency" in mismatch.detail
    dangling = next(b for b in r.impact.broken if b.kind == "removed_symbol")
    assert dangling.target == "app.payments.format_receipt"
    # the edited caller (orders.checkout) was already updated -> must NOT be reported as a signature mismatch
    assert not any(b.caller == "app.orders.OrderService.checkout" and b.kind == "signature_mismatch" for b in r.impact.broken)
    assert any(i.id == "app.notifications.retry_failed_payment" and not i.changed_itself for i in r.impact.impacted)
    assert r.focus[0].name == "charge"


def test_login_simplification_detects_removed_protections():
    r = run("login-simplification")
    assert r.risk.level == "critical"
    assert {"CG-C001", "CG-S003", "CG-S004", "CG-S006", "CG-S008", "CG-Q001", "CG-S010"} <= rules(r)
    c001 = [f for f in r.findings if f.rule_id == "CG-C001"]
    assert {f.symbol for f in c001} == {"app.admin_routes.delete_user", "app.admin_routes.export_users"}
    assert all("login_required" in f.message for f in c001)


def test_safe_cleanup_scores_low_and_reports_resolved_findings():
    r = run("safe-cleanup")
    assert r.risk.level == "low" and r.risk.score <= 10 and r.risk.recommendation == "approve"
    assert not rules(r)  # nothing introduced
    assert {"CG-S003", "CG-Q001", "CG-Q003"} <= rules(r, "resolved")
    assert r.metrics.findings_resolved >= 3 and r.impact.broken == []
    renamed = [c for f in r.files for c in f.symbols.changes if c.status == "renamed"]
    assert [c.renamed_from for c in renamed] == ["inventory.repo.fetchall_by_kind"]


def test_formatting_only_change_is_recognised_as_noise():
    r = run("formatting-only")
    assert r.risk.score <= 2 and r.risk.level == "low"
    assert r.metrics.symbols_changed == 0 and r.findings == [] and r.focus == []
    assert r.metrics.lines_added > 0  # textually changed, semantically not


@pytest.mark.parametrize("sample", SAMPLES, ids=[s["id"] for s in SAMPLES])
def test_every_sample_produces_a_complete_serialisable_result(sample):
    r = run(sample["id"])
    dumped = r.model_dump(mode="json")
    assert {"metrics", "files", "findings", "graph", "impact", "risk", "focus"} <= set(dumped)
    ids = {n["id"] for n in dumped["graph"]["nodes"]}
    assert all(e["source"] in ids and e["target"] in ids for e in dumped["graph"]["edges"])
    assert 0 <= r.risk.score <= 100


# ----------------------------------------------------------------- behaviours


def test_lifecycle_introduced_existing_resolved():
    before = "import os\n\ndef a(x):\n    os.system('echo ' + x)\n\ndef b(y):\n    eval(y)\n"
    after = "import os\n\ndef a(x):\n    os.system('echo ' + x)\n\ndef c(z):\n    exec(z)\n"
    r = analyze([FileInput(path="m.py", before=before, after=after)])
    by = {(f.rule_id, f.symbol): f.lifecycle for f in r.findings}
    assert by[("CG-S002", "m.a")] == "existing"
    assert by[("CG-S001", "m.b")] == "resolved"
    assert by[("CG-S001", "m.c")] == "introduced"


def test_unchanged_file_is_not_scanned_and_risk_is_zero():
    r = analyze([FileInput(path="m.py", before="import os\nos.system(input())\n", after="import os\nos.system(input())\n")])
    assert r.files[0].change_type == "unchanged" and r.findings == [] and r.risk.score == 0


def test_syntax_error_is_reported_and_does_not_flood_with_removed_symbols():
    before = "def f():\n    return 1\n\ndef g():\n    return f()\n"
    after = "def f(:\n    return 1\n\ndef g():\n    return f()\n"
    r = analyze([FileInput(path="m.py", before=before, after=after)])
    assert "CG-Q000" in rules(r)
    assert r.impact.broken == [] and r.graph.nodes == []


def test_syntax_error_fixed_counts_as_resolved():
    r = analyze([FileInput(path="m.py", before="def f(:\n    pass\n", after="def f():\n    pass\n")])
    assert "CG-Q000" in rules(r, "resolved")


def test_new_and_deleted_files():
    r = analyze([
        FileInput(path="new.py", before=None, after="import subprocess\ndef run(c):\n    subprocess.run(c, shell=True)\n"),
        FileInput(path="gone.py", before="def old():\n    return 1\n", after=None),
    ])
    types = {f.path: f.change_type for f in r.files}
    assert types == {"new.py": "added", "gone.py": "deleted"}
    assert "CG-S002" in rules(r)
    assert "process" in r.impact.capabilities_added
    assert r.metrics.files_added == 1 and r.metrics.files_deleted == 1


def test_non_python_files_are_diffed_but_not_analysed():
    r = analyze([FileInput(path="requirements.txt", before="flask==2.0\n", after="flask==3.0\nrequests\n")])
    f = r.files[0]
    assert f.diff.added == 2 and f.diff.removed == 1 and r.findings == []


def test_deleted_test_file_is_flagged():
    r = analyze([FileInput(path="tests/test_a.py", before="def test_a():\n    assert 1\n", after=None)])
    assert "CG-C007" in rules(r)


def test_weakened_security_default_is_flagged():
    before = "def fetch(url, verify=True):\n    return url\n"
    after = "def fetch(url, verify=False):\n    return url\n"
    r = analyze([FileInput(path="m.py", before=before, after=after)])
    assert "CG-C006" in rules(r)


def test_new_dependencies_and_capabilities_are_reported():
    before = "def f():\n    return 1\n"
    after = "import requests\n\ndef f():\n    return requests.get('http://x', timeout=3).text\n"
    r = analyze([FileInput(path="m.py", before=before, after=after)])
    assert r.impact.new_dependencies == ["requests"]
    assert r.impact.capabilities_added == {"network": ["m.f"]}


def test_transitive_impact_through_callers():
    files = {
        "a.py": ("def low(x):\n    return x\n", "def low(x):\n    return x + 1\n"),
        "b.py": ("from a import low\n\ndef mid(x):\n    return low(x)\n", "from a import low\n\ndef mid(x):\n    return low(x)\n"),
        "c.py": ("from b import mid\n\ndef top(x):\n    return mid(x)\n", "from b import mid\n\ndef top(x):\n    return mid(x)\n"),
    }
    r = analyze([FileInput(path=p, before=b, after=a) for p, (b, a) in files.items()])
    dist = {i.id: i.distance for i in r.impact.impacted}
    assert dist == {"b.mid": 1, "c.top": 2}
    assert r.impact.impacted[1].path == ["c.top", "b.mid", "a.low"]


def test_path_normalisation_and_deduplication():
    assert normalize_path(".\\pkg\\mod.py") == "pkg/mod.py"
    assert normalize_path("/a//b.py") == "a/b.py"
    r = analyze([
        FileInput(path="./m.py", before="x = 1\n", after="x = 2\n"),
        FileInput(path="m.py", before="x = 1\n", after="x = 3\n"),
    ])
    assert len(r.files) == 1 and r.files[0].path == "m.py"


def test_risk_is_monotonic_in_severity():
    safe = analyze([FileInput(path="m.py", before="def f(x):\n    return x\n", after="def f(x):\n    return x + 1\n")])
    risky = analyze([FileInput(path="m.py", before="def f(x):\n    return x\n", after="def f(x):\n    return eval(x)\n")])
    assert risky.risk.score > safe.risk.score
    assert safe.risk.level == "low"


def test_performance_on_a_large_file():
    funcs = "".join(f"def func_{i}(a, b):\n    if a > b:\n        return a - {i}\n    return b + {i}\n\n" for i in range(1500))
    changed = funcs.replace("return a - 7\n", "return a - 8\n")
    t = time.perf_counter()
    r = analyze([FileInput(path="big.py", before=funcs, after=changed)])
    assert time.perf_counter() - t < 6.0
    assert r.metrics.symbols_modified == 1
