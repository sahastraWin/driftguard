// Read at build time: the site is static, so it costs nothing to host and has no secrets.
import { readFile } from "node:fs/promises";
import path from "node:path";

export type Quality = {
  received: number; valid: number; rejected: number; duplicates: number;
  latest_delivery: string | null; latest_reject_rate: number; reasons: Record<string, number>;
};
export type Status = {
  generated_at: string;
  status: "published" | "held";
  problems: string[];
  quality: Record<string, Quality>;
  drift: { entity: string; file: string; missing: string[]; unknown: string[];
           suggestions: { column: string; alias: string; confidence: number }[] }[];
  runs: { run_id: string; finished_at: string; status: string; new_files: number; rejected: number; valid: number }[];
};
export type Snapshot = {
  generated_at: string;
  as_of: string;
  totals: { revenue: number; orders: number; outstanding: number; customers: number; high_risk_customers: number };
  daily_revenue: { order_date: string; revenue: number; orders: number }[];
  by_city: { city: string; revenue: number }[];
  by_segment: { segment: string; revenue: number }[];
  top_customers: { customer_id: string; name: string; city: string; segment: string; orders: number;
                   lifetime_value: number; outstanding: number; churn_risk: "low" | "medium" | "high" }[];
};

async function load<T>(name: string): Promise<T | null> {
  try {
    return JSON.parse(await readFile(path.join(process.cwd(), "public", "data", name), "utf8")) as T;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") return null;
    throw error; // a corrupt file should fail the build, not deploy an empty page
  }
}

export const getData = async () => ({
  status: await load<Status>("status.json"),
  snapshot: await load<Snapshot>("snapshot.json"),
});
