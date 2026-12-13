# Deployment

Free tiers change. Check each service's current terms before you sign up.

## A. GitHub
1. Create an empty repository named `driftguard` at https://github.com/new (no README).
2. In PowerShell:
   ```powershell
   git init -b main
   ```
   ```powershell
   git add .
   ```
   ```powershell
   git commit -m "DriftGuard: self-healing ERP and CRM lakehouse"
   ```
   ```powershell
   git remote add origin https://github.com/sahastraWin/driftguard.git
   ```
   ```powershell
   git push -u origin main
   ```
3. Open the **Actions** tab. The `CI` workflow runs the tests and builds the dashboard.

## B. Dashboard on Vercel
1. Sign in at https://vercel.com with GitHub and choose the **Hobby** plan (personal, non-commercial use only).
2. **Add New > Project**, import `driftguard`.
3. Set **Root Directory** to `dashboard`. Keep the other defaults and deploy.

The site is static and reads `dashboard/public/data/*.json`. To update it: run the pipeline, commit those two files, push.

## C. Databricks Free Edition
> This part has been written but **not yet run against a real workspace**. Expect to fix a detail or two,
> and do not claim it on your resume until the job has succeeded.

1. Sign up at https://www.databricks.com/learn/free-edition (no card).
2. Install the CLI, then open a new terminal:
   ```powershell
   winget install Databricks.DatabricksCLI
   ```
3. Sign in, using your workspace address (a browser window opens):
   ```powershell
   databricks auth login --host https://YOUR-WORKSPACE.cloud.databricks.com
   ```
4. Deploy and run with 30 days of demo data:
   ```powershell
   databricks bundle validate
   ```
   ```powershell
   databricks bundle deploy
   ```
   ```powershell
   databricks bundle run pipeline --params demo_days=30
   ```
5. In the workspace, check **Catalog > workspace > driftguard** for the tables and **Jobs** for the run.
   The daily schedule is created paused; unpause it if you want it.
6. Copy the results to the dashboard:
   ```powershell
   databricks fs cp dbfs:/Volumes/workspace/driftguard/landing/_snapshot/snapshot.json dashboard/public/data/snapshot.json --overwrite
   ```
   ```powershell
   databricks fs cp dbfs:/Volumes/workspace/driftguard/landing/_snapshot/status.json dashboard/public/data/status.json --overwrite
   ```

Free Edition has daily compute quotas, serverless compute only, and is not for commercial use.

### Deploy from GitHub (optional)
Add repository secrets `DATABRICKS_HOST` and `DATABRICKS_TOKEN` (Databricks: Settings > Developer > Access tokens),
then run the **Deploy to Databricks** workflow. Never put the token in a file.

## D. Azure (optional, not built)
| Here | Azure equivalent |
|---|---|
| landing folder | ADLS Gen2 container |
| file arrival and schedule | Azure Data Factory, or Databricks Workflows |
| Docker Spark | Azure Databricks |
| secrets | Key Vault |
| CI/CD | GitHub Actions or Azure DevOps |

You can learn these with student credit if your college email qualifies. Set a budget alert first.
