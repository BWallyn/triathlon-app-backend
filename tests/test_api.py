from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Activity


def test_root_serves_dashboard(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>Tri Coach — Training Dashboard</title>" in response.text


def test_requires_token(client):
    r = client.get("/settings", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_settings_roundtrip_and_missing(client):
    r = client.get("/settings").json()
    assert "hr_max" in r["missing"]["hr"]
    r = client.put("/settings", json={"ftp_w": 200}).json()
    assert r["ftp_w"] == 200 and r["missing"]["power"] == []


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
    pmc = client.get("/metrics/pmc").json()
    assert pmc["series"][-1]["warmup"] is True


def test_wellness_subjective_scores(client):
    day = date.today().isoformat()
    r = client.put(f"/wellness/{day}", json={"motivation": 4, "soreness": 2, "sleep_quality": 3})
    assert r.status_code == 200
    assert (r.json()["motivation"], r.json()["soreness"], r.json()["sleep_quality"]) == (4, 2, 3)
    assert client.put(f"/wellness/{day}", json={"motivation": 6}).status_code == 422
    assert client.put(f"/wellness/{day}", json={"soreness": 0}).status_code == 422
