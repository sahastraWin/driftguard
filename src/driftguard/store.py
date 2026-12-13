"""One small storage interface, two backends: Delta folders locally, Unity Catalog tables on Databricks."""
from pathlib import Path


class Store:
    def __init__(self, spark, lake: str):
        self.spark = spark
        self.lake = lake
        self.is_catalog = "/" not in lake and "\\" not in lake and lake.count(".") == 1

    def _target(self, layer: str, name: str) -> str:
        if self.is_catalog:
            return f"{self.lake}.{layer}_{name}"
        return str(Path(self.lake) / layer / name)

    def exists(self, layer: str, name: str) -> bool:
        target = self._target(layer, name)
        if self.is_catalog:
            return self.spark.catalog.tableExists(target)
        return (Path(target) / "_delta_log").is_dir()

    def read(self, layer: str, name: str):
        target = self._target(layer, name)
        if self.is_catalog:
            return self.spark.table(target)
        return self.spark.read.format("delta").load(target)

    def append(self, layer: str, name: str, df) -> None:
        # mergeSchema lets bronze accept new source columns instead of crashing.
        self._write(df.write.mode("append").option("mergeSchema", "true"), layer, name)

    def overwrite(self, layer: str, name: str, df) -> None:
        self._write(df.write.mode("overwrite").option("overwriteSchema", "true"), layer, name)

    def _write(self, writer, layer: str, name: str) -> None:
        writer = writer.format("delta")
        target = self._target(layer, name)
        if self.is_catalog:
            writer.saveAsTable(target)
        else:
            writer.save(target)
