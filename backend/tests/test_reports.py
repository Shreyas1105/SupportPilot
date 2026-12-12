from datetime import datetime, timedelta, timezone

from app import reports
from tests.test_tracking import PHISH, make


def test_report_counts_period_and_ignores_demo(repo, make_user):
    emp, admin = make_user("employee"), make_user("admin")
    a = make(emp, **PHISH)["ticket"]["ticket_id"]
    b = make(emp, **PHISH)["ticket"]["ticket_id"]
    repo.update("tickets", b, {"created_at": (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()})
    c = make(emp, **PHISH)["ticket"]["ticket_id"]
    repo.update("tickets", c, {"source": "demo"})
    r = reports.build_report(repo, 7)
    assert r["totals"]["raised"] == 1 and r["totals"]["previous"] == 1
    assert "1 ticket raised" in r["headline"]
    assert r["trends"][0]["category"] == "Security"
    assert reports.to_text(r).startswith("SupportPilot weekly summary")


def test_empty_period_is_honest(repo):
    r = reports.build_report(repo, 7)
    assert r["totals"]["raised"] == 0 and "nothing to report" in r["risks"][0]


def test_send_without_smtp_sends_nothing_and_records_it(repo, make_user, monkeypatch):
    make_user("admin")
    monkeypatch.setattr(reports.settings, "smtp_host", "")
    out = reports.send_report(repo, 7)
    assert "not sent" in out["status"]
    assert [n for n in repo.list("notifications") if "weekly summary" in n["subject"]] == []
    assert len(repo.list("report_runs")) == 1


def test_weekly_due_only_once(repo, monkeypatch):
    s = reports.settings
    monkeypatch.setattr(s, "report_enabled", True)
    monkeypatch.setattr(s, "report_weekday", 0)
    monkeypatch.setattr(s, "report_hour_utc", 4)
    mon = datetime(2026, 11, 9, 4, 5, tzinfo=timezone.utc)
    assert reports.due_for_weekly(repo, mon)
    assert not reports.due_for_weekly(repo, mon.replace(hour=5))
    reports.send_report(repo, 7)
    assert not reports.due_for_weekly(repo, datetime.now(timezone.utc).replace(hour=4))
