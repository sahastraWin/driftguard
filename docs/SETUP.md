# Setup and usage

All commands are PowerShell, run from `D:\data-engineer` unless stated.

## 1. What you need
Already on your PC: Docker Desktop, Git, Node.js, Python, VS Code. **You do not need to install Java, Spark or Hadoop**:
they run inside the Docker image. The Databricks CLI is only needed for deployment (see DEPLOY.md).

## 2. First run
1. Start **Docker Desktop** and wait until it says the engine is running.
2. Build the image (several minutes the first time, seconds afterwards):
   ```powershell
   docker compose build
   ```
3. Run the tests:
   ```powershell
   docker compose run --rm pipeline test
   ```
4. Generate 30 days of data and process it:
   ```powershell
   docker compose run --rm pipeline demo
   ```
5. Start the dashboard and open http://localhost:3000
   ```powershell
   npm --prefix dashboard install
   ```
   ```powershell
   npm --prefix dashboard run dev
   ```

## 3. Demo: a renamed column
1. Show the dashboard: gate open.
2. The source team renames `amount` to `order_total`:
   ```powershell
   docker compose run --rm pipeline generate --day 31 --drift
   ```
   ```powershell
   docker compose run --rm pipeline run
   ```
3. Refresh. The gate is closed, the old numbers are still shown, and a mapping is suggested.
4. Check that the suggestion really means the same thing, then approve it: in `contracts/orders.yml` change the
   `amount` line to `amount: {type: decimal, required: true, min: 0.01, aliases: [order_total]}` and run again.
5. Refresh. The gate is open and day 31 is included, without resending any file.

To repeat the demo, remove the `aliases` entry again and rerun step 4 of section 2.

## 4. Commands
| Command (after `docker compose run --rm pipeline`) | What it does |
|---|---|
| `demo --days 30` | reset, generate days, run |
| `generate --day N` | add one day of source files (1 to 70) |
| `run` | process new files |
| `reset` | delete generated files and local tables |
| `test` | run tests |

Exit code 2 from `run` means "held by the quality gate", not a crash.

## 5. Where things are
| Path | Contents |
|---|---|
| `contracts/` | the rules for each source |
| `src/driftguard/bronze.py` | raw ingestion |
| `src/driftguard/silver.py` | validation, quarantine, SCD2 |
| `src/driftguard/gold.py` | business tables and snapshot |
| `src/driftguard/pipeline.py` | run order and quality gate |
| `data/landing/` | incoming files (not committed) |
| `dashboard/` | Next.js site |

## 6. Troubleshooting
| Problem | Fix |
|---|---|
| `failed to connect to the docker API` | Docker Desktop is not running |
| Run is killed or very slow | Give Docker at least 6 GB of memory |
| `Another pipeline run is in progress` | Wait for the other run to finish |
| Dashboard shows no data | Run `demo`, then refresh |
| Port 3000 in use | `npm --prefix dashboard run dev -- -p 3001` |
