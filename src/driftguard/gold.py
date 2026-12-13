"""Gold: business tables, plus the JSON snapshot the dashboard reads."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import functions as F


def build(store) -> dict:
    customers = store.read("silver", "customers").where("is_current")
    orders = store.read("silver", "orders")
    payments = store.read("silver", "payments")

    live = orders.where("status != 'cancelled'")
    paid = payments.groupBy("order_id").agg(F.sum("paid_amount").alias("paid"))
    billed = live.join(paid, "order_id", "left").fillna(0, ["paid"]).withColumn(
        "outstanding", F.greatest(F.col("amount") - F.col("paid"), F.lit(0)))

    as_of = orders.agg(F.max("order_date").alias("d")).first().d
    per_customer = billed.groupBy("customer_id").agg(
        F.count(F.lit(1)).alias("orders"),
        F.sum("amount").alias("lifetime_value"),
        F.sum("outstanding").alias("outstanding"),
        F.max("order_date").alias("last_order_date"),
    )
    c360 = (
        customers.join(per_customer, "customer_id", "left")
        .fillna(0, ["orders", "lifetime_value", "outstanding"])
        .withColumn("days_idle", F.datediff(F.lit(as_of), F.col("last_order_date")))
        .withColumn("churn_risk",
                    F.when(F.col("days_idle").isNull() | (F.col("days_idle") > 21), "high")
                    .when(F.col("days_idle") > 10, "medium").otherwise("low"))
        .select("customer_id", "name", "city", "segment", "orders", "lifetime_value",
                "outstanding", "last_order_date", "churn_risk")
    )
    daily = billed.groupBy("order_date").agg(
        F.sum("amount").alias("revenue"), F.count(F.lit(1)).alias("orders"),
        F.sum("outstanding").alias("outstanding"),
    )
    store.overwrite("gold", "customer_360", c360)
    store.overwrite("gold", "daily_revenue", daily)

    c360 = store.read("gold", "customer_360")
    daily = store.read("gold", "daily_revenue")
    totals = daily.agg(F.sum("revenue").alias("revenue"), F.sum("orders").alias("orders"),
                       F.sum("outstanding").alias("outstanding")).first()
    by_city = billed.join(customers.select("customer_id", "city"), "customer_id").groupBy("city").agg(
        F.sum("amount").alias("revenue"))
    by_segment = billed.join(customers.select("customer_id", "segment"), "customer_id").groupBy("segment").agg(
        F.sum("amount").alias("revenue"))

    def rows(df):
        # collect() rather than toJSON(): serverless Spark has no RDD API.
        return json.loads(json.dumps([r.asDict() for r in df.collect()], default=_plain))

    return {
        "as_of": str(as_of),
        "totals": {
            "revenue": float(totals.revenue or 0),
            "orders": int(totals.orders or 0),
            "outstanding": float(totals.outstanding or 0),
            "customers": c360.count(),
            "high_risk_customers": c360.where("churn_risk = 'high'").count(),
        },
        "daily_revenue": rows(daily.orderBy("order_date")),
        "by_city": rows(by_city.orderBy(F.col("revenue").desc())),
        "by_segment": rows(by_segment.orderBy(F.col("revenue").desc())),
        "top_customers": rows(c360.orderBy(F.col("lifetime_value").desc(), "customer_id").limit(10)),
    }


def _plain(value):
    """Decimal and date values to JSON-friendly types."""
    return str(value) if hasattr(value, "isoformat") else float(value)


def write_json(folder: str, name: str, payload: dict) -> None:
    """Write to a temp file then rename, so the dashboard never sees a half-written file."""
    target = Path(folder) / name
    target.parent.mkdir(parents=True, exist_ok=True)
    body = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **payload}
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(body, indent=2), encoding="utf-8")
    os.replace(temp, target)
