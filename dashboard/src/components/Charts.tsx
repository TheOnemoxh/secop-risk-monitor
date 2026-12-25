import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { cop, dec, int, month } from "../lib/format";
import { useT } from "../lib/i18n";
import type { Departamento, Mensual, Modalidad } from "../lib/types";
import { Tip } from "./ChartTooltip";

const axis = { stroke: "var(--axis)", fontSize: 12, tickLine: false, axisLine: false } as const;
const cursor = { fill: "var(--grid)", opacity: 0.6 };

export function MonthlyChart({ data }: { data: Mensual[] }) {
  const { t } = useT();
  const rows = data.map((m) => ({
    mes: m.mes,
    directa: m.valor_directa ?? 0,
    otras: m.valor - (m.valor_directa ?? 0),
    contratos: m.contratos,
  }));
  return (
    <>
      <div className="legend">
        <span style={{ ["--sw" as string]: "var(--series-1)" }}>{t("direct")}</span>
        <span style={{ ["--sw" as string]: "var(--series-2)" }}>{t("others")}</span>
      </div>
      <ResponsiveContainer width="100%" height={280}>
        <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 8 }} barCategoryGap="18%">
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis dataKey="mes" tickFormatter={month} {...axis} interval="preserveStartEnd" minTickGap={24} />
          <YAxis tickFormatter={(v: number) => cop(v)} {...axis} width={88} />
          <Tooltip
            cursor={cursor}
            content={({ active, payload }) => {
              const p = payload?.[0]?.payload as (typeof rows)[number] | undefined;
              if (!active || !p) return null;
              return (
                <Tip
                  title={month(p.mes)}
                  rows={[
                    { name: t("direct"), value: cop(p.directa) },
                    { name: t("others"), value: cop(p.otras) },
                    { name: t("contracts"), value: int(p.contratos) },
                  ]}
                />
              );
            }}
          />
          <Bar dataKey="directa" stackId="v" fill="var(--series-1)" stroke="var(--surface-1)" strokeWidth={1} />
          <Bar
            dataKey="otras"
            stackId="v"
            fill="var(--series-2)"
            stroke="var(--surface-1)"
            strokeWidth={1}
            radius={[4, 4, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

export function MethodsChart({ data }: { data: Modalidad[] }) {
  const { t } = useT();
  const rows = data.filter((d) => d.valor > 0);
  return (
    <ResponsiveContainer width="100%" height={Math.max(160, rows.length * 34 + 16)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 88, bottom: 0, left: 8 }}>
        <XAxis type="number" hide />
        <YAxis type="category" dataKey="grupo" {...axis} width={150} />
        <Tooltip
          cursor={cursor}
          content={({ active, payload }) => {
            const p = payload?.[0]?.payload as Modalidad | undefined;
            if (!active || !p) return null;
            return (
              <Tip
                title={p.grupo}
                rows={[
                  { name: t("value"), value: cop(p.valor) },
                  { name: t("contracts"), value: int(p.contratos) },
                  { name: t("kpi_high"), value: int(p.riesgo_alto) },
                ]}
              />
            );
          }}
        />
        <Bar dataKey="valor" fill="var(--series-1)" radius={[0, 4, 4, 0]} barSize={18}>
          <LabelList
            dataKey="valor"
            content={(props) => {
              const { x = 0, y = 0, width = 0, height = 0, value } = props as {
                x?: number; y?: number; width?: number; height?: number; value?: number;
              };
              return (
                <text x={Number(x) + Number(width) + 6} y={Number(y) + Number(height) / 2 + 4} fontSize={12} fill="var(--text-secondary)">
                  {cop(Number(value))}
                </text>
              );
            }}
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

const bandColor = (desde: number) =>
  desde >= 50 ? "var(--status-critical)" : desde >= 30 ? "var(--status-warning)" : "var(--level-bajo)";

export function DistributionChart({ data }: { data: { desde: number; contratos: number }[] }) {
  const { t } = useT();
  const rows = Array.from({ length: 10 }, (_, i) => ({
    desde: i * 10,
    contratos: data.find((d) => d.desde === i * 10)?.contratos ?? 0,
  }));
  return (
    <>
      <div className="legend">
        <span style={{ ["--sw" as string]: "var(--level-bajo)" }}>{t("level_bajo")} (0–29)</span>
        <span style={{ ["--sw" as string]: "var(--status-warning)" }}>{t("level_medio")} (30–49)</span>
        <span style={{ ["--sw" as string]: "var(--status-critical)" }}>{t("level_alto")} (50–100)</span>
      </div>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 8 }} barCategoryGap={2}>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis dataKey="desde" tickFormatter={(v: number) => `${v}`} {...axis} />
          <YAxis tickFormatter={(v: number) => int(v)} {...axis} width={56} />
          <Tooltip
            cursor={cursor}
            content={({ active, payload }) => {
              const p = payload?.[0]?.payload as (typeof rows)[number] | undefined;
              if (!active || !p) return null;
              return <Tip title={`${t("score")} ${p.desde}–${p.desde + 9}`} rows={[{ name: t("contracts"), value: int(p.contratos) }]} />;
            }}
          />
          <Bar dataKey="contratos" radius={[4, 4, 0, 0]}>
            {rows.map((r) => (
              <Cell key={r.desde} fill={bandColor(r.desde)} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

export function DepartmentsChart({ data }: { data: Departamento[] }) {
  const { t } = useT();
  const rows = [...data].filter((d) => d.contratos >= 50).sort((a, b) => b.banderas_por_100 - a.banderas_por_100);
  return (
    <ResponsiveContainer width="100%" height={Math.max(160, rows.length * 26 + 16)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 48, bottom: 0, left: 8 }}>
        <XAxis type="number" hide />
        <YAxis type="category" dataKey="departamento" {...axis} width={170} interval={0} />
        <Tooltip
          cursor={cursor}
          content={({ active, payload }) => {
            const p = payload?.[0]?.payload as Departamento | undefined;
            if (!active || !p) return null;
            return (
              <Tip
                title={p.departamento}
                rows={[
                  { name: t("ent_per100"), value: dec(p.banderas_por_100) },
                  { name: t("contracts"), value: int(p.contratos) },
                  { name: t("kpi_high"), value: int(p.riesgo_alto) },
                  { name: t("value"), value: cop(p.valor) },
                ]}
              />
            );
          }}
        />
        <Bar dataKey="banderas_por_100" fill="var(--series-1)" radius={[0, 4, 4, 0]} barSize={14}>
          <LabelList
            dataKey="banderas_por_100"
            position="right"
            fill="var(--text-secondary)"
            fontSize={12}
            formatter={(v: number) => dec(v)}
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
