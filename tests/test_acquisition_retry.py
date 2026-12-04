import ssl
from urllib.error import HTTPError, URLError

import pytest

from ham_lme import acquisition as a


def test_retry_then_success(monkeypatch, capsys):
    calls = []
    delays = []
    def fetch(*args, **kwargs):
        calls.append(1)
        if len(calls) < 3:
            raise URLError(TimeoutError("timed out"))
        return {"ok": True}
    monkeypatch.setattr(a, "_acquire_once", fetch)
    monkeypatch.setattr(a.time, "sleep", delays.append)
    assert a.acquire("unused", "unused") == {"ok": True}
    assert delays == [1, 2]
    assert "attempt 2/3" in capsys.readouterr().err


@pytest.mark.parametrize("error, count", [
    (TimeoutError("timeout"), 3),
    (HTTPError("https://ncvec.org", 503, "busy", {}, None), 3),
    (HTTPError("https://ncvec.org", 404, "missing", {}, None), 1),
    (URLError(ssl.SSLCertVerificationError("invalid certificate")), 1),
    (ValueError("invalid document"), 1),
])
def test_retry_limits(monkeypatch, error, count):
    calls = []
    def fetch(*args, **kwargs):
        calls.append(1)
        raise error
    monkeypatch.setattr(a, "_acquire_once", fetch)
    monkeypatch.setattr(a.time, "sleep", lambda _: None)
    with pytest.raises(type(error)):
        a.acquire("unused", "unused")
    assert len(calls) == count
