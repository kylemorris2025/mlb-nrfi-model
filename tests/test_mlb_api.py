"""Tests for caching, retries and the closed-window rule."""

import gzip
import io
import urllib.error
from datetime import date

import pytest

from nrfi import config, mlb_api


@pytest.fixture
def fake_api(monkeypatch):
    """Serve queued responses in order and record how many were requested."""

    class Api:
        responses: list = []
        calls = 0

        def open(self, url, timeout):
            self.calls += 1
            response = self.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return io.BytesIO(response)

    api = Api()
    monkeypatch.setattr("urllib.request.urlopen", api.open)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    return api


def _http_error(code):
    return urllib.error.HTTPError("url", code, "error", None, None)


def test_second_read_comes_from_disk(fake_api, tmp_path):
    fake_api.responses = [b'{"a": 1}']
    path = tmp_path / "sub" / "x.json.gz"
    assert mlb_api.fetch_json("e", {}, path) == {"a": 1}
    assert mlb_api.fetch_json("e", {}, path) == {"a": 1}
    assert fake_api.calls == 1
    assert [file.name for file in path.parent.iterdir()] == ["x.json.gz"]


def test_bad_json_is_not_cached(fake_api, tmp_path):
    fake_api.responses = [b"<html>"]
    path = tmp_path / "x.json.gz"
    with pytest.raises(ValueError):
        mlb_api.fetch_json("e", {}, path)
    assert not path.exists()


def test_server_errors_are_retried(fake_api, tmp_path):
    fake_api.responses = [_http_error(503), ConnectionResetError(), b"{}"]
    assert mlb_api.fetch_json("e", {}, tmp_path / "x.json.gz") == {}
    assert fake_api.calls == 3


def test_client_errors_are_not_retried(fake_api, tmp_path):
    fake_api.responses = [_http_error(404)]
    with pytest.raises(urllib.error.HTTPError):
        mlb_api.fetch_json("e", {}, tmp_path / "x.json.gz")
    assert fake_api.calls == 1


@pytest.mark.parametrize(
    "month, last_day", [(2, date(2024, 2, 29)), (12, date(2024, 12, 31))]
)
def test_month_window(month, last_day):
    assert mlb_api.month_window(2024, month) == (date(2024, month, 1), last_day)


@pytest.mark.parametrize("today", [date(2024, 6, 15), date(2024, 7, 1)])
def test_open_month_is_refused(today):
    with pytest.raises(ValueError, match="not finished"):
        mlb_api.fetch_schedule_month(2024, 6, today=today)


def test_closed_month_is_read_from_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    (tmp_path / "schedule").mkdir()
    (tmp_path / "schedule" / "2024-06.json.gz").write_bytes(
        gzip.compress(b'{"dates": [{"date": "2024-06-01", "games": [{"gamePk": 7}]}]}')
    )
    assert mlb_api.fetch_schedule_month(2024, 6, today=date(2024, 7, 2)) == [
        {"gamePk": 7, "scheduleDate": "2024-06-01"}
    ]
