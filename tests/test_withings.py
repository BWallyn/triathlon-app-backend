from app.integrations.withings.client import decode_groups


def test_decode_units_timezone_and_ambiguous():
    weight = {"type": 1, "value": 70250, "unit": -3}
    rows = decode_groups(
        [{"grpid": 1, "date": 1797000000, "attrib": 0, "measures": [weight]},
         {"grpid": 2, "date": 1797000100, "attrib": 1, "measures": [weight]}],
        "Europe/Paris",
    )
    assert [r["id"] for r in rows] == [1]
    assert rows[0]["weight_kg"] == 70.25
    assert rows[0]["measured_at"].endswith("+01:00")
