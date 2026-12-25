import { useMemo, useState, type ReactNode } from "react";
import { Card } from "../components/ui";
import { cop, date, dec, int, pct } from "../lib/format";
import { useT } from "../lib/i18n";
import type { Entidad, Proveedor } from "../lib/types";

interface Column<T> {
  key: keyof T & string;
  label: string;
  num?: boolean;
  render?: (row: T) => ReactNode;
}

function SortableTable<T extends object>({ rows, columns, initial, rowKey }: {
  rows: T[];
  columns: Column<T>[];
  initial: keyof T & string;
  rowKey: (r: T) => string;
}) {
  const [sort, setSort] = useState<{ key: keyof T & string; desc: boolean }>({ key: initial, desc: true });
  const [q, setQ] = useState("");
  const { t } = useT();
  const sorted = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const filtered = needle ? rows.filter((r) => JSON.stringify(Object.values(r)).toLowerCase().includes(needle)) : rows;
    return [...filtered].sort((a, b) => {
      const x = a[sort.key] as unknown;
      const y = b[sort.key] as unknown;
      const c = typeof x === "number" && typeof y === "number" ? x - y : String(x ?? "").localeCompare(String(y ?? ""));
      return sort.desc ? -c : c;
    });
  }, [rows, sort, q]);
  return (
    <>
      <div className="filters">
        <input type="search" placeholder={t("search")} aria-label={t("search")} value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {columns.map((c) => (
                <th
                  key={c.key}
                  className={c.num ? "num" : undefined}
                  aria-sort={sort.key === c.key ? (sort.desc ? "descending" : "ascending") : "none"}
                >
                  <button onClick={() => setSort({ key: c.key, desc: sort.key === c.key ? !sort.desc : true })}>
                    {c.label} {sort.key === c.key ? (sort.desc ? "↓" : "↑") : ""}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sorted.slice(0, 300).map((r) => (
              <tr key={rowKey(r)}>
                {columns.map((c) => (
                  <td key={c.key} className={c.num ? "num" : undefined}>
                    {c.render ? c.render(r) : String(r[c.key] ?? "—")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function Entities({ rows }: { rows: Entidad[] }) {
  const { t } = useT();
  return (
    <Card title={t("nav_entities")} note={t("ent_note")}>
      <SortableTable
        rows={rows}
        rowKey={(r) => r.nit_entidad}
        initial="contratos_riesgo_alto"
        columns={[
          {
            key: "nombre_entidad",
            label: t("entity"),
            render: (r) => (
              <>
                {r.nombre_entidad}
                <div className="muted">
                  {[r.departamento, r.ciudad].filter(Boolean).join(" · ")} · NIT {r.nit_entidad}
                </div>
              </>
            ),
          },
          { key: "contratos", label: t("contracts"), num: true, render: (r) => int(r.contratos) },
          { key: "valor_total", label: t("value"), num: true, render: (r) => cop(r.valor_total) },
          { key: "pct_contratacion_directa", label: t("ent_direct"), num: true, render: (r) => pct(r.pct_contratacion_directa) },
          { key: "proveedores", label: t("ent_suppliers"), num: true, render: (r) => int(r.proveedores) },
          { key: "hhi", label: t("ent_hhi"), num: true, render: (r) => int(r.hhi) },
          { key: "banderas_por_100", label: t("ent_per100"), num: true, render: (r) => dec(r.banderas_por_100) },
          { key: "contratos_riesgo_alto", label: t("ent_high"), num: true, render: (r) => int(r.contratos_riesgo_alto) },
        ]}
      />
    </Card>
  );
}

export function Suppliers({ rows }: { rows: Proveedor[] }) {
  const { t } = useT();
  return (
    <Card title={t("nav_suppliers")} note={t("sup_note")}>
      <SortableTable
        rows={rows}
        rowKey={(r) => r.proveedor_id}
        initial="contratos_riesgo_alto"
        columns={[
          {
            key: "nombre",
            label: t("supplier"),
            render: (r) => (
              <>
                {r.nombre}
                <div className="muted">NIT {r.documento}</div>
              </>
            ),
          },
          { key: "contratos", label: t("contracts"), num: true, render: (r) => int(r.contratos) },
          { key: "entidades", label: t("sup_entities"), num: true, render: (r) => int(r.entidades) },
          { key: "valor_total", label: t("value"), num: true, render: (r) => cop(r.valor_total) },
          { key: "banderas", label: t("flags"), num: true, render: (r) => int(r.banderas) },
          { key: "contratos_riesgo_alto", label: t("ent_high"), num: true, render: (r) => int(r.contratos_riesgo_alto) },
          { key: "puntaje_maximo", label: t("sup_max"), num: true },
          { key: "primera_firma", label: t("sup_first"), render: (r) => date(r.primera_firma) },
        ]}
      />
    </Card>
  );
}
