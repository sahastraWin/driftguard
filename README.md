# DriftGuard

**A self-healing ERP + CRM lakehouse that refuses to publish numbers it cannot trust.**

Source teams rename columns, resend files and ship bad rows. DriftGuard catches that before it reaches a dashboard,
explains what broke, and recovers from history once a human approves the fix.

```mermaid
flowchart LR
  A[CRM and ERP files] --> B[Bronze: raw, every file once]
  C[YAML data contracts] --> S
  B --> S[Silver: typed, de-duplicated, SCD2]
  S --> Q[Quarantine with reasons]
  S --> G{Quality gate}
  G -- pass --> D[Gold tables + snapshot] --> W[Next.js dashboard]
  G -- fail --> H[Hold last good snapshot + drift suggestion] --> T[Human reviews and approves] --> C
```

## Features
- **Idempotent ingestion**: files are identified by content hash, so a resend changes nothing.
- **Data contracts** in YAML: types, required fields, allowed values, ranges, referential checks.
- **Quarantine, not deletion**: every rejected row is kept with its reasons.
- **Customer history (SCD Type 2)** and latest-version de-duplication for orders and payments.
- **Quality gate**: if too much of the latest delivery fails, the previous good snapshot stays live.
- **Schema drift detection** with a suggested column mapping, applied only after a person approves it.
- One codebase for local Docker (PySpark + Delta Lake) and Databricks (Asset Bundle).

## Quick start
```
docker compose build
docker compose run --rm pipeline demo
cd dashboard
npm install
npm run dev
```

## Documentation
- [Setup and usage](docs/SETUP.md)
- [Deployment](docs/DEPLOY.md)

## Honest limits
- Data is synthetic.
- Silver is rebuilt from all of bronze on each run. It is simple and repeatable, and fine at this size;
  large volumes would need incremental processing (Auto Loader and `MERGE`).
- Each file is assumed to fit comfortably on one small cluster.
