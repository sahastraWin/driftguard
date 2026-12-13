import { getData, type Snapshot, type Status } from "./data";
import { count, day, inr, shortInr, when } from "./format";
import RevenueChart from "./RevenueChart";

function Gate({ status, snapshot }: { status: Status; snapshot: Snapshot | null }) {
  const held = status.status === "held";
  return (
    <section className={`gate ${held ? "held" : "open"}`}>
      <h1>
        <span aria-hidden="true">{held ? "■" : "●"}</span>{" "}
        {held ? "Gate closed: new data is held back" : "Gate open: these numbers passed their checks"}
      </h1>
      <p>
        Checked {when(status.generated_at)}.{" "}
        {snapshot ? `Figures below include orders up to ${day(snapshot.as_of)}.` : "No figures have been published yet."}
      </p>
      {status.problems.map((p) => <p key={p} className="problem">{p}</p>)}
      {status.drift.map((d) => (
        <div key={d.file} className="drift">
          <strong>Schema drift in {d.file}</strong>
          <span>Missing: {d.missing.join(", ") || "none"}. New: {d.unknown.join(", ") || "none"}.</span>
          {d.suggestions.map((s) => (
            <span key={s.column}>
              Suggested mapping <code>{s.alias} → {s.column}</code> (score {s.confidence.toFixed(2)}). Needs human approval.
            </span>
          ))}
        </div>
      ))}
    </section>
  );
}

function Flow({ status }: { status: Status }) {
  return (
    <section>
      <h2>Where every row went</h2>
      <div className="flow">
        {Object.entries(status.quality).map(([entity, q]) => {
          const total = q.received || 1;
          const reasons = Object.entries(q.reasons).slice(0, 3);
          return (
            <div key={entity} className="lane">
              <div className="lane-head">
                <h3>{entity}</h3>
                <span>{count(q.received)} received</span>
              </div>
              <div className="split" aria-hidden="true">
                <span className="valid" style={{ flexGrow: q.valid / total }} />
                <span className="dupe" style={{ flexGrow: q.duplicates / total }} />
                <span className="rejected" style={{ flexGrow: q.rejected / total }} />
              </div>
              <dl>
                <div><dt><i className="valid" />Kept</dt><dd>{count(q.valid)}</dd></div>
                <div><dt><i className="dupe" />Older versions and duplicates</dt><dd>{count(q.duplicates)}</dd></div>
                <div><dt><i className="rejected" />Quarantined</dt><dd>{count(q.rejected)}</dd></div>
              </dl>
              {reasons.length > 0 && (
                <ul>{reasons.map(([reason, n]) => <li key={reason}><code>{reason}</code><span>{n}</span></li>)}</ul>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Ranking({ title, rows }: { title: string; rows: [string, number][] }) {
  const max = Math.max(...rows.map((r) => r[1]), 1);
  return (
    <div className="ranking">
      <h3>{title}</h3>
      {rows.map(([label, value]) => (
        <div key={label} className="rank">
          <span>{label}</span>
          <span className="track"><span style={{ width: `${(value / max) * 100}%` }} /></span>
          <span className="num">{shortInr(value)}</span>
        </div>
      ))}
    </div>
  );
}

function Business({ s }: { s: Snapshot }) {
  return (
    <>
      <section>
        <div className="headline">
          <div>
            <h2>Revenue to {day(s.as_of)}</h2>
            <p className="hero">{shortInr(s.totals.revenue)}</p>
          </div>
          <dl className="facts">
            <div><dt>Orders</dt><dd>{count(s.totals.orders)}</dd></div>
            <div><dt>Unpaid</dt><dd>{shortInr(s.totals.outstanding)}</dd></div>
            <div><dt>Customers</dt><dd>{count(s.totals.customers)}</dd></div>
            <div><dt>At high churn risk</dt><dd>{count(s.totals.high_risk_customers)}</dd></div>
          </dl>
        </div>
        {s.daily_revenue.length > 0 && <RevenueChart points={s.daily_revenue} />}
      </section>

      <section className="two">
        <Ranking title="Revenue by city" rows={s.by_city.map((r) => [r.city, r.revenue])} />
        <Ranking title="Revenue by segment" rows={s.by_segment.map((r) => [r.segment, r.revenue])} />
      </section>

      <section>
        <h2>Ten most valuable customers</h2>
        <div className="scroll">
          <table>
            <thead>
              <tr><th>Customer</th><th>City</th><th>Segment</th><th className="num">Orders</th>
                  <th className="num">Lifetime value</th><th className="num">Unpaid</th><th>Churn risk</th></tr>
            </thead>
            <tbody>
              {s.top_customers.map((c) => (
                <tr key={c.customer_id}>
                  <td>{c.name} <small>{c.customer_id}</small></td><td>{c.city}</td><td>{c.segment}</td>
                  <td className="num">{c.orders}</td><td className="num">{inr(c.lifetime_value)}</td>
                  <td className="num">{inr(c.outstanding)}</td><td className={`risk ${c.churn_risk}`}>{c.churn_risk}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

export default async function Page() {
  const { status, snapshot } = await getData();
  return (
    <main>
      <header><strong>DriftGuard</strong><span>ERP + CRM lakehouse · synthetic demo data</span></header>
      {status ? <Gate status={status} snapshot={snapshot} /> :
        <p>No pipeline run found. Run <code>docker compose run --rm pipeline demo</code>, then rebuild.</p>}
      {snapshot && <Business s={snapshot} />}
      {status && <Flow status={status} />}
      {status && (
        <section>
          <h2>Recent runs</h2>
          <div className="scroll">
            <table>
              <thead><tr><th>Finished</th><th>Result</th><th className="num">New files</th>
                         <th className="num">Rows kept</th><th className="num">Quarantined</th></tr></thead>
              <tbody>
                {status.runs.map((r) => (
                  <tr key={r.run_id}><td>{when(r.finished_at)}</td><td>{r.status}</td><td className="num">{r.new_files}</td>
                    <td className="num">{count(r.valid)}</td><td className="num">{count(r.rejected)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </main>
  );
}
