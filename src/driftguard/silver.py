"""Silver: apply the contract. Good rows are typed and de-duplicated, bad rows are quarantined with reasons.

Silver is rebuilt from all of bronze on every run. That is deliberate: when a contract is fixed or a
late customer arrives, previously rejected rows heal automatically and re-runs give the same answer.
"""
from pyspark.sql import Window
from pyspark.sql import functions as F

from .bronze import CORRUPT
from .contracts import TYPES, source_names

META = ["_source_file", "_delivery_date", "_ingested_at"]


def _raw_value(bronze_columns: list, column: str, rule: dict):
    """First non-blank value among the canonical name and its approved aliases."""
    present = [F.when(F.trim(F.col(n)) != "", F.trim(F.col(n)))
               for n in source_names(column, rule) if n in bronze_columns]
    value = F.coalesce(*present) if present else F.lit(None).cast("string")
    if "allowed" in rule:
        value = F.lower(value)
    return value


def validate(bronze, contract: dict, parent_keys: dict):
    """Returns every bronze row with typed columns and a 'reasons' array (empty means valid)."""
    columns = contract["columns"]
    raw_struct = F.to_json(F.struct(*[F.col(c) for c in bronze.columns if c not in META]))
    df = bronze.select(
        *META,
        raw_struct.alias("_raw"),
        (F.col(CORRUPT).isNotNull() if CORRUPT in bronze.columns else F.lit(False)).alias("_corrupt"),
        *[_raw_value(bronze.columns, c, r).alias(f"_s_{c}") for c, r in columns.items()],
    )
    df = df.select("*", *[F.expr(f"try_cast(`_s_{c}` as {TYPES[r['type']]})").alias(c) for c, r in columns.items()])

    for column, rule in columns.items():
        if "references" in rule:
            parent = rule["references"]
            keys = parent_keys[parent].select(F.col("key").alias(f"_k_{column}"), F.lit(True).alias(f"_found_{column}"))
            df = df.join(keys, df[column] == keys[f"_k_{column}"], "left").drop(f"_k_{column}")

    checks = [F.when(F.col("_corrupt"), F.lit("corrupt_record"))]
    for column, rule in columns.items():
        raw, typed = F.col(f"_s_{column}"), F.col(column)
        if rule.get("required"):
            checks.append(F.when(raw.isNull(), F.lit(f"missing:{column}")))
        checks.append(F.when(raw.isNotNull() & typed.isNull(), F.lit(f"bad_type:{column}")))
        if "min" in rule:
            checks.append(F.when(typed < F.lit(rule["min"]), F.lit(f"below_min:{column}")))
        if "allowed" in rule:
            checks.append(F.when(~typed.isin(rule["allowed"]), F.lit(f"not_allowed:{column}")))
        if "pattern" in rule:
            checks.append(F.when(~typed.rlike(rule["pattern"]), F.lit(f"bad_format:{column}")))
        if rule.get("not_future"):
            checks.append(F.when(typed > F.date_add(F.current_date(), 1), F.lit(f"future_date:{column}")))
        if "references" in rule:
            checks.append(F.when(typed.isNotNull() & F.col(f"_found_{column}").isNull(), F.lit(f"unknown_ref:{column}")))
    return df.withColumn("reasons", F.array_compact(F.array(*checks)))


def _latest(df, partition: list):
    order = Window.partitionBy(*partition).orderBy(
        F.col("updated_at").desc(), F.col("_delivery_date").desc(), F.col("_ingested_at").desc(), F.col("_raw"))
    return df.withColumn("_rn", F.row_number().over(order)).where("_rn = 1").drop("_rn")


def customer_history(valid, contract: dict):
    """Slowly Changing Dimension type 2: one row per real change, with validity dates."""
    tracked = [c for c in contract["columns"] if c not in ("customer_id", "updated_at")]
    versions = _latest(valid, ["customer_id", "updated_at"])
    ordered = Window.partitionBy("customer_id").orderBy("updated_at")
    changed = (
        versions.withColumn("_hash", F.sha2(F.concat_ws("||", *tracked), 256))
        .withColumn("_prev", F.lag("_hash").over(ordered))
        .where(F.col("_prev").isNull() | (F.col("_prev") != F.col("_hash")))
    )
    return (
        changed.withColumn("valid_from", F.col("updated_at"))
        .withColumn("valid_to", F.lead("updated_at").over(ordered))
        .withColumn("is_current", F.col("valid_to").isNull())
        .select(*contract["columns"], "valid_from", "valid_to", "is_current")
    )


def build(spark, store, contracts: dict) -> dict:
    """Writes silver tables and quarantine. Returns per-entity quality statistics."""
    parent_keys, stats, quarantine = {}, {}, None
    for entity, contract in contracts.items():
        key = contract["key"]
        if not store.exists("bronze", entity):
            parent_keys[entity] = spark.createDataFrame([], "key string")
            stats[entity] = {"received": 0, "valid": 0, "rejected": 0, "duplicates": 0,
                             "latest_delivery": None, "latest_reject_rate": 0.0, "reasons": {}}
            continue

        checked = validate(store.read("bronze", entity), contract, parent_keys)
        good = checked.where(F.size("reasons") == 0)
        bad = checked.where(F.size("reasons") > 0)

        if entity == "customers":
            clean = customer_history(good, contract)
        else:
            clean = _latest(good, [key]).select(*contract["columns"])
        store.overwrite("silver", entity, clean)
        saved = store.read("silver", entity)
        parent_keys[entity] = saved.select(F.col(key).alias("key")).distinct()

        bad_rows = bad.select(F.lit(entity).alias("entity"), "_delivery_date", "_source_file", "reasons", "_raw")
        quarantine = bad_rows if quarantine is None else quarantine.unionByName(bad_rows)

        per_delivery = checked.groupBy("_delivery_date").agg(
            F.count(F.lit(1)).alias("total"),
            F.sum((F.size("reasons") > 0).cast("int")).alias("bad"),
        ).collect()
        received = sum(r.total for r in per_delivery)
        rejected = sum(r.bad for r in per_delivery)
        latest = max(per_delivery, key=lambda r: r._delivery_date)
        reasons = bad.select(F.explode("reasons").alias("reason")).groupBy("reason").count().collect()
        stats[entity] = {
            "received": received,
            "rejected": rejected,
            "valid": saved.count(),
            "duplicates": received - rejected - saved.count(),
            "latest_delivery": latest._delivery_date,
            "latest_reject_rate": round(latest.bad / latest.total, 4),
            "reasons": {r.reason: r["count"] for r in sorted(reasons, key=lambda r: -r["count"])},
        }

    if quarantine is not None:
        store.overwrite("quarantine", "rejected_rows", quarantine)
    return stats
