import { useEffect, useMemo, useState } from "react";
import { Card, LevelBadge, Score, SeverityBadge } from "../components/ui";
import { dataUrl, download, toCsv } from "../lib/data";
import { copFull, cop, date, int } from "../lib/format";
import { useT } from "../lib/i18n";
import type { Contrato, Nivel } from "../lib/types";

const PAGE = 50;

export function filterContracts(
  rows: Contrato[],
  f: { q: string; depto: string; grupo: string; bandera: string; nivel: string },
): Contrato[] {
  const q = f.q.trim().toLowerCase();
  return rows.filter(
    (c) =>
      (!q || `${c.nombre_entidad} ${c.proveedor} ${c.objeto ?? ""} ${c.id_contrato}`.toLowerCase().includes(q)) &&
      (!f.depto || c.departamento === f.depto) &&
      (!f.grupo || c.modalidad_grupo === f.grupo) &&
      (!f.bandera || c.banderas.some((b) => b.codigo === f.bandera)) &&
      (!f.nivel || c.nivel_riesgo === f.nivel),
  );
}

export function contractsCsv(rows: Contrato[]): string {
  return toCsv(
    [
      "id_contrato", "fecha_firma", "puntaje", "nivel_riesgo", "n_banderas", "banderas", "valor",
      "modalidad", "nit_entidad", "entidad", "departamento", "proveedor", "documento_proveedor", "objeto", "url_proceso",
    ],
    rows.map((c) => [
      c.id_contrato, c.fecha_firma, c.puntaje, c.nivel_riesgo, c.n_banderas, c.banderas.map((b) => b.codigo).join(" "),
      c.valor, c.modalidad, c.nit_entidad, c.nombre_entidad, c.departamento, c.proveedor, c.documento_proveedor,
      c.objeto, c.url_proceso,
    ]),
  );
}

const uniq = (xs: (string | null)[]) => [...new Set(xs.filter((x): x is string => !!x))].sort((a, b) => a.localeCompare(b));

export function Contracts({ rows, initialFlag = "" }: { rows: Contrato[]; initialFlag?: string }) {
  const { t } = useT();
  const [f, setF] = useState({ q: "", depto: "", grupo: "", bandera: initialFlag, nivel: "" });
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<Contrato | null>(null);
  const deptos = useMemo(() => uniq(rows.map((r) => r.departamento)), [rows]);
  const grupos = useMemo(() => uniq(rows.map((r) => r.modalidad_grupo)), [rows]);
  const banderas = useMemo(() => {
    const m = new Map<string, string>();
    rows.forEach((r) => r.banderas.forEach((b) => m.set(b.codigo, b.nombre)));
    return [...m].sort((a, b) => a[1].localeCompare(b[1]));
  }, [rows]);
  const filtered = useMemo(() => filterContracts(rows, f), [rows, f]);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => {
    setF({ ...f, [k]: e.target.value });
    setPage(1);
  };
  const shown = filtered.slice(0, page * PAGE);

  return (
    <Card title={t("nav_contracts")} note={t("top_note", { n: int(rows.length) })}>
      <div className="filters" role="search">
        <input type="search" placeholder={t("search")} aria-label={t("search")} value={f.q} onChange={set("q")} />
        <select aria-label={t("department")} value={f.depto} onChange={set("depto")}>
          <option value="">{t("department")}: {t("all")}</option>
          {deptos.map((d) => (
            <option key={d}>{d}</option>
          ))}
        </select>
        <select aria-label={t("method")} value={f.grupo} onChange={set("grupo")}>
          <option value="">{t("method")}: {t("all")}</option>
          {grupos.map((d) => (
            <option key={d}>{d}</option>
          ))}
        </select>
        <select aria-label={t("flags")} value={f.bandera} onChange={set("bandera")}>
          <option value="">{t("flags")}: {t("all")}</option>
          {banderas.map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
        <select aria-label={t("level")} value={f.nivel} onChange={set("nivel")}>
          <option value="">{t("level")}: {t("all")}</option>
          {(["alto", "medio", "bajo"] as Nivel[]).map((n) => (
            <option key={n} value={n}>
              {t(`level_${n}`)}
            </option>
          ))}
        </select>
      </div>
      <div className="count-row">
        <p className="count" aria-live="polite">
          {t("showing")} {int(shown.length)} {t("of")} {int(filtered.length)}
        </p>
        <div className="downloads">
          <button className="btn" onClick={() => download("contratos-riesgo.csv", contractsCsv(filtered))} disabled={!filtered.length}>
            {t("download_csv")}
          </button>
          <a className="btn" href={dataUrl("contratos.parquet")} download>
            {t("download_parquet")}
          </a>
        </div>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t("score")}</th>
              <th>{t("entity")}</th>
              <th>{t("supplier")}</th>
              <th>{t("method")}</th>
              <th className="num">{t("value")}</th>
              <th>{t("signed")}</th>
              <th>{t("flags")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((c) => (
              <tr
                key={c.id_contrato}
                className="clickable"
                tabIndex={0}
                onClick={() => setOpen(c)}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && setOpen(c)}
              >
                <td>
                  <Score value={c.puntaje} level={c.nivel_riesgo} />
                </td>
                <td>
                  {c.nombre_entidad}
                  <div className="muted">{c.departamento}</div>
                </td>
                <td>{c.proveedor}</td>
                <td>{c.modalidad_grupo}</td>
                <td className="num">{cop(c.valor)}</td>
                <td style={{ whiteSpace: "nowrap" }}>{date(c.fecha_firma)}</td>
                <td>{c.n_banderas}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {shown.length < filtered.length && (
        <p style={{ textAlign: "center" }}>
          <button className="badge" onClick={() => setPage(page + 1)}>
            + {PAGE}
          </button>
        </p>
      )}
      {open && <ContractDrawer c={open} onClose={() => setOpen(null)} />}
    </Card>
  );
}

export function ContractDrawer({ c, onClose }: { c: Contrato; onClose: () => void }) {
  const { t } = useT();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={c.id_contrato} onClick={(e) => e.stopPropagation()}>
        <button className="close" onClick={onClose} autoFocus>
          {t("close")}
        </button>
        <span className="eyebrow">{c.id_contrato}</span>
        <h2>{c.nombre_entidad}</h2>
        <LevelBadge level={c.nivel_riesgo} /> <Score value={c.puntaje} level={c.nivel_riesgo} />
        <dl>
          <dt>{t("supplier")}</dt>
          <dd>
            {c.proveedor} <span className="muted">{c.documento_proveedor}</span>
          </dd>
          <dt>{t("value")}</dt>
          <dd>{copFull(c.valor)}</dd>
          <dt>{t("method")}</dt>
          <dd>{c.modalidad}</dd>
          <dt>{t("signed")}</dt>
          <dd>{date(c.fecha_firma)}</dd>
          {c.oferentes != null && (
            <>
              <dt>{t("detail_bidders")}</dt>
              <dd>{c.oferentes}</dd>
            </>
          )}
          {c.duracion_dias != null && (
            <>
              <dt>{t("detail_duration")}</dt>
              <dd>
                {int(c.duracion_dias)} {t("days")}
              </dd>
            </>
          )}
          {c.dias_adicionados > 0 && (
            <>
              <dt>{t("detail_days_added")}</dt>
              <dd>{int(c.dias_adicionados)}</dd>
            </>
          )}
          <dt>{t("detail_object")}</dt>
          <dd>{c.objeto ?? "—"}</dd>
        </dl>
        <h3>{t("detail_flags")}</h3>
        {c.banderas.length === 0 ? (
          <p className="muted">{t("detail_none")}</p>
        ) : (
          <ul className="flag-list">
            {c.banderas.map((b) => (
              <li key={b.codigo}>
                <SeverityBadge severity={b.severidad} />
                <strong>{b.nombre}</strong>
                <span className="d">{b.detalle}</span>
              </li>
            ))}
          </ul>
        )}
        {c.top_features && c.top_features.length > 0 && (
          <>
            <h3>{t("detail_model")}</h3>
            {c.percentil_ml != null && <p>{t("detail_model_pct", { p: Math.floor(c.percentil_ml * 100) })}</p>}
            {c.top_features.map((f) => (
              <div className="feature" key={f.feature}>
                <span>
                  {f.label}: {f.direction === "alto" ? t("detail_higher") : t("detail_lower")}
                </span>
                <span className="z">z = {f.z}</span>
              </div>
            ))}
          </>
        )}
        {c.url_proceso && (
          <p style={{ marginTop: 24 }}>
            <a href={c.url_proceso} target="_blank" rel="noopener noreferrer">
              {t("detail_open")} ↗
            </a>
          </p>
        )}
      </aside>
    </div>
  );
}
