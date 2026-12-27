from datetime import datetime, timedelta

import pytest

from app.fit_parser import frozen_hr, normalized_power, summarize

T0 = datetime(2026, 12, 1, 8)


def _recs(powers, hr=None, step=1):
    return [{"timestamp": T0 + timedelta(seconds=i * step), "power": p,
             "heart_rate": hr[i] if hr else 120 + i % 3} for i, p in enumerate(powers)]


def test_np_equals_constant_power():
    assert normalized_power(_recs([200] * 1500)) == 200


def test_np_above_average_on_intervals():
    powers = ([100] * 60 + [300] * 60) * 12
    assert normalized_power(_recs(powers)) > 220


def test_np_needs_20_minutes():
    assert normalized_power(_recs([200] * 600)) is None


def test_frozen_hr_detected_and_normal_hr_ignored():
    hr = [130 + i % 3 for i in range(100)] + [150] * 181 + [130 + i % 3 for i in range(100)]
    assert frozen_hr(_recs([200] * len(hr), hr)) == pytest.approx(180, abs=1)
    assert frozen_hr(_recs([200] * 600)) is None


def test_summarize_computes_np_only_when_file_has_none():
    recs = [("record", r) for r in _recs([200] * 1500)]
    session = {"start_time": T0, "sport": "cycling", "total_timer_time": 1500.0}
    assert summarize(b"x", [("session", session), *recs])[0].norm_power == 200
    with_np = {**session, "normalized_power": 210}
    assert summarize(b"x", [("session", with_np), *recs])[0].norm_power == 210


def test_backfill_keeps_existing_np(client):
    from sqlalchemy.orm import Session

    from app.db import get_engine
    from app.models import Activity
    from scripts.backfill_fit import apply_parsed

    session = {"start_time": T0.replace(year=2018), "sport": "cycling", "total_timer_time": 1500.0}
    parsed = summarize(b"y", [("session", session)])
    parsed[0].norm_power, parsed[0].hr_frozen_s = 200.0, 150
    with Session(get_engine()) as s:
        a = Activity(file_hash="bf-1", start_time=session["start_time"], sport="bike", indoor=True,
                     duration_s=1500, norm_power=190)
        s.add(a)
        s.flush()
        apply_parsed(s, parsed)
        assert (a.norm_power, a.hr_frozen_s) == (190, 150)
        s.rollback()
