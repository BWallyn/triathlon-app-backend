import math
from datetime import date, datetime, timedelta

import pytest

from app import metrics
from app.fit_parser import decoupling, summarize


def test_tss_one_hour_at_ftp_is_100():
    assert metrics.tss_power(3600, 200, 200) == pytest.approx(100)


def test_tss_scales_with_intensity_squared():
    assert metrics.tss_power(3600, 100, 200) == pytest.approx(25)


def test_hr_load_one_hour_at_lthr_is_100():
    p = metrics.HrParams(hr_max=190, hr_rest=50, lthr=170, b=1.92)
    assert metrics.hr_load(3600, 170, p) == pytest.approx(100)


def test_hr_load_lower_for_easier_hr():
    p = metrics.HrParams(190, 50, 170, 1.92)
    assert metrics.hr_load(3600, 140, p) < 100


def test_pmc_constant_load_converges_and_flags_warmup():
    start = date(2026, 1, 1)
    loads = {start + timedelta(days=i): 50.0 for i in range(300)}
    series = metrics.build_pmc(loads, start, start + timedelta(days=299))
    assert series[0]["warmup"] is True
    assert series[-1]["warmup"] is False
    assert series[-1]["ctl"] == pytest.approx(50, abs=0.5)
    assert series[-1]["atl"] == pytest.approx(50, abs=0.5)
    assert series[-1]["tsb"] == pytest.approx(0, abs=0.5)


def test_pmc_tsb_uses_previous_day():
    start = date(2026, 1, 1)
    series = metrics.build_pmc({start: 100.0}, start, start + timedelta(days=1))
    assert series[0]["tsb"] == 0
    expected_ctl = 100 * (1 - math.exp(-1 / 42))
    expected_atl = 100 * (1 - math.exp(-1 / 7))
    assert series[1]["tsb"] == pytest.approx(expected_ctl - expected_atl, abs=0.1)


def test_weekly_volumes_groups_by_monday():
    today = date(2026, 12, 4)  # vendredi
    rows = [
        (date(2026, 11, 30), "bike", 3600, 30000),  # lundi de la semaine courante
        (date(2026, 12, 3), "run", 1800, 6000),
        (date(2026, 11, 25), "swim", 2400, 1500),  # semaine précédente
    ]
    w = metrics.weekly_volumes(rows, 2, today)
    assert w[-1]["week_start"] == "2026-11-30"
    assert w[-1]["total_seconds"] == 5400
    assert w[0]["sports"]["swim"]["meters"] == 1500


def _records(n, hr2, speed2):
    t0 = datetime(2026, 12, 1, 8, 0, 0)
    recs = []
    for i in range(n):
        half2 = i >= n // 2
        recs.append(
            {"timestamp": t0 + timedelta(seconds=30 * i), "heart_rate": hr2 if half2 else 140,
             "enhanced_speed": speed2 if half2 else 3.0}
        )
    return recs


def test_decoupling_detects_drift():
    # même vitesse, FC plus haute en 2e moitié → EF baisse → découplage positif
    dec, basis = decoupling(_records(200, 150, 3.0), duration_s=6000)
    assert basis == "speed"
    assert dec == pytest.approx((1 - 140 / 150) * 100, abs=0.1)


def test_decoupling_none_for_short_sessions():
    assert decoupling(_records(200, 150, 3.0), duration_s=1200) == (None, None)


def test_summarize_maps_sport_and_indoor():
    start = datetime(2026, 12, 1, 8, 0, 0)
    frames = [
        ("session", {"start_time": start, "sport": "cycling", "sub_sport": "virtual_activity",
                     "total_timer_time": 3600.0, "total_elapsed_time": 3650.0, "avg_power": 180,
                     "normalized_power": 190, "avg_heart_rate": 140, "max_heart_rate": 165})
    ]
    [a] = summarize(b"x", frames)
    assert (a.sport, a.indoor, a.norm_power) == ("bike", True, 190.0)
