"""Small, dependency-light OData V2 reader for SAP S/4HANA APIs.

Handles what real S/4HANA responses need: the ``d.results`` envelope, server-driven
paging through ``__next``, client paging with ``$top``/``$skip`` as a fallback,
``/Date(ms)/`` timestamps, and retries on 429 and 5xx that honour ``Retry-After``.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Callable, Iterator

_DATE = re.compile(r"^/Date\((-?\d+)([+-]\d{4})?\)/$")
RETRY_STATUS = {429, 500, 502, 503, 504}


def parse_odata_date(value: str | None) -> datetime | None:
    """Turn ``/Date(1700000000000)/`` or ``/Date(1700000000000+0000)/`` into an aware UTC datetime."""
    if value in (None, ""):
        return None
    m = _DATE.match(value)
    if not m:
        raise ValueError(f"not an OData V2 date: {value!r}")
    return datetime.fromtimestamp(int(m.group(1)) / 1000, tz=timezone.utc)


def to_odata_date(dt: datetime) -> str:
    """Inverse of :func:`parse_odata_date`, used by the generator so raw files look like the API."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return f"/Date({int(dt.timestamp() * 1000)})/"


class ODataError(RuntimeError):
    pass


def iter_entities(
    get: Callable[..., object],
    base_url: str,
    entity_set: str,
    *,
    select: list[str] | None = None,
    filter_: str | None = None,
    page_size: int = 500,
    max_pages: int = 1000,
    max_retries: int = 4,
    sleep: Callable[[float], None] = time.sleep,
) -> Iterator[dict]:
    """Yield every entity of ``entity_set``.

    ``get`` is ``requests.Session.get`` or anything with the same call shape, which keeps
    this function testable without a network.
    """
    params: dict[str, str] | None = {"$format": "json", "$top": str(page_size), "$skip": "0"}
    if select:
        params["$select"] = ",".join(select)
    if filter_:
        params["$filter"] = filter_
    url = f"{base_url.rstrip('/')}/{entity_set}"
    skip, server_paging = 0, False

    for _ in range(max_pages):
        payload = _get_json(get, url, params, max_retries, sleep)
        d = payload.get("d", {}) if isinstance(payload, dict) else {}
        rows = d.get("results", [])
        for row in rows:
            row.pop("__metadata", None)
            yield row
        next_link = d.get("__next")
        if next_link:  # server-driven paging: follow the link as given
            url, params, server_paging = next_link, None, True
            continue
        if server_paging or len(rows) < page_size:
            return
        skip += page_size  # client paging fallback
        params = {**(params or {}), "$skip": str(skip)}
    raise ODataError(f"stopped after {max_pages} pages of {entity_set}; raise max_pages if this is expected")


def _get_json(get, url, params, max_retries, sleep):
    for attempt in range(max_retries + 1):
        resp = get(url, params=params, timeout=60)
        status = getattr(resp, "status_code", 200)
        if status in RETRY_STATUS and attempt < max_retries:
            sleep(_retry_after(resp, attempt))
            continue
        if status >= 400:
            raise ODataError(f"HTTP {status} for {url}: {getattr(resp, 'text', '')[:200]}")
        return resp.json()
    raise ODataError("unreachable")


def _retry_after(resp, attempt: int) -> float:
    header = (getattr(resp, "headers", None) or {}).get("Retry-After")
    try:
        return min(float(header), 60.0)
    except (TypeError, ValueError):
        return min(2.0 ** attempt, 30.0)
