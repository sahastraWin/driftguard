<div align="center">

# DriftGuard

### A self-healing ERP + CRM lakehouse that refuses to publish numbers it can't trust

[![CI](https://github.com/sahastraWin/driftguard/actions/workflows/ci.yml/badge.svg)](https://github.com/sahastraWin/driftguard/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PySpark](https://img.shields.io/badge/PySpark-4.1-E25A1C?logo=apachespark&logoColor=white)
![Delta Lake](https://img.shields.io/badge/Delta_Lake-4.1-00ADD4)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)

[The problem](#the-problem) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Design decisions](#design-decisions) · [Docs](#documentation)

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img alt="DriftGuard dashboard with the quality gate open, showing revenue and daily trend" src="docs/images/dashboard-light.png" width="900">
</picture>

</div>

<br>

## The problem

Dashboards rarely break loudly. A source team renames `amount` to `order_total`, resends a file, or ships half-empty rows,
and the revenue chart is quietly wrong for a week.

**DriftGuard notices first.** It keeps the last trustworthy numbers live, says exactly what broke, suggests a fix,
and after a person approves it, replays history so nothing has to be sent again.

<div align="center">
  <img alt="Quality gate closed: publishing held, with a suggested column mapping" src="docs/images/gate-closed.png" width="900">
  <br>
  <sub>A renamed column closes the gate and suggests the mapping.</sub>
</div>

## One demo run at a glance

| Files ingested | Rows received | Rows kept | Rows quarantined, with reasons |
|:---:|:---:|:---:|:---:|
| **90** | **5,310** | **4,494** | **272** |

<sub>30 days of synthetic data. The remaining rows are older versions and duplicates, removed on purpose.</sub>

## How it works

```mermaid
flowchart LR
    SRC["CRM and ERP files<br/>CSV · JSON Lines"] --> BR

    subgraph LAKE["Delta Lakehouse"]
        BR[("Bronze<br/>raw, each file once")] --> SI[("Silver<br/>typed · de-duplicated · SCD2")]
        SI --> QU[("Quarantine<br/>rows + reasons")]
    end

    CT["YAML data contracts"] --> SI
    SI --> GATE{"Quality gate"}
    GATE -->|pass| GOLD[("Gold<br/>business tables")] --> WEB["Next.js dashboard"]
    GATE -->|fail| HOLD["Hold last good snapshot<br/>+ suggest a mapping"]
    HOLD --> HUMAN["Person approves"] --> CT
```

| Layer | What happens | Code |
|---|---|---|
| **Bronze** | Every delivery is stored as received, identified by a content hash | [`bronze.py`](src/driftguard/bronze.py) |
| **Silver** | Contract checks, typing, latest-version de-duplication, customer history | [`silver.py`](src/driftguard/silver.py) |
| **Gold** | Customer 360, daily revenue, churn risk | [`gold.py`](src/driftguard/gold.py) |
| **Gate** | Publishes only if the latest delivery passes | [`pipeline.py`](src/driftguard/pipeline.py) |

## When things go wrong

| Situation | What DriftGuard does |
|---|---|
| The same file arrives twice, even renamed | Skips it |
| A column is renamed | Holds publishing and suggests the mapping |
| Too many bad rows in the latest delivery | Keeps the last good dashboard live |
| The newest file is empty or unreadable | Holds publishing instead of crashing |
| An order arrives before its customer | Quarantines it, then recovers it on a later run |
| Two local runs start together | The second one stops with a clear message |

## Quick start

You need **Docker** and **Node.js**. Java and Spark run inside the container.

```bash
# 1. Build and test
docker compose build
docker compose run --rm pipeline test

# 2. Generate 30 days of data and process it
docker compose run --rm pipeline demo

# 3. Open the dashboard at http://localhost:3000
npm --prefix dashboard install
npm --prefix dashboard run dev
```

### Break it on purpose

```bash
docker compose run --rm pipeline generate --day 31 --drift   # rename a column
docker compose run --rm pipeline run                         # watch the gate close
```

Approve the suggested alias in [`contracts/orders.yml`](contracts/orders.yml):

```yaml
amount: {type: decimal, required: true, min: 0.01, aliases: [order_total]}
```

Run the pipeline again. The gate opens and day 31 is included.

## Data contracts

Rules live in plain YAML, so changing them needs a review, not a rewrite.

```yaml
entity: orders
key: order_id
max_reject_rate: 0.25          # hold publishing above this
columns:
  order_id:    {type: string,  required: true}
  customer_id: {type: string,  required: true, references: customers}
  amount:      {type: decimal, required: true, min: 0.01}
  status:      {type: string,  required: true, allowed: [placed, shipped, delivered, cancelled]}
```

<sub>Shortened. The full contracts are in [`contracts/`](contracts).</sub>

## Design decisions

<details>
<summary><b>Why is silver rebuilt from all of bronze each run?</b></summary>
<br>
Re-runs give the same answer, and fixing a contract or receiving a late customer repairs old rows automatically.
The cost is that it won't scale to very large volumes; incremental loads with <code>MERGE</code> are the next step.
</details>

<details>
<summary><b>Why quarantine instead of dropping bad rows?</b></summary>
<br>
Dropped rows make money figures silently wrong and destroy the evidence the source team needs.
</details>

<details>
<summary><b>Why doesn't the pipeline apply the mapping by itself?</b></summary>
<br>
A similar name and matching type don't prove the meaning is the same. <code>order_total</code> could include tax.
A person decides.
</details>

<details>
<summary><b>Why a static dashboard?</b></summary>
<br>
It reads a published snapshot, so it needs no running warehouse, holds no secrets and can be hosted for free.
</details>

## Project structure

```text
driftguard/
├── contracts/          # rules for each source
├── src/driftguard/     # bronze, silver, gold, drift detection, quality gate
├── tests/              # end-to-end tests
├── dashboard/          # Next.js static site
├── databricks/         # Databricks job entry point
├── databricks.yml      # Asset Bundle: job, schema and volume as code
└── .github/workflows/  # CI and manual deployment
```

## Status and roadmap

- [x] Local lakehouse with PySpark and Delta Lake in Docker
- [x] Contracts, quarantine, SCD Type 2, drift detection, quality gate
- [x] Tests and CI
- [ ] Run the included Asset Bundle on a Databricks workspace
- [ ] Incremental processing with Auto Loader and `MERGE`
- [ ] Azure Data Lake Storage as the landing zone

## Documentation

| Guide | Contents |
|---|---|
| [Setup and usage](docs/SETUP.md) | Commands, project layout, troubleshooting |
| [Deployment](docs/DEPLOY.md) | GitHub, Vercel and Databricks Free Edition |

<details>
<summary>See the full dashboard</summary>
<br>
<img alt="Full dashboard: revenue, rankings, top customers, data quality and run history" src="docs/images/dashboard-full.png" width="900">
</details>

<br>

<div align="center">
  <sub>All data is synthetic · Built by <a href="https://github.com/sahastraWin">sahastraWin</a></sub>
</div>
