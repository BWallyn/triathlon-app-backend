from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Activity


def test_requires_token(client):
    r = client.get("/settings", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_settings_roundtrip_and_missing(client):
    r = client.get("/settings").json()
    assert "hr_max" in r["missing"]["hr"]
    r = client.put("/settings", json={"ftp_w": 200}).json()
    assert r["ftp_w"] == 200 and r["missing"]["power"] == []


def test_activity_load_uses_settings(client):
    with Session(get_engine()) as s:
        s.add(
            Activity(
                file_hash="activity-load-route",
                start_time=datetime(2025, 1, 1),
                sport="bike",
                indoor=True,
                duration_s=3600,
                avg_power=180,
                norm_power=200,
            )
        )
        s.commit()

    client.put("/settings", json={"ftp_w": 200})
    activities = client.get(
        "/activities", params={"from_day": "2025-01-01", "to_day": "2025-01-01"}
    ).json()

    assert activities[0]["load"] == 100
    assert activities[0]["load_method"] == "tss_power"


def test_upload_rejects_garbage(client):
    r = client.post("/activities/upload", files=[("files", ("x.fit", b"not a fit", "application/octet-stream"))])
    assert r.json()["results"][0]["status"] == "error"


def test_wellness_upsert_and_summary(client):
    day = date.today().isoformat()
    client.put(f"/wellness/{day}", json={"resting_hr": 48, "hrv_ms": 70, "sleep_hours": 7.5})
    assert client.get("/wellness").json()[0]["resting_hr"] == 48
    with Session(get_engine()) as s:
        s.add(Activity(file_hash="h1", start_time=datetime.now(UTC), sport="bike", indoor=True,
                       duration_s=3600, avg_power=180, norm_power=190, avg_hr=140))
        s.commit()
    client.put("/settings", json={"ftp_w": 200})
    text = client.get("/summary/coach").json()["text"]
    assert "tss_power" in text and "ESTIMÉE" in text
    pmc = client.get("/metrics/pmc", params={"days": 36500}).json()
    assert pmc["series"][0]["warmup"] is True


def test_coach_summary_previous_day_excludes_today(client):
    today = date.today()
    yesterday = today - timedelta(days=1)
    with Session(get_engine()) as s:
        s.add(Activity(file_hash="yesterday", start_time=datetime.combine(yesterday, datetime.min.time()).replace(tzinfo=UTC),
                       sport="run", indoor=False, duration_s=1800))
        s.add(Activity(file_hash="today", start_time=datetime.combine(today, datetime.min.time()).replace(tzinfo=UTC),
                       sport="bike", indoor=True, duration_s=3600))
        s.commit()

    text = client.get("/summary/coach", params={"days": 1, "end_date": yesterday.isoformat()}).json()["text"]
    assert "Course" in text
    assert "Vélo" not in text


def test_wellness_subjective_scores(client):
    day = date.today().isoformat()
    r = client.put(f"/wellness/{day}", json={"motivation": 4, "soreness": 2, "sleep_quality": 3})
    assert r.status_code == 200
    assert (r.json()["motivation"], r.json()["soreness"], r.json()["sleep_quality"]) == (4, 2, 3)
    assert client.put(f"/wellness/{day}", json={"motivation": 6}).status_code == 422
    assert client.put(f"/wellness/{day}", json={"soreness": 0}).status_code == 422
