"""One pipeline run: ingest -> validate -> quality gate -> publish."""
import contextlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import bronze, contracts as contract_loader, drift, gold, silver
from .store import Store

RUN_SCHEMA = "run_id string, finished_at string, status string, new_files long, rejected long, valid long"


def quality_gate(contracts: dict, stats: dict) -> list:
    """Reasons to hold publishing. An empty list means the data is good enough to show people."""
    problems = []
    for entity, contract in contracts.items():
        s = stats[entity]
        if s["latest_delivery"] is None:
            problems.append(f"{entity}: no data received yet")
        elif s["latest_reject_rate"] > contract["max_reject_rate"]:
            problems.append(
                f"{entity}: {s['latest_reject_rate']:.0%} of the {s['latest_delivery']} delivery failed "
                f"the contract (limit {contract['max_reject_rate']:.0%})")
    return problems


def empty_deliveries(store) -> list:
    """An empty newest file leaves no rows to reject, so it needs its own check."""
    if not store.exists("meta", "ingest_log"):
        return []
    newest: dict = {}
    for row in store.read("meta", "ingest_log").collect():
        current = newest.get(row.entity)
        if current is None or (row.delivery_date, row.ingested_at) > (current.delivery_date, current.ingested_at):
            newest[row.entity] = row
    return [f"{e}: the {r.delivery_date} delivery is empty" for e, r in sorted(newest.items()) if r.status == "empty"]


@contextlib.contextmanager
def single_writer(store):
    """Stops two local runs writing at once. On Databricks the job's max_concurrent_runs does this."""
    if store.is_catalog:
        yield
        return
    import fcntl  # Linux only: local runs happen inside Docker

    Path(store.lake).mkdir(parents=True, exist_ok=True)
    with open(Path(store.lake) / ".lock", "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another pipeline run is in progress. Try again when it finishes.")
        yield


def run(spark, settings) -> dict:
    contracts = contract_loader.load(settings.contracts)  # fail fast on a broken contract
    store = Store(spark, settings.lake)
    with single_writer(store):
        new_files = bronze.ingest(spark, store, settings)
        stats = silver.build(spark, store, contracts)
        events = drift.detect(store, contracts)
        problems = quality_gate(contracts, stats) + empty_deliveries(store)

        status = "held" if problems else "published"
        if not problems:
            gold.write_json(settings.snapshot_dir, "snapshot.json", gold.build(store))

        entry = (uuid.uuid4().hex[:8], datetime.now(timezone.utc).isoformat(timespec="seconds"), status,
                 new_files, sum(s["rejected"] for s in stats.values()), sum(s["valid"] for s in stats.values()))
        store.append("meta", "run_log", spark.createDataFrame([entry], RUN_SCHEMA))
        history = [r.asDict() for r in
                   store.read("meta", "run_log").orderBy("finished_at", ascending=False).limit(10).collect()]

        report = {"status": status, "problems": problems, "quality": stats, "drift": events, "runs": history}
        gold.write_json(settings.snapshot_dir, "status.json", report)
    return report
