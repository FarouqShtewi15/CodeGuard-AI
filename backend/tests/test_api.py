import pytest

from app.analysis.samples import SAMPLES_BY_ID


def sample_payload(sample_id: str = "payments-refactor", **extra):
    s = SAMPLES_BY_ID[sample_id]
    return {"title": s["title"], "files": s["files"], **extra}


@pytest.fixture
def review(client):
    r = client.post("/api/reviews", json=sample_payload())
    assert r.status_code == 201, r.text
    return r.json()


# -------------------------------------------------------------------------- meta


def test_health_and_config(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["database"] is True
    cfg = client.get("/api/config").json()
    assert cfg["ai"]["provider"] == "offline" and cfg["languages"] == ["en", "ar"]
    assert cfg["limits"]["max_files"] >= 10


def test_rules_catalog_is_bilingual(client):
    rules = client.get("/api/rules").json()
    assert len(rules) >= 35
    assert all(r["title_ar"] and r["remediation_ar"] for r in rules)


def test_samples(client):
    items = client.get("/api/samples").json()
    assert {s["id"] for s in items} == set(SAMPLES_BY_ID)
    detail = client.get("/api/samples/login-simplification").json()
    assert detail["files"][0]["path"] == "app/admin_routes.py"
    assert client.get("/api/samples/nope").status_code == 404


# ------------------------------------------------------------------ create / read


def test_create_review_returns_full_analysis(review):
    assert review["risk_level"] == "critical" and review["recommendation"] == "block"
    assert review["metrics"]["files_changed"] == 4
    assert review["broken_count"] == 3 and len(review["impact"]["broken"]) == 3  # signature mismatch + import + call
    assert review["focus"][0]["name"] == "charge"
    paths = {f["path"]: f for f in review["files"]}
    assert paths["app/payments.py"]["findings_introduced"] >= 5
    assert paths["app/payments.py"]["max_severity"] in {"high", "critical"}
    assert paths["app/notifications.py"]["change_type"] == "unchanged"


def test_review_without_title_gets_one(client):
    r = client.post("/api/reviews", json={"files": [{"path": "pkg/m.py", "before": "x = 1\n", "after": "x = 2\n"}]})
    assert r.status_code == 201 and r.json()["title"] == "m.py"


def test_get_list_and_filters(client, review):
    client.post("/api/reviews", json=sample_payload("formatting-only"))
    client.post("/api/reviews", json=sample_payload("safe-cleanup"))
    listing = client.get("/api/reviews").json()
    assert listing["total"] == 3 and len(listing["items"]) == 3
    assert [i["risk_level"] for i in client.get("/api/reviews?sort=risk").json()["items"]][0] == "critical"
    assert client.get("/api/reviews?risk=critical").json()["total"] == 1
    assert client.get("/api/reviews?risk=low").json()["total"] == 2
    assert client.get("/api/reviews?q=payments").json()["total"] == 1
    assert client.get("/api/reviews?q=100%25").json()["total"] == 0  # '%' is escaped, not a wildcard
    page = client.get("/api/reviews?limit=1&offset=1&sort=oldest").json()
    assert len(page["items"]) == 1 and page["total"] == 3
    assert client.get(f"/api/reviews/{review['id']}").json()["title"] == review["title"]


def test_unknown_review_is_404(client):
    assert client.get("/api/reviews/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.get("/api/reviews/not-a-uuid").status_code == 422


def test_file_detail_has_diff_and_symbols(client, review):
    f = next(f for f in review["files"] if f["path"] == "app/payments.py")
    d = client.get(f"/api/reviews/{review['id']}/files/{f['id']}").json()
    assert "def charge(user_id, amount, currency)" in d["after"] and "def charge(user_id, amount)" in d["before"]
    assert d["diff"]["hunks"] > 0 and d["diff"]["blocks"][0]["op"] in {"equal", "replace", "insert", "delete"}
    ids = {c["id"]: c["status"] for c in d["symbols"]["changes"]}
    assert ids["app.payments.charge"] == "modified" and ids["app.payments.format_receipt"] == "removed"
    other = client.post("/api/reviews", json=sample_payload("formatting-only")).json()
    assert client.get(f"/api/reviews/{other['id']}/files/{f['id']}").status_code == 404


# ---------------------------------------------------------------------- findings


def test_findings_filters_and_counts(client, review):
    rid = review["id"]
    allf = client.get(f"/api/reviews/{rid}/findings").json()
    assert allf["total"] == len(allf["items"]) > 5
    assert allf["counts"]["lifecycle"]["introduced"] >= 8
    crit = client.get(f"/api/reviews/{rid}/findings?severity=critical").json()
    assert crit["total"] == 2 and {f["rule_id"] for f in crit["items"]} == {"CG-C005"}
    sec = client.get(f"/api/reviews/{rid}/findings?category=security&lifecycle=introduced").json()
    assert {f["category"] for f in sec["items"]} == {"security"}
    assert client.get(f"/api/reviews/{rid}/findings?q=md5").json()["total"] == 1
    assert client.get(f"/api/reviews/{rid}/findings?file=app/orders.py").json()["total"] == 2
    assert client.get(f"/api/reviews/{rid}/findings?rule=CG-S007,CG-S006").json()["total"] == 2


def test_triage_a_finding(client, review):
    rid = review["id"]
    f = client.get(f"/api/reviews/{rid}/findings?rule=CG-S006").json()["items"][0]
    r = client.patch(f"/api/reviews/{rid}/findings/{f['id']}", json={"triage": "dismissed", "triage_note": "test data only"})
    assert r.status_code == 200 and r.json()["triage"] == "dismissed" and r.json()["triage_note"] == "test data only"
    counts = client.get(f"/api/reviews/{rid}/findings").json()["counts"]["triage"]
    assert counts["dismissed"] == 1
    assert client.patch(f"/api/reviews/{rid}/findings/{f['id']}", json={"triage": "bogus"}).status_code == 422


def test_graph_endpoint(client, review):
    g = client.get(f"/api/reviews/{review['id']}/graph").json()
    ids = {n["id"] for n in g["nodes"]}
    assert "app.payments.charge" in ids
    assert any(e["broken"] for e in g["edges"])
    roles = {n["role"] for n in g["nodes"]}
    assert {"changed", "impacted"} <= roles


# --------------------------------------------------------------------- decisions


def test_patch_review_decision_and_title(client, review):
    rid = review["id"]
    r = client.patch(f"/api/reviews/{rid}", json={"decision": "changes_requested", "decision_note": "fix callers", "title": "Payments v2"})
    body = r.json()
    assert body["decision"] == "changes_requested" and body["decision_note"] == "fix callers"
    assert body["title"] == "Payments v2" and body["decided_at"]
    r = client.patch(f"/api/reviews/{rid}", json={"decision": "none"}).json()
    assert r["decision"] == "none" and r["decided_at"] is None and r["decision_note"] == "fix callers"
    assert client.patch(f"/api/reviews/{rid}", json={"decision": "maybe"}).status_code == 422


def test_delete_review_cascades(client, review):
    rid = review["id"]
    client.post(f"/api/reviews/{rid}/explanation", json={"language": "en"})
    assert client.delete(f"/api/reviews/{rid}").status_code == 204
    assert client.get(f"/api/reviews/{rid}").status_code == 404
    from sqlalchemy import text

    from app.database import get_engine

    with get_engine().connect() as c:
        for table in ("findings", "review_files", "ai_explanations"):
            assert c.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0


# ----------------------------------------------------------------------------- AI


def test_offline_explanation_english_and_arabic(client, review):
    rid = review["id"]
    assert client.get(f"/api/reviews/{rid}/explanation?language=en").status_code == 404
    en = client.post(f"/api/reviews/{rid}/explanation", json={"language": "en"}).json()
    assert en["provider"] == "offline" and en["language"] == "en"
    c = en["content"]
    assert "do not merge" in c["headline"].lower() and c["recommendation"] == "block"
    assert any("charge" in x for x in c["what_changed"])
    assert any(r["severity"] == "critical" for r in c["risks"]) and c["review_checklist"] and c["suggested_tests"]
    ar = client.post(f"/api/reviews/{rid}/explanation", json={"language": "ar"}).json()
    assert ar["language"] == "ar" and "لا تدمجه" in ar["content"]["headline"]
    assert any("؀" <= ch <= "ۿ" for ch in ar["content"]["summary"])
    assert client.get(f"/api/reviews/{rid}/explanation?language=ar").json()["content"]["headline"] == ar["content"]["headline"]
    again = client.post(f"/api/reviews/{rid}/explanation", json={"language": "en"}).json()
    assert again["created_at"] == en["created_at"]  # cached, not regenerated
    regen = client.post(f"/api/reviews/{rid}/explanation", json={"language": "en", "regenerate": True}).json()
    assert regen["created_at"] >= en["created_at"]
    assert client.get(f"/api/reviews/{rid}/explanation?language=fr").status_code == 422


@pytest.mark.parametrize("sample", list(SAMPLES_BY_ID))
def test_offline_explanation_works_for_every_sample(client, sample):
    rid = client.post("/api/reviews", json=sample_payload(sample)).json()["id"]
    for lang in ("en", "ar"):
        r = client.post(f"/api/reviews/{rid}/explanation", json={"language": lang})
        assert r.status_code == 200
        c = r.json()["content"]
        assert c["headline"] and c["summary"] and c["what_changed"] and c["review_checklist"]


# ------------------------------------------------------------------------ export


def test_export_markdown_and_json(client, review):
    rid = review["id"]
    client.post(f"/api/reviews/{rid}/explanation", json={"language": "en"})
    md = client.get(f"/api/reviews/{rid}/export?format=markdown")
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert "attachment" in md.headers["content-disposition"] and ".md" in md.headers["content-disposition"]
    assert "CG-C005" in md.text and "AI explanation" in md.text
    ar = client.get(f"/api/reviews/{rid}/export?format=markdown&language=ar")
    assert "تقرير مراجعة" in ar.text
    js = client.get(f"/api/reviews/{rid}/export?format=json").json()
    assert js["review"]["id"] == rid and js["findings"] and js["graph"]["nodes"]


# ------------------------------------------------------------------------- stats


def test_stats_empty_then_populated(client):
    s = client.get("/api/stats").json()
    assert s["total_reviews"] == 0 and len(s["trend"]) == 14 and s["recent"] == []
    client.post("/api/reviews", json=sample_payload("payments-refactor"))
    client.post("/api/reviews", json=sample_payload("safe-cleanup"))
    s = client.get("/api/stats").json()
    assert s["total_reviews"] == 2 and s["reviews_by_level"]["critical"] == 1 and s["reviews_by_level"]["low"] == 1
    assert s["findings_by_severity"]["critical"] >= 1 and s["top_rules"] and s["top_rules"][0]["count"] >= 1
    assert s["trend"][-1]["count"] == 2 and s["totals"]["findings_resolved"] >= 3 and len(s["recent"]) == 2


# --------------------------------------------------------------------- validation


def test_validation_errors(client):
    ok = {"path": "a.py", "before": "x=1\n", "after": "x=2\n"}
    assert client.post("/api/reviews", json={"files": []}).status_code == 422
    assert client.post("/api/reviews", json={"files": [{"path": "a.py"}]}).status_code == 422
    assert client.post("/api/reviews", json={"files": [{"path": "../etc/passwd", "before": "a", "after": "b"}]}).status_code == 422
    assert client.post("/api/reviews", json={"files": [{"path": "a.py", "before": "\x00bin", "after": "x"}]}).status_code == 422
    big = "x = 1\n" * 100_000
    assert client.post("/api/reviews", json={"files": [{"path": "a.py", "before": big, "after": big}]}).status_code == 413
    many = [{**ok, "path": f"f{i}.py"} for i in range(201)]
    assert client.post("/api/reviews", json={"files": many}).status_code == 413
    assert client.post("/api/reviews", json={"title": "x" * 300, "files": [ok]}).status_code == 422


def test_syntax_error_in_input_is_a_finding_not_a_crash(client):
    r = client.post("/api/reviews", json={"files": [{"path": "a.py", "before": "x = 1\n", "after": "def broken(:\n"}]})
    assert r.status_code == 201
    findings = client.get(f"/api/reviews/{r.json()['id']}/findings").json()["items"]
    assert [f["rule_id"] for f in findings] == ["CG-Q000"]
    assert r.json()["files"][0]["has_syntax_error"] is True


def test_unicode_source_roundtrips(client):
    src = 'def greet():\n    return "مرحبا بالعالم — ñ ✓"\n'
    r = client.post("/api/reviews", json={"files": [{"path": "u.py", "before": "def greet():\n    return 1\n", "after": src}]})
    fid = r.json()["files"][0]["id"]
    assert client.get(f"/api/reviews/{r.json()['id']}/files/{fid}").json()["after"] == src


def test_arabic_messages_are_served_with_findings_details_and_exports(client, review):
    rid = review["id"]
    items = client.get(f"/api/reviews/{rid}/findings").json()["items"]
    assert items and all(f["message_ar"] for f in items)
    assert any("؀" <= ch <= "ۿ" for ch in items[0]["message_ar"])
    broken = client.get(f"/api/reviews/{rid}").json()["impact"]["broken"]
    assert broken and all(b["detail_ar"] for b in broken)
    assert any("تنقصه وسائط مطلوبة" in b["detail_ar"] for b in broken)
    md = client.get(f"/api/reviews/{rid}/export?format=markdown&language=ar").text
    assert "لم يعد موجودًا" in md


def test_stats_trend_ends_on_the_database_day(client, review):
    from sqlalchemy import text

    from app.database import get_engine

    with get_engine().connect() as c:
        db_today = c.execute(text("select current_date")).scalar()
    trend = client.get("/api/stats").json()["trend"]
    assert trend[-1]["date"] == db_today.isoformat() and trend[-1]["count"] >= 1
