import { DepartmentsChart, DistributionChart, MethodsChart, MonthlyChart } from "../components/Charts";
import { Card, InlineBar, Kpi, SeverityBadge } from "../components/ui";
import { cop, int, pct } from "../lib/format";
import { useT } from "../lib/i18n";
import type { Summary } from "../lib/types";

export function Overview({ summary }: { summary: Summary }) {
  const { t, lang } = useT();
  const k = summary.kpis;
  const maxFlag = Math.max(1, ...summary.banderas.map((b) => b.contratos));
  return (
    <div className="grid">
      <div className="grid kpis">
        <Kpi
          label={t("kpi_contracts")}
          value={int(k.contratos)}
          sub={`${int(k.entidades)} ${t("kpi_entities")} · ${int(k.proveedores)} ${t("kpi_suppliers")}`}
        />
        <Kpi label={t("kpi_value")} value={cop(k.valor_total)} />
        <Kpi label={t("kpi_direct")} value={pct(k.pct_contratacion_directa)} sub={t("of_contracts")} />
        <Kpi
          label={t("kpi_high")}
          value={int(k.contratos_riesgo_alto)}
          sub={`${int(k.contratos_con_banderas)} ${t("kpi_flagged")}`}
          alert
        />
      </div>
      <div className="grid two">
        <Card title={t("monthly_title")} note={t("monthly_note")}>
          <MonthlyChart data={summary.mensual} />
        </Card>
        <Card title={t("dist_title")} note={t("dist_note")}>
          <DistributionChart data={summary.distribucion} />
        </Card>
      </div>
      <Card title={t("flags_title")}>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{t("flag")}</th>
                <th>{t("severity")}</th>
                <th>{t("contracts")}</th>
                <th className="num">{t("value")}</th>
              </tr>
            </thead>
            <tbody>
              {summary.banderas.map((b) => (
                <tr key={b.codigo}>
                  <td>
                    {b.contratos > 0 ? (
                      <a href={`#/contratos?bandera=${encodeURIComponent(b.codigo)}`} title={t("flag_view")}>
                        {b.nombre}
                      </a>
                    ) : (
                      b.nombre
                    )}
                    <div className="muted">{lang === "en" ? b.description_en : b.descripcion}</div>
                  </td>
                  <td>
                    <SeverityBadge severity={b.severidad} />
                  </td>
                  <td style={{ minWidth: 180 }}>
                    <InlineBar value={b.contratos} max={maxFlag} label={int(b.contratos)} />
                  </td>
                  <td className="num">{cop(b.valor)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="grid halves">
        <Card title={t("methods_title")}>
          <MethodsChart data={summary.modalidades} />
        </Card>
        <Card title={t("dept_title")}>
          <DepartmentsChart data={summary.departamentos} />
        </Card>
      </div>
    </div>
  );
}
