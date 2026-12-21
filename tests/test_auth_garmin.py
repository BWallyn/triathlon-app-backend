import base64
import json
import time

import pytest

from app.integrations.garmin.authentication import obtain_token
from app.integrations.garmin.errors import GarminAuthError


def _jwt(exp: float) -> str:
    b = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()  # noqa: E731
    return f"{b({'alg': 'none'})}.{b({'exp': exp})}.sig"


class FakeResp:
    def __init__(self, status=200, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text

    def json(self):
        if self._body is None:
            raise ValueError
        return self._body


class FakeHttp:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def post(self, url, headers, timeout):
        self.calls.append((url, headers))
        return self.resp


def test_token_from_json_uses_jwt_exp_and_api_key_header():
    exp = time.time() + 86400
    http = FakeHttp(FakeResp(body={"access_token": _jwt(exp)}))
    t = obtain_token("secret-key", "https://example.test", session=http)
    assert t.expires_at == pytest.approx(exp)
    assert http.calls[0][1] == {"Authorization": "ApiKey secret-key"}
    assert http.calls[0][0].endswith("/personal-api-key/token")


def test_token_from_raw_jwt_text():
    exp = time.time() + 86400
    t = obtain_token("k", "https://example.test", session=FakeHttp(FakeResp(text=_jwt(exp))))
    assert t.expires_at == pytest.approx(exp)


def test_rejected_key_error_does_not_leak_key():
    with pytest.raises(GarminAuthError) as e:
        obtain_token("secret-key", "https://example.test", session=FakeHttp(FakeResp(status=401)))
    assert "secret-key" not in str(e.value)


def test_unexpected_shape_lists_keys_only():
    with pytest.raises(GarminAuthError) as e:
        obtain_token("k", "https://example.test", session=FakeHttp(FakeResp(body={"foo": "bar-secret"})))
    assert "foo" in str(e.value) and "bar-secret" not in str(e.value)


def test_token_repr_hides_access_token():
    t = obtain_token("k", "https://example.test", session=FakeHttp(FakeResp(body={"token": _jwt(time.time() + 60)})))
    assert t.access_token not in repr(t)
