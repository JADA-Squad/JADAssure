"""BE-035..BE-037: mission agents return validated, labelled suggestions and change nothing (FR-44..46, GR-17).

The model is a scripted stand-in, so these run offline and deterministically.
"""

import pathlib
from datetime import date

from sqlalchemy import select

from app.core.config import get_settings
from app.domains.access.models import Organization
from app.domains.ingestion.models import DataSource, ImportBatch
from app.domains.rules.models import Finding
from app.seed_demo import main as seed
from tests.engine_helpers import run
from tests.ingest_helpers import upload
from tests.test_assistant import Scripted, finding, jm, msg, text, use, use_provider  # noqa: F401  (fixture)
from tests.test_recovery import _demo

MESSY = pathlib.Path("/demo-data/beyon-distribution/manual/shipments-september.csv").read_text()


def submit(name, tool_id="s1", **result):
    return msg(use(tool_id, name, **result), stop="tool_use")


def test_investigation_drafts_without_changing_the_finding(client, session, jm, monkeypatch):  # noqa: F811
    analyst = _demo(client, "analyst", "jm.com")
    fid = str(finding(session, "incorrect_rate").id)
    bad = submit("submit_investigation", recommendation="propose", root_cause_category="made_up",
                 root_cause="x", approver_note="", reasoning="")
    good = submit("submit_investigation", "s2", recommendation="propose", root_cause_category="price_not_updated",
                  root_cause="March price book still had 40.", approver_note="Rate confirmed at 45.",
                  reasoning="Invoice CIR-B03 billed 40; term CC-T1 says 45.", checked=["finding", "terms"])
    provider = Scripted(msg(use("t1", "get_finding", finding_id=fid), stop="tool_use"), bad, good)
    use_provider(monkeypatch, provider)

    r = client.post(f"/api/agents/investigation/{fid}", headers=analyst.headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "investigation" and body["tools_used"] == ["get_finding"]
    assert body["result"]["root_cause_category"] == "price_not_updated"
    assert "Not accepted" in provider.calls[2]["messages"][-1]["content"][0]["content"]  # bad draft bounced
    assert "submit_investigation" in provider.calls[0]["tools"]
    assert finding(session, "incorrect_rate").status == "open"  # nothing proposed (GR-17)
    assert client.get(f"/api/agents/investigation/{fid}", headers=analyst.headers).json()["id"] == body["id"]

    assert client.post(f"/api/agents/investigation/{fid}",
                       headers=_demo(client, "executive", "jm.com").headers).status_code == 403
    assert client.get(f"/api/agents/investigation/{fid}",
                      headers=_demo(client, "analyst", "beyon.com").headers).status_code == 404
    actions = {e["action"] for e in client.get("/api/audit", headers=_demo(client, "admin", "jm.com").headers).json()}
    assert "agent.investigation_completed" in actions


def test_triage_keeps_only_real_open_findings_and_shows_db_values(client, session, jm, monkeypatch):  # noqa: F811
    analyst = _demo(client, "analyst", "jm.com")
    rate = finding(session, "incorrect_rate")
    increases = [str(f.id) for f in session.scalars(select(Finding).where(Finding.check_type == "missed_increase"))]
    use_provider(monkeypatch, Scripted(
        msg(use("t1", "list_findings"), stop="tool_use"),
        submit("submit_triage", summary="Bluefin pricing issues dominate.",
               groups=[{"title": "Bluefin rate not updated", "finding_ids": [*increases, "not-a-finding"],
                        "reason": "Same contract, same missed 5%."}],
               likely_false_alarms=[{"finding_id": str(rate.id), "reason": "check the price book"},
                                    {"finding_id": "00000000-0000-0000-0000-000000000000", "reason": "invented"}],
               review_order=[str(rate.id), *increases])))
    body = client.post("/api/agents/triage", headers=analyst.headers).json()
    res = body["result"]
    assert [f["id"] for f in res["groups"][0]["findings"]] == increases  # invented id dropped
    assert len(res["likely_false_alarms"]) == 1 and res["likely_false_alarms"][0]["finding"]["value"] == "600.0000"
    assert res["review_order"][0]["customer"] == "Bluefin Logistics"
    assert finding(session, "incorrect_rate").status == "open"
    assert client.get("/api/agents/triage", headers=analyst.headers).json()["stale"] is False

    run(jm.id, date(2026, 10, 27))  # a newer check run makes the triage stale
    assert client.get("/api/agents/triage", headers=analyst.headers).json()["stale"] is True
    assert client.post(f"/api/agents/runs/{body['id']}/dismiss", headers=analyst.headers).status_code == 204
    assert client.get("/api/agents/triage", headers=analyst.headers).json() is None


def test_onboarding_tests_mappings_and_saves_nothing(client, session, monkeypatch):
    seed([])
    org = session.scalar(select(Organization).where(Organization.name == "Beyon"))
    org.settings = {**(org.settings or {}), "ai_provider": "anthropic"}
    session.commit()
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sk-test-not-real")
    admin = _demo(client, "admin", "beyon.com")
    src = session.scalar(select(DataSource).where(DataSource.org_id == org.id, DataSource.name == "Manual uploads"))
    batch = upload(client, admin, str(src.id), "billable_event", MESSY)
    mapping = {"Shipment Ref": "event_id", "Account": "customer_id", "Contract": "agreement_id", "SKU": "item_code",
               "Qty": "quantity", "Ship Date": "service_date", "Bill By": "billing_date", "Currency": "currency"}

    def check_dry_run(messages):
        assert '"rows_with_invalid_values": 1' in messages[-1]["content"][0]["content"]
        return submit("submit_mapping", mapping=mapping, notes="All columns mapped.",
                      remaining_issues=["Row 4 has Qty n/a and will be rejected."])

    use_provider(monkeypatch, Scripted(
        msg(use("t1", "get_import_profile", import_id=batch["id"]), stop="tool_use"),
        msg(use("t2", "test_mapping", import_id=batch["id"], mapping=mapping), stop="tool_use"),
        check_dry_run))
    r = client.post(f"/api/agents/onboarding/{batch['id']}", headers=admin.headers)
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert res["mapping"] == mapping and res["projected"]["can_commit"] is True
    assert res["projected"]["rows_with_invalid_values"] == 1
    session.expire_all()
    saved = session.get(ImportBatch, batch["id"])
    assert saved.status == "profiled" and saved.profile["mapping"] == batch["profile"]["mapping"]  # nothing saved
    assert (session.get(DataSource, src.id).mapping or {}).get("billable_event") is None
    assert client.post(f"/api/agents/onboarding/{batch['id']}",
                       headers=_demo(client, "analyst", "beyon.com").headers).status_code == 403


def test_missions_need_ai_and_must_submit(client, session, jm, monkeypatch):  # noqa: F811
    analyst = _demo(client, "analyst", "jm.com")
    use_provider(monkeypatch, Scripted(msg(text("I think it's fine.")), msg(text("Still no result."))))
    r = client.post("/api/agents/triage", headers=analyst.headers)
    assert r.status_code == 422 and "couldn't finish" in r.json()["detail"]
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    assert client.post("/api/agents/triage", headers=analyst.headers).status_code == 409
