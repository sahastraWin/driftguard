import "./globals.css";
import type { ReactNode } from "react";

export const metadata = {
  title: "DriftGuard: can we trust today's numbers?",
  description: "ERP and CRM lakehouse with data contracts, quarantine and self-healing.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
