import { SeverityBadge } from "../components/ui";
import { int } from "../lib/format";
import { useT } from "../lib/i18n";
import type { Evaluation, Metodologia, Summary } from "../lib/types";

// Used only when an older export lacks the values dbt computed with.
const DEFAULTS: Metodologia = { peso_banderas: 0.7, peso_anomalia: 30, umbral_alto: 50, umbral_medio: 30, sancion_vigencia_anios: 3 };

export function Methodology({ summary, evaluation = null }: { summary: Summary; evaluation?: Evaluation | null }) {
  const { t, lang } = useT();
  const es = lang === "es";
  const m = { ...DEFAULTS, ...summary.metodologia };
  const flagsPct = Math.round(m.peso_banderas * 100);
  return (
    <div className="card prose">
      <h2 style={{ marginTop: 0 }}>{t("m_score")}</h2>
      <p>
        {es
          ? `Cada contrato recibe un puntaje de 0 a 100. El ${flagsPct} % viene de las banderas rojas (alta 30, media 15, baja 5 puntos, con tope de 100) y el ${m.peso_anomalia} % del percentil del contrato en un modelo de anomalías (Isolation Forest) que compara valor, competencia, plazos, adiciones y concentración contra el resto.`
          : `Every contract gets a score from 0 to 100. ${flagsPct}% comes from red flags (high 30, medium 15, low 5 points, capped at 100) and ${m.peso_anomalia}% from the contract's percentile in an anomaly model (Isolation Forest) that compares value, competition, deadlines, extensions and concentration against all other contracts.`}
      </p>
      <p className="formula">
        puntaje = round({m.peso_banderas} × min(puntos_banderas, 100) + {m.peso_anomalia} × percentil_modelo)
      </p>
      <p>{t("m_levels", { alto: m.umbral_alto, medio: m.umbral_medio })}</p>
      <h2>{t("flags_title")}</h2>
      <ul>
        {summary.banderas.map((b) => (
          <li key={b.codigo}>
            <SeverityBadge severity={b.severidad} /> <strong>{b.nombre}</strong>: {es ? b.descripcion : b.description_en}
          </li>
        ))}
      </ul>
      {evaluation && evaluation.profiles.length > 0 && <EvaluationTable e={evaluation} />}
      <h2>{t("m_limits")}</h2>
      <ul>
        {es ? (
          <>
            <li>Una bandera es un indicador, no una prueba. Muchas tienen explicaciones legítimas (por ejemplo, la Ley de Garantías tiene excepciones).</li>
            <li>SECOP depende de lo que registran las entidades: fechas vacías, valores en cero o duraciones mal escritas se descartan o se corrigen y se reportan en Calidad de datos.</li>
            <li>El modelo no tiene etiquetas de casos reales: su evaluación usa anomalías sintéticas sembradas, que miden si detecta patrones conocidos, no cuántos casos reales encuentra.</li>
          </>
        ) : (
          <>
            <li>A flag is an indicator, not proof. Many have legitimate explanations (the pre-election law, for instance, has exceptions).</li>
            <li>SECOP depends on what entities record: empty dates, zero values or malformed durations are dropped or corrected and reported on the Data quality page.</li>
            <li>The model has no labelled cases: it is evaluated with planted synthetic anomalies, which measure whether it catches known patterns, not how many real cases it finds.</li>
          </>
        )}
      </ul>
      <h2>{t("m_privacy")}</h2>
      <p>
        {es
          ? "Los contratos son públicos, pero este tablero no muestra por nombre a los contratistas que son personas naturales: aparecen como «Persona natural» con el documento enmascarado. Las empresas y las entidades sí aparecen con su nombre."
          : "Contracts are public records, but this dashboard does not name suppliers who are individuals: they appear as “Persona natural” with a masked ID. Companies and public entities are named."}
      </p>
      <h2>{t("m_sources")}</h2>
      <ul>
        <li>
          <a href="https://www.datos.gov.co/Gastos-Gubernamentales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h">SECOP II - Contratos Electrónicos</a>
        </li>
        <li>
          <a href="https://www.datos.gov.co/Gastos-Gubernamentales/SECOP-II-Procesos-de-Contrataci-n/p6dx-8zbt">SECOP II - Procesos de Contratación</a>
        </li>
        <li>
          <a href="https://www.datos.gov.co/d/it5q-hg94">SECOPII - Multas y Sanciones</a>
        </li>
        <li>
          <a href="https://www.open-contracting.org/resources/red-flags-in-public-procurement-a-guide-to-using-data-to-detect-and-mitigate-risks/">
            Open Contracting Partnership — Red flags in public procurement
          </a>
        </li>
      </ul>
    </div>
  );
}

function EvaluationTable({ e }: { e: Evaluation }) {
  const { t } = useT();
  const keys = Object.keys(e.profiles[0] ?? {}).filter((k) => k.startsWith("recall_top_"));
  return (
    <>
      <h2>{t("m_eval")}</h2>
      <p>{t("m_eval_note", { n: int(e.contracts), s: e.seeds.length })}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>{t("m_eval_pattern")}</th>
              {keys.map((k) => (
                <th key={k} className="num">
                  {t("m_eval_top", { k: (k.split("_")[2] ?? "").replace("pct", "") })}
                </th>
              ))}
              <th className="num">{t("m_eval_median")}</th>
            </tr>
          </thead>
          <tbody>
            {e.profiles.map((p) => (
              <tr key={p.profile}>
                <td>{p.description}</td>
                {keys.map((k) => (
                  <td key={k} className="num">
                    {Math.round(Number(p[k]) * 100)} %
                  </td>
                ))}
                <td className="num">{p.median_percentile}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
