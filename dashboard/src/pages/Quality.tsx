import { Card } from "../components/ui";
import { date, int } from "../lib/format";
import { useT } from "../lib/i18n";
import type { Quality as Q } from "../lib/types";

export function Quality({ q }: { q: Q }) {
  const { t } = useT();
  const loads = Object.entries(
    q.cargas_diarias.reduce<Record<string, Record<string, number>>>((acc, r) => {
      (acc[r.dia] ??= {})[r.dataset] = r.filas;
      return acc;
    }, {}),
  ).sort((a, b) => b[0].localeCompare(a[0]));
  return (
    <div className="grid">
      <div className="grid halves">
        <Card title={t("q_tests")}>
          {q.dbt ? (
            <p>
              {Object.entries(q.dbt.status)
                .map(([k, v]) => `${k}: ${int(v)}`)
                .join(" · ")}
              <br />
              <span className="muted">{date(q.dbt.generated_at)}</span>
            </p>
          ) : (
            <p className="muted">{t("q_none")}</p>
          )}
        </Card>
        <Card title={t("q_model")}>
          {q.modelo.map((m) => (
            <p key={m.model_version}>
              <code>{m.model_version}</code> · {int(m.contratos)} {t("contracts").toLowerCase()} · {date(m.scored_at)}
            </p>
          ))}
        </Card>
      </div>
      <div className="grid halves">
        <Card title={t("q_discarded")}>
          <table>
            <tbody>
              {q.descartes.length === 0 && (
                <tr>
                  <td className="muted">{t("q_none")}</td>
                </tr>
              )}
              {q.descartes.map((d) => (
                <tr key={d.motivo}>
                  <td>{d.motivo}</td>
                  <td className="num">{int(d.contratos)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card title={t("q_loads")}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t("q_day")}</th>
                  <th className="num">{t("contracts")}</th>
                  <th className="num">{t("q_processes")}</th>
                </tr>
              </thead>
              <tbody>
                {loads.slice(0, 14).map(([dia, v]) => (
                  <tr key={dia}>
                    <td>{date(dia)}</td>
                    <td className="num">{int(v.contratos ?? 0)}</td>
                    <td className="num">{int(v.procesos ?? 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
      {q.frescura && q.frescura.length > 0 && (
        <Card title={t("q_freshness")}>
          <table>
            <thead>
              <tr>
                <th>{t("q_source")}</th>
                <th>{t("q_status")}</th>
                <th className="num">{t("q_age")}</th>
              </tr>
            </thead>
            <tbody>
              {q.frescura.map((f) => (
                <tr key={f.fuente}>
                  <td className="mono">{f.fuente}</td>
                  <td>
                    <span className={`badge ${f.estado === "pass" ? "bajo" : f.estado === "warn" ? "medio" : "alto"}`}>{f.estado}</span>
                  </td>
                  <td className="num">{f.horas ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <Card title={t("q_runs")}>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{t("q_run")}</th>
                <th>{t("q_dataset")}</th>
                <th>{t("q_mode")}</th>
                <th>{t("q_status")}</th>
                <th className="num">{t("q_extracted")}</th>
                <th className="num">{t("q_new")}</th>
                <th className="num">{t("q_changed")}</th>
                <th className="num">{t("q_deleted")}</th>
                <th>{t("q_error")}</th>
              </tr>
            </thead>
            <tbody>
              {q.corridas.length === 0 && (
                <tr>
                  <td colSpan={9} className="muted">
                    {t("q_none")}
                  </td>
                </tr>
              )}
              {q.corridas.map((r) => (
                <tr key={`${r.run_id}-${r.dataset}`}>
                  <td className="mono">{r.run_id}</td>
                  <td>{r.dataset}</td>
                  <td>{r.mode}</td>
                  <td>
                    <span className={`badge ${r.status === "success" ? "bajo" : r.status === "running" || r.status === "extracted" ? "medio" : "alto"}`}>
                      {r.status}
                    </span>
                  </td>
                  <td className="num">{int(r.rows_extracted)}</td>
                  <td className="num">{int(r.rows_inserted)}</td>
                  <td className="num">{int(r.rows_updated)}</td>
                  <td className="num">{int(r.rows_deleted ?? 0)}</td>
                  <td>{r.error_kind ? <code>{r.error_kind}</code> : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
