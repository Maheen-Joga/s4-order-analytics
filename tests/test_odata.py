from datetime import datetime, timezone

import pytest

from s4extract.odata import ODataError, iter_entities, parse_odata_date, to_odata_date


class Resp:
    def __init__(self, payload=None, status=200, headers=None, text=""):
        self._payload, self.status_code, self.headers, self.text = payload, status, headers or {}, text

    def json(self):
        return self._payload


def page(rows, next_link=None):
    d = {"results": rows}
    if next_link:
        d["__next"] = next_link
    return Resp({"d": d})


class FakeGet:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def __call__(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params) if params else None))
        return self.responses.pop(0)


def test_parse_odata_dates():
    assert parse_odata_date("/Date(0)/") == datetime(1970, 1, 1, tzinfo=timezone.utc)
    assert parse_odata_date("/Date(1700000000000+0000)/") == datetime(2023, 11, 14, 22, 13, 20, tzinfo=timezone.utc)
    assert parse_odata_date("") is None and parse_odata_date(None) is None
    with pytest.raises(ValueError):
        parse_odata_date("2024-01-01")


def test_date_round_trip():
    dt = datetime(2026, 12, 13, 9, 30, tzinfo=timezone.utc)
    assert parse_odata_date(to_odata_date(dt)) == dt


def test_follows_server_paging_and_strips_metadata():
    get = FakeGet([
        page([{"SalesOrder": "1", "__metadata": {"uri": "x"}}], next_link="https://h/A_SalesOrder?$skiptoken=1"),
        page([{"SalesOrder": "2"}]),
    ])
    rows = list(iter_entities(get, "https://h", "A_SalesOrder", select=["SalesOrder"], page_size=1))
    assert rows == [{"SalesOrder": "1"}, {"SalesOrder": "2"}]
    assert get.calls[0][1]["$select"] == "SalesOrder"
    assert get.calls[1] == ("https://h/A_SalesOrder?$skiptoken=1", None)


def test_falls_back_to_skip_paging():
    get = FakeGet([page([{"n": 1}, {"n": 2}]), page([{"n": 3}])])
    rows = list(iter_entities(get, "https://h/", "E", page_size=2))
    assert [r["n"] for r in rows] == [1, 2, 3]
    assert [c[1]["$skip"] for c in get.calls] == ["0", "2"]
    assert get.calls[0][0] == "https://h/E"


def test_retries_on_throttling_and_honours_retry_after():
    slept = []
    get = FakeGet([Resp(status=429, headers={"Retry-After": "3"}), Resp(status=503), page([{"n": 1}])])
    rows = list(iter_entities(get, "https://h", "E", sleep=slept.append))
    assert rows == [{"n": 1}]
    assert slept == [3.0, 2.0]


def test_gives_up_on_auth_errors_without_retrying():
    get = FakeGet([Resp(status=401, text="Invalid ApiKey")])
    with pytest.raises(ODataError, match="401"):
        list(iter_entities(get, "https://h", "E", sleep=lambda s: None))
    assert len(get.calls) == 1


def test_gives_up_after_max_retries():
    get = FakeGet([Resp(status=429)] * 3)
    with pytest.raises(ODataError, match="429"):
        list(iter_entities(get, "https://h", "E", max_retries=2, sleep=lambda s: None))


def test_stops_runaway_paging():
    get = FakeGet([page([{"n": i}], next_link=f"https://h/E?p={i}") for i in range(5)])
    with pytest.raises(ODataError, match="max_pages"):
        list(iter_entities(get, "https://h", "E", max_pages=3))
