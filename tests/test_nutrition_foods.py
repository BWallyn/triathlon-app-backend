from decimal import Decimal

from sqlalchemy.orm import Session

from app.db import get_engine
from scripts.import_ciqual import parse, run


def test_parse_ciqual_values():
    assert parse("4,41") == (Decimal("4.41"), False)
    assert parse("-") == (None, False)
    assert parse("traces") == (0, True) and parse("<\n0,5") == (0, True)


def test_food_crud_search_and_nulls(client):
    r = client.post("/nutrition/foods", json={"name": "Bœuf haché maison", "protein": 20, "barcode": "12345678"})
    assert r.status_code == 201 and r.json()["fat"] is None and r.json()["complete"] is False
    fid = r.json()["id"]
    assert [f["id"] for f in client.get("/nutrition/foods", params={"q": "hache boeuf"}).json()] == [fid]
    assert client.get("/nutrition/foods", params={"q": "%"}).json() == []
    assert client.post("/nutrition/foods", json={"name": "x", "barcode": "12345678"}).status_code == 409
    assert client.patch(f"/nutrition/foods/{fid}", json={"fat": 5}).json()["fat"] == 5
    assert client.patch(f"/nutrition/foods/{fid}", json={"name": None}).status_code == 422
    assert client.delete(f"/nutrition/foods/{fid}").status_code == 204
    assert client.get(f"/nutrition/foods/{fid}").status_code == 404


def test_reimport_keeps_edited_food(client):
    rec = [("999999", "Test ciqual", None, {"protein": 1}, [])]
    with Session(get_engine()) as s:
        assert run(s, rec)["created"] == 1
        s.commit()
    fid = client.get("/nutrition/foods", params={"q": "test ciqual"}).json()[0]["id"]
    client.patch(f"/nutrition/foods/{fid}", json={"protein": 2})
    with Session(get_engine()) as s:
        assert run(s, rec)["kept_edited"] == 1
    client.delete(f"/nutrition/foods/{fid}")
