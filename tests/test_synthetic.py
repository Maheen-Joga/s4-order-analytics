from collections import Counter
from datetime import datetime, timezone

import pytest

from s4extract.odata import parse_odata_date
from s4extract.synthetic import FILES, generate, write

AS_OF = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def ds():
    return generate(orders=400, seed=7)


def test_same_seed_same_data():
    assert generate(orders=50, seed=1) == generate(orders=50, seed=1)
    assert generate(orders=50, seed=1) != generate(orders=50, seed=2)


def test_every_document_points_at_a_real_item(ds):
    items = {(i["SalesOrder"], i["SalesOrderItem"]) for i in ds.sales_order_items}
    assert all((d["ReferenceSDDocument"], d["ReferenceSDDocumentItem"]) in items for d in ds.deliveries)
    assert all((b["SalesDocument"], b["SalesDocumentItem"]) in items for b in ds.billing_items)
    customers = {c["BusinessPartner"] for c in ds.business_partners}
    assert all(o["SoldToParty"] in customers for o in ds.sales_orders)


def test_nothing_happens_after_the_cutoff(ds):
    assert all(parse_odata_date(d["ActualGoodsMovementDate"]) <= AS_OF for d in ds.deliveries)
    assert all(parse_odata_date(b["BillingDocumentDate"]) <= AS_OF for b in ds.billing_items)


def test_includes_reextracted_duplicates_with_an_older_timestamp(ds):
    dupes = [k for k, n in Counter(o["SalesOrder"] for o in ds.sales_orders).items() if n > 1]
    assert dupes
    for so in dupes:
        versions = sorted((parse_odata_date(o["LastChangeDateTime"]), o["OverallSDProcessStatus"])
                          for o in ds.sales_orders if o["SalesOrder"] == so)
        assert versions[0][1] == "A" and versions[-1][1] != "A"


def test_rejected_orders_are_never_shipped(ds):
    rejected = {o["SalesOrder"] for o in ds.sales_orders if o["OverallSDDocumentRejectionSts"] == "C"}
    assert rejected
    assert not rejected & {d["ReferenceSDDocument"] for d in ds.deliveries}


def test_exactly_two_planted_header_mismatches():
    ds = generate()  # the default dataset the README describes
    sums = Counter()
    for i in ds.sales_order_items:
        sums[i["SalesOrder"]] += float(i["NetAmount"])
    latest = {o["SalesOrder"]: o for o in ds.sales_orders}
    off = [so for so, o in latest.items() if abs(float(o["TotalNetAmount"]) - sums[so]) > 0.01]
    assert len(off) == 2


def test_write_creates_every_file_with_its_columns(tmp_path, ds):
    counts = write(ds, tmp_path)
    for name, cols in FILES.items():
        header = (tmp_path / f"{name}.csv").read_text(encoding="utf-8").splitlines()[0]
        assert header.split(",") == cols
        assert counts[name] == len(getattr(ds, name))


def test_extracts_at_different_cutoffs_line_up():
    early = generate(orders=300, seed=5, as_of=datetime(2026, 6, 1, tzinfo=timezone.utc))
    late = generate(orders=300, seed=5)
    key = lambda rows, *cols: {tuple(r[c] for c in cols): r for r in rows}  # noqa: E731
    for name, cols in [("deliveries", ("DeliveryDocument",)), ("billing_items", ("BillingDocument",)),
                       ("sales_order_items", ("SalesOrder", "SalesOrderItem"))]:
        a, b = key(getattr(early, name), *cols), key(getattr(late, name), *cols)
        assert a.keys() <= b.keys(), name
        changed = [k for k in a if a[k] != b[k]]
        assert not changed, (name, changed[:3])
    assert len(late.sales_order_items) > len(early.sales_order_items)
    assert all(parse_odata_date(o["CreationDate"]) <= datetime(2026, 6, 1, tzinfo=timezone.utc)
               for o in early.sales_orders)
