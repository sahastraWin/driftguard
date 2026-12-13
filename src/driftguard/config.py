"""Settings come from environment variables so the same code runs in Docker and on Databricks."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    landing: str       # folder where source systems drop files
    lake: str          # a folder (local Delta) or "catalog.schema" (Databricks Unity Catalog)
    contracts: str
    snapshot_dir: str  # where the dashboard JSON is written

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            landing=os.getenv("DG_LANDING", "data/landing"),
            lake=os.getenv("DG_LAKE", "lakehouse"),
            contracts=os.getenv("DG_CONTRACTS", "contracts"),
            snapshot_dir=os.getenv("DG_SNAPSHOT_DIR", "dashboard/public/data"),
        )
