"use client";
import { useState } from "react";
import { count, day, inr, shortInr } from "./format";

type Point = { order_date: string; revenue: number; orders: number };

export default function RevenueChart({ points }: { points: Point[] }) {
  const [active, setActive] = useState<number | null>(null);
  const max = Math.max(...points.map((p) => p.revenue), 1);
  const shown = active === null ? null : points[active];

  return (
    <figure className="chart">
      <figcaption aria-live="polite">
        {shown ? `${day(shown.order_date)}: ${inr(shown.revenue)} from ${count(shown.orders)} orders`
               : "Daily revenue. Point at a bar for the day’s figures."}
      </figcaption>
      <span className="peak">{shortInr(max)}</span>
      <div className="bars" onMouseLeave={() => setActive(null)}>
        {points.map((p, i) => (
          <button key={p.order_date} className="bar" onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)}
                  onBlur={() => setActive(null)} aria-label={`${day(p.order_date)}: ${inr(p.revenue)}`}>
            <span style={{ height: `${(p.revenue / max) * 100}%` }} />
          </button>
        ))}
      </div>
      <div className="axis">
        <span>{day(points[0].order_date)}</span>
        <span>{day(points[points.length - 1].order_date)}</span>
      </div>
    </figure>
  );
}
