def test_plan_requires_token(client):
    r = client.get("/plan/races", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_race_crud(client):
    r = client.post("/plan/races", json={"name": "Test M", "race_date": "2027-05-29", "distance": "M"})
    assert r.status_code == 201
    rid = r.json()["id"]
    assert any(x["id"] == rid and x["distance"] == "M" for x in client.get("/plan/races").json())

    # PUT remplace tous les champs : distance absente -> None
    r = client.put(f"/plan/races/{rid}", json={"name": "Test M", "race_date": "2027-05-30"})
    assert r.json()["race_date"] == "2027-05-30" and r.json()["distance"] is None

    assert client.delete(f"/plan/races/{rid}").status_code == 204
    assert client.delete(f"/plan/races/{rid}").status_code == 404


def test_races_sorted_by_date(client):
    a = client.post("/plan/races", json={"name": "Late", "race_date": "2027-06-19"}).json()["id"]
    b = client.post("/plan/races", json={"name": "Early", "race_date": "2027-05-29"}).json()["id"]
    ids = [x["id"] for x in client.get("/plan/races").json()]
    assert ids.index(b) < ids.index(a)
    client.delete(f"/plan/races/{a}")
    client.delete(f"/plan/races/{b}")


def test_phase_crud_and_validation(client):
    bad = client.post("/plan/phases", json={"name": "Base", "start_day": "2026-12-01", "end_day": "2026-11-01"})
    assert bad.status_code == 422

    r = client.post("/plan/phases", json={"name": "Base", "start_day": "2026-11-30", "end_day": "2027-01-31"})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert any(x["id"] == pid for x in client.get("/plan/phases").json())

    r = client.put(f"/plan/phases/{pid}", json={"name": "Base 1", "start_day": "2026-11-30", "end_day": "2027-01-10"})
    assert r.json()["name"] == "Base 1" and r.json()["end_day"] == "2027-01-10"

    assert client.delete(f"/plan/phases/{pid}").status_code == 204
    assert client.get("/plan/phases").status_code == 200
    assert client.delete(f"/plan/phases/{pid}").status_code == 404


def test_single_main_race(client):
    a = client.post("/plan/races", json={"name": "A", "race_date": "2027-06-19", "is_main": True}).json()["id"]
    b = client.post("/plan/races", json={"name": "B", "race_date": "2027-05-29", "is_main": True}).json()["id"]
    mains = lambda: [x["id"] for x in client.get("/plan/races").json() if x["is_main"]]
    assert mains() == [b]  # la création de B a retiré le statut à A
    assert client.post(f"/plan/races/{a}/main").json()["is_main"] is True
    assert mains() == [a]
    client.delete(f"/plan/races/{a}")
    client.delete(f"/plan/races/{b}")


def test_planned_workouts_crud_and_filter(client):
    a = client.post("/plan/workouts", json={"day": "2027-02-03", "sport": "run", "title": "  Footing  "})
    assert a.status_code == 201 and a.json()["title"] == "Footing"
    b = client.post("/plan/workouts", json={"day": "2027-02-01", "sport": "swim", "title": "Technique"}).json()
    c = client.post("/plan/workouts", json={"day": "2027-03-01", "sport": "bike", "title": "Sortie longue"}).json()

    rows = client.get("/plan/workouts", params={"from_day": "2027-02-01", "to_day": "2027-02-07"}).json()
    assert [r["id"] for r in rows] == [b["id"], a.json()["id"]]  # triées par date, hors c

    assert client.post("/plan/workouts", json={"day": "2027-02-01", "sport": "yoga", "title": "x"}).status_code == 422
    assert client.post("/plan/workouts", json={"day": "2027-02-01", "sport": "run", "title": "   "}).status_code == 422

    for w in (a.json(), b, c):
        assert client.delete(f"/plan/workouts/{w['id']}").status_code == 204
    assert client.delete(f"/plan/workouts/{c['id']}").status_code == 404


def test_planned_workout_extended_fields_and_update(client):
    phase = client.post(
        "/plan/phases",
        json={
            "name": "Base",
            "start_day": "2027-01-01",
            "end_day": "2027-03-31",
        },
    ).json()

    payload = {
        "day": "2027-02-03",
        "sport": "bike",
        "title": "Sortie endurance",
        "description": "Rester souple, cadence régulière.",
        "target_duration_min": 120,
        "target_distance_m": 60000,
        "intensity": "endurance",
        "objective": "Développer l'endurance aérobie",
        "priority": "key",
        "source": "coach",
        "status": "planned",
        "phase_id": phase["id"],
    }

    created = client.post("/plan/workouts", json=payload)
    assert created.status_code == 201

    workout = created.json()
    assert workout["target_duration_min"] == 120
    assert workout["target_distance_m"] == 60000
    assert workout["priority"] == "key"
    assert workout["source"] == "coach"
    assert workout["phase_id"] == phase["id"]

    updated_payload = {
        **payload,
        "title": "Sortie endurance modifiée",
        "target_duration_min": 150,
        "status": "cancelled",
    }

    updated = client.put(
        f"/plan/workouts/{workout['id']}",
        json=updated_payload,
    )

    assert updated.status_code == 200
    assert updated.json()["title"] == "Sortie endurance modifiée"
    assert updated.json()["target_duration_min"] == 150
    assert updated.json()["status"] == "cancelled"

    client.delete(f"/plan/workouts/{workout['id']}")
    client.delete(f"/plan/phases/{phase['id']}")


def test_planned_workout_validation(client):
    base = {
        "day": "2027-02-03",
        "sport": "run",
        "title": "Footing",
    }

    assert client.post(
        "/plan/workouts",
        json={**base, "target_duration_min": -10},
    ).status_code == 422

    assert client.post(
        "/plan/workouts",
        json={**base, "intensity": "impossible"},
    ).status_code == 422

    assert client.post(
        "/plan/workouts",
        json={**base, "source": "unknown"},
    ).status_code == 422

    assert client.post(
        "/plan/workouts",
        json={**base, "phase_id": 999999},
    ).status_code == 404


def test_planned_workout_old_payload_remains_compatible(client):
    response = client.post(
        "/plan/workouts",
        json={
            "day": "2027-02-03",
            "sport": "run",
            "title": "Footing facile",
        },
    )

    assert response.status_code == 201
    assert response.json()["priority"] == "normal"
    assert response.json()["source"] == "personal"
    assert response.json()["status"] == "planned"

    client.delete(f"/plan/workouts/{response.json()['id']}")
