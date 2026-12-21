import io
import zipfile
from datetime import datetime, timedelta

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.fit_parser import ParsedActivity
from app.integrations.garmin import synchronizer as sync
from app.models import Activity, SyncLog

DAY = datetime(2020, 1, 1, 8, 0, 0)


def _zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("a.fit", b"fit-bytes")
    return buf.getvalue()


def _parsed(h: str) -> ParsedActivity:
    return ParsedActivity(file_hash=h, start_time=DAY, sport="run", sub_sport=None, indoor=False,
                          duration_s=3600.0, distance_m=10000.0, ascent_m=None, avg_hr=150.0, max_hr=170.0,
                          avg_power=None, norm_power=None, decoupling_pct=None, decoupling_basis=None)


class FakeClient:
    def __init__(self, acts):
        self.acts, self.downloads = acts, []

    def search_activities(self, **kw):
        return self.acts if kw.get("start", 0) == 0 else []

    def download_activity(self, gid):
        self.downloads.append(gid)
        return _zip()

    def get_daily_sleep_summaries(self, *a):
        return None

    get_daily_hrv_summaries = get_daily_stress = get_daily_steps = get_daily_body_battery = get_daily_heart_rate = get_daily_sleep_summaries


@pytest.fixture()
def db(client):  # `client` démarre l'app et applique les migrations
    with Session(get_engine()) as s:
        yield s
        s.rollback()
        s.execute(delete(SyncLog))
        s.execute(delete(Activity).where(Activity.start_time < datetime(2021, 1, 1)))
        s.commit()


def test_sync_adds_then_skips_known(db, monkeypatch):
    monkeypatch.setattr(sync, "parse_fit", lambda blob: [_parsed("g-1")])
    c = FakeClient([{"activityId": 111}])
    log = sync.run_sync(db, c, trigger="manual", budget_s=30)
    assert (log.status, log.activities_added, log.lock_key) == ("ok", 1, None)
    assert db.scalar(select(Activity.garmin_activity_id).where(Activity.file_hash == "g-1")) == 111
    sync.run_sync(db, c, trigger="manual", budget_s=30)
    assert c.downloads == [111]  # la 2e synchro ne retélécharge rien


def test_manual_twin_is_linked_not_duplicated(db, monkeypatch):
    db.add(Activity(file_hash="manual-1", start_time=DAY + timedelta(seconds=30), sport="run", indoor=False, duration_s=3600))
    db.commit()
    monkeypatch.setattr(sync, "parse_fit", lambda blob: [_parsed("g-2")])
    log = sync.run_sync(db, FakeClient([{"activityId": 222}]), trigger="manual", budget_s=30)
    assert (log.activities_added, log.activities_linked) == (0, 1)
    assert db.scalar(select(Activity.garmin_activity_id).where(Activity.file_hash == "manual-1")) == 222


def test_second_sync_refused_while_running(db):
    db.add(SyncLog(started_at=sync._now(), trigger="cron", status="running", lock_key=sync.LOCK,
                   activities_added=0, activities_linked=0))
    db.commit()
    with pytest.raises(sync.SyncAlreadyRunning):
        sync.run_sync(db, FakeClient([]), trigger="manual", budget_s=5)


def test_stale_lock_is_released(db):
    db.add(SyncLog(started_at=sync._now() - timedelta(hours=1), trigger="cron", status="running", lock_key=sync.LOCK,
                   activities_added=0, activities_linked=0))
    db.commit()
    assert sync.run_sync(db, FakeClient([]), trigger="manual", budget_s=5).status == "ok"


def test_cron_endpoint_rejects_api_token(client):
    assert client.get("/cron/garmin-sync").status_code in (401, 503)
