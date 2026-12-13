"""Detect schema drift and suggest how to map the new column names."""
import json
from difflib import SequenceMatcher

from pyspark.sql import functions as F

from .contracts import TYPES, source_names


def _type_fit(store, entity: str, file_name: str, column: str, rule: dict) -> float:
    """Share of the unknown column's values that satisfy the target column's type and allowed list."""
    df = store.read("bronze", entity).where(F.col("_source_file") == file_name)
    if column not in df.columns:
        return 0.0
    df = df.where(F.col(column).isNotNull()).limit(200)
    ok = F.expr(f"try_cast(`{column}` as {TYPES[rule['type']]})").isNotNull()
    if "allowed" in rule:
        ok = F.lower(F.col(column)).isin(rule["allowed"])
    if "pattern" in rule:
        ok = F.col(column).rlike(rule["pattern"])
    row = df.agg(F.avg(ok.cast("int")).alias("fit")).first()
    return float(row.fit or 0.0)


def detect(store, contracts: dict) -> list:
    """Looks at the newest file of each entity."""
    if not store.exists("meta", "ingest_log"):
        return []
    log = store.read("meta", "ingest_log").where("status = 'loaded'").collect()
    events = []
    for entity, contract in contracts.items():
        files = [r for r in log if r.entity == entity]
        if not files:
            continue
        newest = max(files, key=lambda r: (r.delivery_date, r.ingested_at))
        present = set(json.loads(newest.columns))
        columns = contract["columns"]
        known = {n for c, r in columns.items() for n in source_names(c, r)}
        unknown = sorted(present - known)
        missing = [c for c, r in columns.items() if not present & set(source_names(c, r))]
        if not unknown and not missing:
            continue
        suggestions = []
        for target in missing:
            scored = []
            for candidate in unknown:
                fit = _type_fit(store, entity, newest.file_name, candidate, columns[target])
                name = SequenceMatcher(None, candidate, target).ratio()
                scored.append((round(0.5 * fit + 0.5 * name, 2), candidate))
            if scored:
                score, candidate = max(scored)
                suggestions.append({"column": target, "alias": candidate, "confidence": score})
        events.append({"entity": entity, "file": newest.file_name, "missing": missing,
                       "unknown": unknown, "suggestions": suggestions})
    return events
