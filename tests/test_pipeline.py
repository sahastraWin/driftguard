import json
from pathlib import Path

import pytest
import yaml

from driftguard import contracts, generator, pipeline
from driftguard.store import Store


def snapshot(settings):
    return json.loads((Path(settings.snapshot_dir) / "snapshot.json").read_text())


def approve_alias(settings, entity, column, alias):
    path = Path(settings.contracts) / f"{entity}.yml"
    contract = yaml.safe_load(path.read_text())
    contract["columns"][column]["aliases"] = [alias]
    path.write_text(yaml.safe_dump(contract))


def test_end_to_end_quarantine_idempotency_and_drift_healing(spark, settings):
    generator.write_day(settings.landing, 1)
    generator.write_day(settings.landing, 2)
    first = pipeline.run(spark, settings)
    assert first["status"] == "published"
    assert first["quality"]["orders"]["reasons"].keys() >= {
        "below_min:amount", "bad_type:amount", "missing:customer_id",
        "future_date:order_date", "unknown_ref:customer_id", "corrupt_record"}
    good = snapshot(settings)

    store = Store(spark, settings.lake)
    orders = store.read("silver", "orders")
    assert orders.count() == orders.select("order_id").distinct().count()

    # Idempotency: a re-run, and the same file re-sent under another name, change nothing.
    original = next(Path(settings.landing).glob("orders_*01.jsonl"))
    (Path(settings.landing) / "orders_2026-10-01_resend.jsonl").write_bytes(original.read_bytes())
    again = pipeline.run(spark, settings)
    assert again["runs"][0]["new_files"] == 0
    assert snapshot(settings)["totals"] == good["totals"]

    # Drift: the renamed column holds publishing and the last good snapshot stays.
    generator.write_day(settings.landing, 3, drift=True)
    held = pipeline.run(spark, settings)
    assert held["status"] == "held"
    assert snapshot(settings)["totals"] == good["totals"]
    orders_drift = next(e for e in held["drift"] if e["entity"] == "orders")
    assert {"column": "amount", "alias": "order_total"}.items() <= orders_drift["suggestions"][0].items()

    # Healing: approving the alias replays history, no files need to be re-sent.
    approve_alias(settings, "orders", "amount", "order_total")
    healed = pipeline.run(spark, settings)
    assert healed["status"] == "published"
    assert snapshot(settings)["as_of"] == "2026-10-03"


def test_history_keeps_old_city(spark, settings):
    generator.write_day(settings.landing, 1)
    generator.write_day(settings.landing, 2)
    pipeline.run(spark, settings)
    history = Store(spark, settings.lake).read("silver", "customers")
    assert history.where("not is_current").count() > 0
    assert history.where("is_current").count() == history.select("customer_id").distinct().count()


def test_empty_header_only_and_unreadable_files_do_not_crash(spark, settings):
    generator.write_day(settings.landing, 1)
    landing = Path(settings.landing)
    (landing / "orders_2026-10-02.jsonl").write_text("")
    (landing / "payments_2026-10-02.csv").write_text("payment_id,order_id\n")
    (landing / "orders_2026-10-03.jsonl").write_text("this is not json\n")
    (landing / "notes.txt").write_text("ignore me")
    report = pipeline.run(spark, settings)
    assert report["status"] == "held"  # the newest orders delivery is 100% unreadable
    assert "payments: the 2026-10-02 delivery is empty" in report["problems"]


def test_no_data_is_held_not_crashed(spark, settings):
    assert pipeline.run(spark, settings)["status"] == "held"


def test_contract_mistakes_are_rejected():
    with pytest.raises(ValueError):
        contracts.validate({"entity": "x", "key": "id", "columns": {
            "id": {"type": "string"}, "updated_at": {"type": "timestamp", "aliases": ["id"]}}})
