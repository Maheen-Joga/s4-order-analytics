"""End to end: generate a small dataset, run dbt build on it, read the marts."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from s4extract.report import build
from s4extract.synthetic import generate, write

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("o2c")
    write(generate(orders=250, seed=3), tmp / "raw")
    db = tmp / "test.duckdb"
    dbt = shutil.which("dbt", path=str(Path(sys.executable).parent)) or shutil.which("dbt")
    # a separate process, so dbt's DuckDB connection is closed before the tests open the file
    res = subprocess.run(
        [dbt, "build", "--project-dir", str(ROOT), "--profiles-dir", str(ROOT),
         "--target-path", str(tmp / "target"), "--vars", f"{{raw_path: '{tmp / 'raw'}'}}"],
        env={**os.environ, "DUCKDB_PATH": str(db)}, capture_output=True, text=True, cwd=ROOT)
    assert res.returncode == 0, res.stdout[-3000:]
    return db


def test_marts_reconcile_with_the_raw_data(warehouse):
    con = duckdb.connect(str(warehouse), read_only=True)
    raw_orders = con.execute("select count(distinct sales_order) from staging.stg_s4__sales_orders").fetchone()[0]
    assert raw_orders == 250
    assert con.execute("select count(*) from marts.fct_sales_orders").fetchone()[0] == 250
    kpi_orders = con.execute("select sum(orders + rejected_orders) from marts.o2c_monthly_kpis").fetchone()[0]
    assert kpi_orders == 250
    pct = con.execute("select min(on_time_delivery_pct), max(on_time_delivery_pct) from marts.o2c_monthly_kpis").fetchone()
    assert 0 <= pct[0] <= pct[1] <= 100


def test_report_renders(warehouse):
    md = build(warehouse, note="test data")
    assert md.startswith("# Order-to-cash report")
    assert "_test data_" in md and "Data-quality warnings: 2" in md
