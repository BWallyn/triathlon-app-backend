from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Activity, BodyMeasurement, Phase, PlannedWorkout, Race, Wellness

END = date(2019, 3, 10)  # date ancienne : isole ces données de celles des autres tests


def _bike(day: date, tag: str) -> Activity:
    return Activity(file_hash=tag, start_time=datetime.combine(day, time(8)), sport="bike",
                    indoor=True, duration_s=3600, avg_power=200, norm_power=200)


def _section(text: str, title: str) -> str:
    return text.split(f"## {title}")[1].split("\n## ")[0]


@pytest.fixture()
def db(client):
    before = client.get("/settings").json()
    before.pop("missing")
    client.put("/settings", json={**before, "ftp_w": 200})
    with Session(get_engine()) as s:
        yield s
        s.rollback()
        s.execute(delete(Activity).where(Activity.file_hash.like("sum-%")))
        s.execute(delete(Wellness).where(Wellness.day < date(2020, 1, 1)))
        s.execute(delete(PlannedWorkout).where(PlannedWorkout.day < date(2020, 1, 1)))
        s.execute(delete(Phase).where(Phase.start_day < date(2020, 1, 1)))
        s.execute(delete(Race).where(Race.name == "sum-race"))
        s.execute(delete(BodyMeasurement).where(BodyMeasurement.day < date(2020, 1, 1)))
        s.commit()
    client.put("/settings", json=before)


def _get(client, **params) -> str:
    return client.get("/summary/coach", params=params).json()["text"]


def test_load_and_weekly_volume_do_not_depend_on_window(client, db):
    db.add_all([_bike(END - timedelta(days=i), f"sum-{i}") for i in range(60)])
    db.add(_bike(END + timedelta(days=1), "sum-future"))  # après la fin : ignorée
    db.commit()
    texts = [_get(client, days=d, end_date=END.isoformat()) for d in (1, 7, 14, 28)]
    for title in ("Charge", "Volume hebdo"):
        assert len({_section(t, title) for t in texts}) == 1
    assert "sous-estimé" not in texts[0]  # 60 jours d'historique pris en compte
    assert _section(texts[1], "Séances").count("charge ~") == 7


def test_window_without_end_date_has_exactly_n_days(client, db):
    today = date.today()
    inside, outside = _bike(today - timedelta(days=6), "sum-in"), _bike(today - timedelta(days=7), "sum-out")
    inside.notes, outside.notes = "dans la fenêtre", "hors fenêtre"
    db.add_all([inside, outside])
    db.commit()
    text = _get(client, days=7)
    assert "dans la fenêtre" in text and "hors fenêtre" not in text


def test_previous_day_includes_last_night_and_baseline(client, db):
    db.add_all([Wellness(day=END + timedelta(days=1) - timedelta(days=i), resting_hr=45) for i in range(20)])
    db.commit()
    text = _get(client, days=1, end_date=END.isoformat())
    assert f"jusqu'au {(END + timedelta(days=1)).isoformat()}" in text
    assert "7 j : 45.0 (n=7) | 28 j précédents : 45.0 (n=13)" in text


def test_daily_detail_plan_weight_and_pace(client, db):
    night = END + timedelta(days=1)
    run = Activity(file_hash="sum-run", start_time=datetime.combine(END, time(8)), sport="run",
                   indoor=False, duration_s=2400, distance_m=10000)
    swim = Activity(file_hash="sum-swim", start_time=datetime.combine(END, time(19)), sport="swim",
                    indoor=False, duration_s=1800, distance_m=1500)
    db.add_all([
        run, swim,
        Wellness(day=night, hrv_ms=70, soreness=2, notes="jambes lourdes"),
        Phase(name="Base", start_day=END - timedelta(days=10), end_day=END + timedelta(days=10)),
        Race(name="sum-race", race_date=END + timedelta(days=30), distance="M", is_main=False),
        PlannedWorkout(day=END + timedelta(days=2), sport="run", title="Footing test"),
        BodyMeasurement(id=1, day=night, measured_at=datetime.combine(night, time(7)), weight_kg=70.0),
        BodyMeasurement(id=2, day=night, measured_at=datetime.combine(night, time(20)), weight_kg=72.0),
    ])
    db.commit()
    text = _get(client, days=1, end_date=END.isoformat())
    assert "4:00/km" in text and "2:00/100 m" in text
    daily = _section(text, "Jour par jour")
    assert daily.count("\n- ") == 7 and "VFC 70 ms | courbatures 2" in daily and "jambes lourdes" in daily
    assert "Phase en cours : Base" in text and "J-29" in text and "Footing test" in text
    assert "dernier 70.0 kg" in text
