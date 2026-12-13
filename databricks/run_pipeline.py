"""Databricks entry point. Same pipeline as local; only the paths differ."""
import sys

root, catalog, schema, demo_days = sys.argv[1:5]
sys.path.insert(0, f"{root}/src")

from pyspark.sql import SparkSession  # noqa: E402

from driftguard import generator, pipeline  # noqa: E402
from driftguard.config import Settings  # noqa: E402

volume = f"/Volumes/{catalog}/{schema}/landing"
for day in range(1, int(demo_days) + 1):  # 0 in normal runs; e.g. 30 to load demo data once
    generator.write_day(volume, day)

report = pipeline.run(
    SparkSession.builder.getOrCreate(),
    Settings(landing=volume, lake=f"{catalog}.{schema}", contracts=f"{root}/contracts",
             snapshot_dir=f"{volume}/_snapshot"),
)
print(report["status"], report["problems"], report["drift"])
if report["status"] != "published":
    raise RuntimeError(f"Publishing held: {report['problems']}")  # marks the job failed so you get alerted
