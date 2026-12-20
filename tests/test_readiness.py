from datetime import date, timedelta

import pytest

from app.readiness import readiness, z_sleep, z_subjective

TODAY = date(2026, 12, 20)


def _history(n=40, **const):
    """n jours constants avec une légère variation déterministe (pour un écart-type non nul)."""
    out = {}
    for i in range(n):
        d = TODAY - timedelta(days=i)
        wiggle = (i % 3) - 1  # -1, 0, +1
        out[d] = {
            "hrv_avg7_ms": 80 + wiggle,
            "resting_hr": 42 + wiggle,
            "sleep_hours": 7 + 0.5 * wiggle,
            "motivation": 3, "soreness": 3, "sleep_quality": 3, "fatigue": 3, "stress": 3,
            **const,
        }
    return out


def test_usual_state_is_near_50():
    r = readiness(_history(), None, TODAY)
    assert r["status"] == "ok" and 40 <= r["score"] <= 60


def test_hrv_drop_and_rhr_rise_cap_at_40():
    w = _history()
    w[TODAY] = {**w[TODAY], "hrv_avg7_ms": 60, "resting_hr": 52}
    for i in range(1, 7):  # semaine entière dégradée
        d = TODAY - timedelta(days=i)
        w[d] = {**w[d], "resting_hr": 52}
    r = readiness(w, None, TODAY)
    assert r["score"] <= 40 and "autonomic_conflict" in r["flags"]


def test_signs_of_subjective_items():
    good = {TODAY: {"motivation": 5, "soreness": 1, "sleep_quality": 5, "fatigue": 1, "stress": 1}}
    bad = {TODAY: {"motivation": 1, "soreness": 5, "sleep_quality": 1, "fatigue": 5, "stress": 5}}
    assert z_subjective(good, TODAY) > 1 > -1 > z_subjective(bad, TODAY)


def test_subjective_needs_two_items():
    assert z_subjective({TODAY: {"motivation": 5}}, TODAY) is None


def test_insufficient_without_hrv_baseline():
    r = readiness(_history(n=10), None, TODAY)
    assert r["status"] == "insufficient" and r["score"] is None


def test_short_night_caps_at_60_and_low_sleep_flag():
    w = _history()
    for i in range(3):
        d = TODAY - timedelta(days=i)
        w[d] = {**w[d], "sleep_hours": 3.5 if i == 0 else 6.0, "hrv_avg7_ms": 95}  # tout va bien, sauf le sommeil
    r = readiness(w, 0.8, TODAY)
    assert r["score"] <= 60 and "short_night" in r["flags"] and "low_sleep_3d" in r["flags"]


def test_sleep_requires_tonight():
    h = {TODAY - timedelta(days=i): 6.0 for i in range(1, 40)}
    assert z_sleep(h, TODAY) is None


def test_high_acwr_lowers_score():
    w = _history()
    assert readiness(w, 1.6, TODAY)["score"] < readiness(w, 0.9, TODAY)["score"]


def test_missing_component_renormalised():
    r = readiness(_history(), None, TODAY)
    assert r["components"]["load"] is None and r["status"] == "ok"


def test_soreness_flag():
    w = _history()
    w[TODAY] = {**w[TODAY], "soreness": 4}
    assert "high_soreness" in readiness(w, None, TODAY)["flags"]
