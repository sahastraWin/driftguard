"""Bronze: copy every delivered file into Delta exactly as received (all text), once."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import functions as F

from .contracts import ENTITIES

FILE_PATTERN = re.compile(r"^(?P<entity>[a-z]+)_(?P<date>\d{4}-\d{2}-\d{2}).*\.(csv|json|jsonl)$")
LOG_SCHEMA = (
    "file_hash string, file_name string, entity string, delivery_date string, "
    "columns string, row_count long, status string, ingested_at string"
)
CORRUPT = "_corrupt_record"


def normalise(column: str) -> str:
    """'Order Total ' -> 'order_total'. Delta rejects several characters in column names."""
    return re.sub(r"[^a-z0-9]+", "_", column.strip().lower()).strip("_") or "unnamed"


def read_raw(spark, path: Path, file_format: str):
    reader = spark.read
    if file_format == "csv":
        df = reader.option("header", True).option("multiLine", True).option("escape", '"').csv(str(path))
    else:
        df = reader.option("primitivesAsString", True).option("columnNameOfCorruptRecord", CORRUPT).json(str(path))
        if df.columns == [CORRUPT]:  # not one readable line: Spark refuses to query this shape
            df = spark.read.text(str(path)).toDF(CORRUPT)
    names, used = [], set()
    for original in df.columns:
        name = CORRUPT if original == CORRUPT else normalise(original)
        while name in used:  # two headers can collapse to the same name
            name += "_dup"
        used.add(name)
        names.append(name)
    df = df.toDF(*names)
    return df.select([F.col(c).cast("string").alias(c) for c in df.columns])


def ingest(spark, store, settings) -> int:
    """Returns the number of new files ingested."""
    known = set()
    if store.exists("meta", "ingest_log"):
        known = {r.file_hash for r in store.read("meta", "ingest_log").select("file_hash").collect()}

    new_files = 0
    for path in sorted(Path(settings.landing).glob("*")):
        match = FILE_PATTERN.match(path.name)
        if not match or match["entity"] not in ENTITIES:
            if path.is_file():
                print(f"[bronze] ignored (unexpected file name): {path.name}")
            continue
        # Hash the content, so a re-sent file is skipped even under a new name.
        digest = hashlib.sha256(match["entity"].encode() + path.read_bytes()).hexdigest()
        if digest in known:
            continue

        entity, columns, rows, status = match["entity"], [], 0, "empty"
        if path.stat().st_size > 0:
            df = read_raw(spark, path, "csv" if path.suffix == ".csv" else "json")
            columns = [c for c in df.columns if c != CORRUPT]
            rows = df.count()
            if rows:
                status = "loaded"
                df = (
                    df.withColumn("_source_file", F.lit(path.name))
                    .withColumn("_delivery_date", F.lit(match["date"]))
                    .withColumn("_ingested_at", F.current_timestamp())
                )
                store.append("bronze", entity, df)

        # Logged after the data write: a crash in between means a re-load, which silver de-duplicates.
        log = spark.createDataFrame(
            [(digest, path.name, entity, match["date"], json.dumps(columns), rows, status,
              datetime.now(timezone.utc).isoformat())],
            LOG_SCHEMA,
        )
        store.append("meta", "ingest_log", log)
        known.add(digest)
        new_files += 1
        print(f"[bronze] {path.name}: {rows} rows ({status})")
    return new_files
