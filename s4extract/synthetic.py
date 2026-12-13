"""Seeded order-to-cash data in the shape the S/4HANA OData V2 APIs return.

Field names follow API_BUSINESS_PARTNER, API_SALES_ORDER_SRV, API_OUTBOUND_DELIVERY_SRV and
API_BILLING_DOCUMENT_SRV. Delivery and billing files are header and item flattened into one row
per item. Everything is a string, dates are ``/Date(ms)/`` and amounts are decimal strings,
because that is what lands in a raw zone before any typing happens.

The data is synthetic and says so. It includes the untidy parts a real extract has:
re-extracted orders with an older change timestamp, partial deliveries, late deliveries,
rejected orders, cancelled invoices with a replacement, orders still open at the cut-off,
and two planted orders whose header total disagrees with their items.
"""
from __future__ import annotations

import csv
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .odata import to_odata_date

CUSTOMERS = [
    ("17100001", "Domestic US Customer 1", "US"), ("17100002", "Domestic US Customer 2", "US"),
    ("17100003", "Domestic US Customer 3", "US"), ("17100004", "Domestic US Customer 4", "US"),
    ("17100005", "Domestic US Customer 5", "US"), ("17100006", "Domestic US Customer 6", "US"),
    ("10100001", "Inlandskunde DE 1", "DE"), ("10100002", "Inlandskunde DE 2", "DE"),
    ("10100003", "Inlandskunde DE 3", "DE"), ("10100004", "Inlandskunde DE 4", "DE"),
    ("10100005", "Inlandskunde DE 5", "DE"), ("10100006", "Inlandskunde DE 6", "DE"),
    ("10100007", "Inlandskunde DE 7", "DE"), ("10100008", "Inlandskunde DE 8", "DE"),
    ("10100009", "Inlandskunde DE 9", "DE"), ("10100010", "Inlandskunde DE 10", "DE"),
    ("10401010", "Kunde AT 1", "AT"), ("10401011", "Kunde AT 2", "AT"),
    ("10501010", "Client FR 1", "FR"), ("10601010", "Klant NL 1", "NL"),
]
MATERIALS = [  # material, list price in EUR
    ("TG11", Decimal("12.50")), ("TG12", Decimal("18.00")), ("TG13", Decimal("95.00")),
    ("FG126", Decimal("240.00")), ("FG129", Decimal("410.00")), ("FG228", Decimal("1250.00")),
    ("MZ-FG-C900", Decimal("899.00")), ("MZ-FG-M500", Decimal("349.00")), ("MZ-TG-Y120", Decimal("35.90")),
]
# Real order books are lopsided: a handful of accounts bring most of the value. Weights follow a
# power law over a fixed, mixed ranking of the customers above.
_RANKING = ["10100003", "17100002", "10100007", "10501010", "17100005", "10100001", "10401010", "17100001",
            "10100009", "10601010", "17100004", "10100004", "10100010", "17100006", "10100002", "10401011",
            "10100005", "17100003", "10100006", "10100008"]
CUSTOMER_WEIGHTS = [1 / (_RANKING.index(c) + 1) ** 1.1 for c, _, _ in CUSTOMERS]
USD_PER_EUR = Decimal("1.08")  # pricing only; the warehouse converts with seeds/fx_rates.csv
CENT = Decimal("0.01")

FILES = {
    "business_partners": ["BusinessPartner", "BusinessPartnerFullName", "Country"],
    "sales_orders": ["SalesOrder", "SalesOrderType", "SalesOrganization", "SoldToParty", "CreationDate",
                     "LastChangeDateTime", "RequestedDeliveryDate", "TotalNetAmount", "TransactionCurrency",
                     "OverallSDProcessStatus", "OverallSDDocumentRejectionSts"],
    "sales_order_items": ["SalesOrder", "SalesOrderItem", "Material", "RequestedQuantity",
                          "RequestedQuantityUnit", "NetAmount", "TransactionCurrency"],
    "deliveries": ["DeliveryDocument", "DeliveryDocumentItem", "ReferenceSDDocument", "ReferenceSDDocumentItem",
                   "ActualDeliveryQuantity", "ActualGoodsMovementDate"],
    "billing_items": ["BillingDocument", "BillingDocumentItem", "SalesDocument", "SalesDocumentItem",
                      "BillingDocumentDate", "NetAmount", "TransactionCurrency", "BillingDocumentIsCancelled"],
}


@dataclass
class Dataset:
    business_partners: list[dict] = field(default_factory=list)
    sales_orders: list[dict] = field(default_factory=list)
    sales_order_items: list[dict] = field(default_factory=list)
    deliveries: list[dict] = field(default_factory=list)
    billing_items: list[dict] = field(default_factory=list)


def _d(x: Decimal) -> str:
    return str(x.quantize(CENT, rounding=ROUND_HALF_UP))


def generate(orders: int = 1200, seed: int = 42,
             start: datetime = datetime(2025, 1, 1, tzinfo=timezone.utc),
             end: datetime = datetime(2026, 12, 1, tzinfo=timezone.utc),
             as_of: datetime | None = None) -> Dataset:
    """Orders are created between ``start`` and ``end``; the extract shows what existed at ``as_of``.

    Every order draws from its own random stream and gets document numbers derived from its
    position, so two extracts with the same seed and different ``as_of`` agree on every document
    they both contain. That's what lets an incremental load be tested against a full one.
    """
    as_of = as_of or end
    ds = Dataset(business_partners=[
        {"BusinessPartner": c, "BusinessPartnerFullName": n, "Country": k} for c, n, k in CUSTOMERS])
    span = (end - start).days
    planted = set(random.Random(f"{seed}-planted").sample(range(orders), 2))

    for i in range(orders):
        rnd = random.Random(f"{seed}-{i}")
        so = str(1000000 + i)
        cust, _, country = rnd.choices(CUSTOMERS, weights=CUSTOMER_WEIGHTS)[0]
        usd = country == "US"
        currency, org = ("USD", "1710") if usd else ("EUR", "1010")
        # a little Q4 seasonality: draw twice and keep the later date some of the time
        day = rnd.randrange(span)
        later = rnd.randrange(span)
        if rnd.random() < 0.15:
            day = max(day, later)
        created = start + timedelta(days=day, hours=rnd.randrange(7, 18), minutes=rnd.randrange(60))
        requested = created + timedelta(days=rnd.randint(5, 21))
        rejected = rnd.random() < 0.04
        stale_copy = rnd.random() < 0.03
        offset = rnd.choices([-3, -2, -1, 0, 1, 2, 3, 6, 9], weights=[10, 15, 20, 40, 5, 3, 2, 3, 2])[0]

        items, total = [], Decimal(0)
        for n in range(rnd.randint(1, 4)):
            mat, price = rnd.choice(MATERIALS)
            qty = rnd.randint(1, 50)
            unit = price * (USD_PER_EUR if usd else 1) * Decimal(rnd.uniform(0.92, 1.05))
            net = (unit * qty).quantize(CENT, rounding=ROUND_HALF_UP)
            total += net
            items.append({"SalesOrder": so, "SalesOrderItem": str((n + 1) * 10), "Material": mat,
                          "RequestedQuantity": str(qty), "RequestedQuantityUnit": "PC",
                          "NetAmount": _d(net), "TransactionCurrency": currency})

        # Draw the order's whole future first, then cut it at as_of.
        ship_day = max(created.date() + timedelta(days=1), requested.date() + timedelta(days=offset))
        events = []  # (item index, split index, part, goods issue, bill date, cancelled)
        for n, it in enumerate(items):
            qty = int(it["RequestedQuantity"])
            split = qty >= 2 and rnd.random() <= 0.08
            for k, part in enumerate([qty // 2, qty - qty // 2] if split else [qty]):
                d = ship_day + timedelta(days=k * rnd.randint(4, 10))
                gi = datetime(d.year, d.month, d.day, rnd.randrange(6, 20), rnd.randrange(60), tzinfo=timezone.utc)
                events.append((n, k, part, gi, gi + timedelta(days=rnd.randint(0, 3)), rnd.random() < 0.01))

        if created > as_of:
            continue  # not created yet at this cut-off
        ds.sales_order_items += items

        shipped = [0] * len(items)
        billed_parts = [0] * len(items)
        last_change = created
        for n, k, part, gi, bill_date, cancelled in ([] if rejected else events):
            if gi > as_of:
                continue
            it = items[n]
            ds.deliveries.append({"DeliveryDocument": str(80000000 + i * 10 + n * 2 + k), "DeliveryDocumentItem": "10",
                                  "ReferenceSDDocument": so, "ReferenceSDDocumentItem": it["SalesOrderItem"],
                                  "ActualDeliveryQuantity": str(part), "ActualGoodsMovementDate": to_odata_date(gi)})
            shipped[n] += part
            last_change = max(last_change, gi)
            if bill_date > as_of:
                continue
            amount = (Decimal(it["NetAmount"]) * part / int(it["RequestedQuantity"])).quantize(CENT, rounding=ROUND_HALF_UP)
            doc = 90000000 + i * 20 + n * 4 + k * 2
            ds.billing_items.append({"BillingDocument": str(doc), "BillingDocumentItem": "10",
                                     "SalesDocument": so, "SalesDocumentItem": it["SalesOrderItem"],
                                     "BillingDocumentDate": to_odata_date(bill_date), "NetAmount": _d(amount),
                                     "TransactionCurrency": currency,
                                     "BillingDocumentIsCancelled": "true" if cancelled else "false"})
            last_change = max(last_change, bill_date)
            billed_parts[n] += part
            if cancelled:  # cancelled invoice, re-issued two days later
                reissue = bill_date + timedelta(days=2)
                if reissue <= as_of:
                    ds.billing_items.append({**ds.billing_items[-1], "BillingDocument": str(doc + 1),
                                             "BillingDocumentDate": to_odata_date(reissue),
                                             "BillingDocumentIsCancelled": "false"})
                    last_change = max(last_change, reissue)
                else:
                    billed_parts[n] -= part

        qtys = [int(it["RequestedQuantity"]) for it in items]
        if rejected:
            status, rejection = "C", "C"
        elif shipped == qtys and billed_parts == qtys:
            status, rejection = "C", ""
        else:
            status, rejection = ("B" if any(shipped) else "A"), ""

        header_total = total + (Decimal("50.00") if i in planted else 0)
        header = {"SalesOrder": so, "SalesOrderType": "OR", "SalesOrganization": org, "SoldToParty": cust,
                  "CreationDate": to_odata_date(created.replace(hour=0, minute=0)),
                  "LastChangeDateTime": to_odata_date(min(last_change + timedelta(minutes=5), as_of)),
                  "RequestedDeliveryDate": to_odata_date(requested.replace(hour=0, minute=0)),
                  "TotalNetAmount": _d(header_total), "TransactionCurrency": currency,
                  "OverallSDProcessStatus": status, "OverallSDDocumentRejectionSts": rejection}
        if status != "A" and stale_copy:  # an older copy from an earlier delta load
            ds.sales_orders.append({**header, "OverallSDProcessStatus": "A",
                                    "LastChangeDateTime": to_odata_date(created + timedelta(minutes=1))})
        ds.sales_orders.append(header)

    random.Random(f"{seed}-order").shuffle(ds.sales_orders)  # extracts are not ordered
    return ds


def write(ds: Dataset, out: Path) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, cols in FILES.items():
        rows = getattr(ds, name)
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
        counts[name] = len(rows)
    return counts
