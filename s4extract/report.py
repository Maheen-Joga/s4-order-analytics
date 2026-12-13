"""Write the order-to-cash KPIs from the warehouse as a Markdown report."""
from __future__ import annotations

from pathlib import Path


def _eur(x) -> str:
    return "–" if x is None else f"€{float(x):,.0f}"


def _num(x, suffix="") -> str:
    return "–" if x is None else f"{float(x):.1f}{suffix}"


def build(db: Path, months: int = 6, note: str | None = None) -> str:
    import duckdb

    con = duckdb.connect(str(db), read_only=True)
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    (orders, value, on_time, o2c, open_orders), = q("""
        select count(*) filter (where not is_rejected),
               sum(net_amount_eur) filter (where not is_rejected),
               100.0 * count(*) filter (where is_on_time and not is_rejected)
                     / nullif(count(*) filter (where is_fully_delivered and not is_rejected), 0),
               avg(order_to_cash_days) filter (where not is_rejected),
               count(*) filter (where not is_rejected and not is_fully_billed)
        from marts.fct_sales_orders""")
    (first, last), = q("select min(order_month), max(order_month) from marts.o2c_monthly_kpis")
    rows = q(f"""select order_month, orders, order_value_eur, on_time_delivery_pct, avg_order_to_cash_days, open_orders
                 from marts.o2c_monthly_kpis order by order_month desc limit {int(months)}""")
    backlog = q("""select customer_name, sum(open_orders), sum(unbilled_eur)
                   from marts.o2c_open_backlog group by 1 order by 3 desc limit 5""")
    warn = q("""select count(*) from marts.fct_sales_orders where abs(header_net_amount - net_amount) > 0.01""")[0][0]

    lines = [
        "# Order-to-cash report",
        "",
        f"Orders created {first:%b %Y} to {last:%b %Y}. Amounts in EUR.",
        *([f"_{note}_"] if note else []),
        "",
        "| Orders | Order value | On-time delivery | Avg. order to cash | Open orders |",
        "|---:|---:|---:|---:|---:|",
        f"| {orders:,} | {_eur(value)} | {_num(on_time, ' %')} | {_num(o2c, ' days')} | {open_orders:,} |",
        "",
        f"## Last {len(rows)} months",
        "",
        "| Month | Orders | Order value | On-time | Order to cash | Open |",
        "|---|---:|---:|---:|---:|---:|",
        *[f"| {m:%b %Y} | {n} | {_eur(v)} | {_num(ot, ' %')} | {_num(d, ' days')} | {op} |" for m, n, v, ot, d, op in rows],
        "",
        "## Largest unbilled backlog",
        "",
        "| Customer | Open orders | Unbilled |",
        "|---|---:|---:|",
        *[f"| {c} | {n} | {_eur(v)} |" for c, n, v in backlog],
        "",
        f"Data-quality warnings: {warn} order(s) with a header total that differs from their items.",
        "",
    ]
    return "\n".join(lines)
