from datetime import date, datetime

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.integrations.garmin import synchronizer as sync
from app.integrations.garmin.errors import GarminApiError
from app.integrations.garmin.metrics import parse_hrv, parse_steps, parse_stress
from app.integrations.garmin.sleep import parse_sleep_list
from app.models import DailyMetric, SleepNight, SyncLog, Wellness

D = date(2020, 1, 2)


def _night(**kw):
    return {"calendarDate": "2020-01-02", "id": 1234567890123, "sleepTimeSeconds": 27000,
            "deepSleepSeconds": 4000, "lightSleepSeconds": 15000, "remSleepSeconds": 6000, "awakeSleepSeconds": 2000,
            "sleepStartTimestampGMT": 1577912400000, "sleepEndTimestampGMT": 1577939400000,
            "sleepScores": {"overall": {"value": 81}}, **kw}


class FakeClient:
    def search_activities(self, **kw):
        return []

    def get_daily_sleep_summaries(self, a, b):
        return [_night()]

    def get_daily_hrv_summaries(self, a, b):
        return {"hrvSummaries": [{"calendarDate": "2020-01-02", "weeklyAvg": 60, "lastNightAvg": 55,
                                  "lastNight5MinHigh": 80, "status": "BALANCED"}]}

    def get_daily_stress(self, a, b):
        return []

    get_daily_steps = get_daily_body_battery = get_daily_stress

    def get_daily_heart_rate(self, day):
        return None


@pytest.fixture()
def db(client):  # `client` démarre l'app et applique les migrations
    with Session(get_engine()) as s:
        yield s
        s.rollback()
        for model in (Wellness, DailyMetric, SleepNight, SyncLog):
            s.execute(delete(model))
        s.commit()


def test_parse_sleep_converts_ms_and_skips_empty_nights():
    rows = parse_sleep_list([_night(), {"calendarDate": "2020-01-03", "sleepTimeSeconds": 0}, {"sleepTimeSeconds": 5}])
    assert len(rows) == 1
    assert rows[0].start_time == datetime(2020, 1, 1, 21, 0) and rows[0].score == 81 and rows[0].total_s == 27000


def test_parse_hrv_and_negative_stress():
    assert parse_hrv({"hrvSummaries": [{"calendarDate": "2020-01-02", "weeklyAvg": 60, "lastNightAvg": 55}]})[D][
        "hrv_weekly_avg"] == 60
    s = parse_stress([{"calendarDate": "2020-01-02", "values": {"overallStressLevel": -1, "highStressDuration": 600}}])
    assert s[D]["stress_avg"] is None and s[D]["stress_high"] == 600


def test_unexpected_shape_raises():
    with pytest.raises(GarminApiError):
        parse_steps({"foo": 1})


def test_wellness_filled_then_kept_in_sync_with_garmin(db):
    sync._apply_day(db, D, {"resting_hr": 45}, None)
    db.commit()
    assert db.get(Wellness, D).resting_hr == 45
    sync._apply_day(db, D, {"resting_hr": 47}, None)  # Garmin révise sa valeur : la copie suit
    db.commit()
    assert db.get(Wellness, D).resting_hr == 47


def test_manual_entry_is_never_overwritten(db):
    db.add(Wellness(day=D, resting_hr=50))
    db.commit()
    sync._apply_day(db, D, {"resting_hr": 45}, None)
    db.commit()
    assert db.get(Wellness, D).resting_hr == 50
    assert db.get(DailyMetric, D).resting_hr == 45  # la vérité Garmin reste dans daily_metrics


def test_sleep_hours_copied_to_wellness(db):
    sync._apply_day(db, D, {}, parse_sleep_list([_night()])[0])
    db.commit()
    assert db.get(Wellness, D).sleep_hours == 7.5 and db.get(SleepNight, D).score == 81


def test_full_sync_stores_daily_data_and_cursor(db):
    log = sync.run_sync(db, FakeClient(), trigger="manual", budget_s=30)
    assert log.status == "ok" and log.sleep_days == 1 and log.daily_through is not None
    w = db.get(Wellness, D)
    assert (w.hrv_ms, w.hrv_avg7_ms, w.sleep_hours) == (55, 60, 7.5)
    assert db.scalar(select(DailyMetric.hrv_status).where(DailyMetric.day == D)) == "BALANCED"
