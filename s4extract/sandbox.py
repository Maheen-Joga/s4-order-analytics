"""Pull order data from the SAP Business Accelerator Hub sandbox (api.sap.com).

Needs a free API key in ``SAP_API_KEY``. Sales orders, their items and business partners come
from the sandbox. Deliveries and billing documents are written as empty files with the right
columns for now, so the dbt project still builds and simply shows every order as open.
"""
from __future__ import annotations

import csv
import os
from pathlib import Path

from .odata import iter_entities
from .synthetic import FILES

SANDBOX = "https://sandbox.api.sap.com/s4hanacloud/sap/opu/odata/sap"
ENTITIES = {
    "sales_orders": ("API_SALES_ORDER_SRV", "A_SalesOrder"),
    "sales_order_items": ("API_SALES_ORDER_SRV", "A_SalesOrderItem"),
}


def extract(out: Path, *, max_pages: int = 20, session=None) -> dict[str, int]:
    import requests  # imported here so the generator and tests don't need it

    key = os.environ.get("SAP_API_KEY")
    if not key:
        raise SystemExit("Set SAP_API_KEY to your api.sap.com key (Settings > Show API Key).")
    s = session or requests.Session()
    s.headers.update({"APIKey": key, "Accept": "application/json"})
    out.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    for name, (service, entity_set) in ENTITIES.items():
        rows = iter_entities(s.get, f"{SANDBOX}/{service}", entity_set, select=FILES[name], max_pages=max_pages)
        counts[name] = _write(out / f"{name}.csv", FILES[name], rows)

    partners = {r["BusinessPartner"]: r for r in iter_entities(
        s.get, f"{SANDBOX}/API_BUSINESS_PARTNER", "A_BusinessPartner",
        select=["BusinessPartner", "BusinessPartnerFullName"], max_pages=max_pages)}
    for a in iter_entities(s.get, f"{SANDBOX}/API_BUSINESS_PARTNER", "A_BusinessPartnerAddress",
                           select=["BusinessPartner", "Country"], max_pages=max_pages):
        partners.get(a["BusinessPartner"], {}).setdefault("Country", a.get("Country", ""))
    counts["business_partners"] = _write(out / "business_partners.csv", FILES["business_partners"], partners.values())

    for name in ("deliveries", "billing_items"):
        counts[name] = _write(out / f"{name}.csv", FILES[name], [])
    return counts


def _write(path: Path, cols: list[str], rows) -> int:
    n = 0
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: ("" if r.get(c) is None else r.get(c)) for c in cols})
            n += 1
    return n
