"""Load the YAML data contracts and fail early if one is written wrongly."""
from pathlib import Path

import yaml

# Parents come before children so referential checks can run in one pass.
ENTITIES = ("customers", "orders", "payments")
TYPES = {"string": "string", "date": "date", "timestamp": "timestamp", "decimal": "decimal(18,2)"}


def load(folder: str) -> dict:
    contracts = {}
    for entity in ENTITIES:
        contract = yaml.safe_load((Path(folder) / f"{entity}.yml").read_text(encoding="utf-8"))
        validate(contract)
        contracts[entity] = contract
    return contracts


def validate(contract: dict) -> None:
    name, columns = contract["entity"], contract["columns"]
    if contract["key"] not in columns or "updated_at" not in columns:
        raise ValueError(f"{name}: the key column and updated_at must both be declared")
    seen: set = set()
    for column, rule in columns.items():
        if rule["type"] not in TYPES:
            raise ValueError(f"{name}.{column}: unknown type {rule['type']}")
        for source in source_names(column, rule):
            if source in seen:
                raise ValueError(f"{name}: '{source}' is mapped to more than one column")
            seen.add(source)


def source_names(column: str, rule: dict) -> list:
    """The canonical name first, then every approved alias."""
    return [column, *rule.get("aliases", [])]
