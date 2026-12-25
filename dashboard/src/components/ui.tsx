import type { ReactNode } from "react";
import { useT } from "../lib/i18n";
import type { Nivel, Severidad } from "../lib/types";

export function Card({ title, note, children }: { title?: string; note?: string; children: ReactNode }) {
  return (
    <section className="card">
      {title && <h2>{title}</h2>}
      {note && <p className="note">{note}</p>}
      {children}
    </section>
  );
}

export function Kpi({ label, value, sub, alert }: { label: string; value: string; sub?: string; alert?: boolean }) {
  return (
    <section className={`card kpi${alert ? " alert" : ""}`}>
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {sub && <div className="sub">{sub}</div>}
    </section>
  );
}

export function LevelBadge({ level }: { level: Nivel }) {
  const { t } = useT();
  return <span className={`badge ${level}`}>{t(`level_${level}`)}</span>;
}

export function SeverityBadge({ severity }: { severity: Severidad }) {
  const { t } = useT();
  return <span className={`badge ${severity}`}>{t(`sev_${severity}`)}</span>;
}

const LEVEL_FILL: Record<Nivel, string> = {
  alto: "var(--status-critical)",
  medio: "var(--status-warning)",
  bajo: "var(--level-bajo)",
};

export function Score({ value, level }: { value: number; level: Nivel }) {
  return (
    <span className="score" title={`${value} / 100`}>
      {value}
      <span className="bar" aria-hidden="true">
        <i style={{ width: `${value}%`, ["--fill" as string]: LEVEL_FILL[level] }} />
      </span>
    </span>
  );
}

export function InlineBar({ value, max, label }: { value: number; max: number; label: string }) {
  return (
    <span className="inline-bar">
      <span className="track" aria-hidden="true">
        <i style={{ width: `${max > 0 ? (100 * value) / max : 0}%` }} />
      </span>
      <span>{label}</span>
    </span>
  );
}

export function Status({ children }: { children: ReactNode }) {
  return <div className="status">{children}</div>;
}
