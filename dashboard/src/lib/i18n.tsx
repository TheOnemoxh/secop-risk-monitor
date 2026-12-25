import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { setFormatLang } from "./format";

export type Lang = "es" | "en";

const STRINGS = {
  title: { es: "Monitor de riesgo en contratación pública", en: "Public procurement risk monitor" },
  subtitle: {
    es: "Indicadores de riesgo calculados sobre los contratos de SECOP II. Un indicador no es una prueba de irregularidad: es una razón para mirar el contrato con más cuidado.",
    en: "Risk indicators computed over SECOP II contracts. An indicator is not proof of wrongdoing: it is a reason to take a closer look.",
  },
  nav_overview: { es: "Panorama", en: "Overview" },
  nav_contracts: { es: "Contratos de riesgo", en: "Risky contracts" },
  nav_entities: { es: "Entidades", en: "Entities" },
  nav_suppliers: { es: "Proveedores", en: "Suppliers" },
  nav_quality: { es: "Calidad de datos", en: "Data quality" },
  nav_method: { es: "Metodología", en: "Methodology" },
  updated: { es: "Actualizado", en: "Updated" },
  window: { es: "Contratos firmados desde", en: "Contracts signed since" },
  loading: { es: "Cargando datos…", en: "Loading data…" },
  load_error: { es: "No se pudieron cargar los datos", en: "Could not load the data" },
  kpi_contracts: { es: "Contratos analizados", en: "Contracts analysed" },
  kpi_value: { es: "Valor contratado", en: "Contracted value" },
  kpi_direct: { es: "Por contratación directa", en: "Direct awards" },
  kpi_high: { es: "Contratos de riesgo alto", en: "High-risk contracts" },
  kpi_entities: { es: "entidades", en: "entities" },
  kpi_suppliers: { es: "proveedores", en: "suppliers" },
  kpi_flagged: { es: "con al menos una bandera", en: "with at least one flag" },
  of_contracts: { es: "de los contratos", en: "of contracts" },
  monthly_title: { es: "Valor firmado por mes", en: "Value signed per month" },
  monthly_note: {
    es: "Contratación directa frente al resto de modalidades. El último mes puede estar incompleto.",
    en: "Direct awards versus every other method. The last month may be incomplete.",
  },
  direct: { es: "Contratación directa", en: "Direct award" },
  others: { es: "Otras modalidades", en: "Other methods" },
  methods_title: { es: "Valor por modalidad", en: "Value by procurement method" },
  dist_title: { es: "Distribución del puntaje de riesgo", en: "Risk score distribution" },
  dist_note: { es: "Contratos por tramo de puntaje (0 a 100).", en: "Contracts per score band (0 to 100)." },
  flags_title: { es: "Banderas rojas", en: "Red flags" },
  flag: { es: "Bandera", en: "Flag" },
  severity: { es: "Severidad", en: "Severity" },
  dept_title: { es: "Banderas por cada 100 contratos, por departamento", en: "Flags per 100 contracts, by department" },
  contracts: { es: "Contratos", en: "Contracts" },
  value: { es: "Valor", en: "Value" },
  score: { es: "Puntaje", en: "Score" },
  level: { es: "Nivel", en: "Level" },
  flags: { es: "Banderas", en: "Flags" },
  entity: { es: "Entidad", en: "Entity" },
  supplier: { es: "Proveedor", en: "Supplier" },
  method: { es: "Modalidad", en: "Method" },
  signed: { es: "Firma", en: "Signed" },
  department: { es: "Departamento", en: "Department" },
  all: { es: "Todos", en: "All" },
  search: { es: "Buscar entidad, proveedor u objeto", en: "Search entity, supplier or description" },
  showing: { es: "Mostrando", en: "Showing" },
  of: { es: "de", en: "of" },
  top_note: {
    es: "Los {n} contratos con mayor puntaje. Todos los contratos con algún indicador están en contratos.parquet.",
    en: "The {n} highest-scoring contracts. Every contract with at least one indicator is in contratos.parquet.",
  },
  level_alto: { es: "Alto", en: "High" },
  level_medio: { es: "Medio", en: "Medium" },
  level_bajo: { es: "Bajo", en: "Low" },
  sev_alta: { es: "Alta", en: "High" },
  sev_media: { es: "Media", en: "Medium" },
  sev_baja: { es: "Baja", en: "Low" },
  detail_flags: { es: "Banderas rojas", en: "Red flags" },
  detail_none: { es: "Ninguna bandera; el puntaje viene solo del modelo.", en: "No flags; the score comes from the model alone." },
  detail_model: { es: "Por qué el modelo lo considera inusual", en: "Why the model finds it unusual" },
  detail_model_pct: { es: "Más inusual que el {p} % de los contratos.", en: "More unusual than {p}% of contracts." },
  detail_higher: { es: "más alto de lo típico", en: "higher than typical" },
  detail_lower: { es: "más bajo de lo típico", en: "lower than typical" },
  detail_open: { es: "Ver el proceso en SECOP II", en: "Open the process in SECOP II" },
  detail_object: { es: "Objeto", en: "Description" },
  detail_bidders: { es: "Oferentes", en: "Bidders" },
  detail_days_added: { es: "Días adicionados", en: "Days added" },
  detail_duration: { es: "Duración original", en: "Original duration" },
  days: { es: "días", en: "days" },
  close: { es: "Cerrar", en: "Close" },
  ent_direct: { es: "% directa", en: "% direct" },
  ent_hhi: { es: "HHI", en: "HHI" },
  ent_high: { es: "Riesgo alto", en: "High risk" },
  ent_per100: { es: "Banderas / 100", en: "Flags / 100" },
  ent_suppliers: { es: "Proveedores", en: "Suppliers" },
  ent_note: {
    es: "HHI: índice de concentración de proveedores por valor (0 a 10.000; más de 2.500 es muy concentrado).",
    en: "HHI: supplier concentration by value (0 to 10,000; above 2,500 is highly concentrated).",
  },
  sup_note: {
    es: "Solo empresas. Las personas naturales no se listan por nombre en este tablero.",
    en: "Companies only. Individuals are not listed by name on this dashboard.",
  },
  sup_entities: { es: "Entidades", en: "Entities" },
  sup_first: { es: "Primer contrato", en: "First contract" },
  sup_max: { es: "Puntaje máx.", en: "Max score" },
  q_discarded: { es: "Contratos descartados y por qué", en: "Discarded contracts and why" },
  q_runs: { es: "Corridas de extracción", en: "Extraction runs" },
  q_tests: { es: "Pruebas de dbt", en: "dbt tests" },
  q_model: { es: "Modelo de anomalías", en: "Anomaly model" },
  q_loads: { es: "Filas cargadas por día", en: "Rows loaded per day" },
  q_none: { es: "Sin registros", en: "No records" },
  retry: { es: "Reintentar", en: "Retry" },
  stale: {
    es: "Estos datos tienen {h} horas: la actualización nocturna pudo fallar. Las cifras son las del último día publicado.",
    en: "This data is {h} hours old: the nightly refresh may have failed. Figures are from the last published day.",
  },
  sections: { es: "Secciones", en: "Sections" },
  footer_data: { es: "Datos", en: "Data" },
  download_csv: { es: "Descargar CSV (filtro actual)", en: "Download CSV (current filter)" },
  download_parquet: { es: "Todos los contratos con indicadores (Parquet)", en: "Every contract with an indicator (Parquet)" },
  flag_view: { es: "Ver contratos con esta bandera", en: "See contracts with this flag" },
  q_freshness: { es: "Frescura de las fuentes", en: "Source freshness" },
  q_source: { es: "Fuente", en: "Source" },
  q_age: { es: "Horas desde la última carga", en: "Hours since last load" },
  q_processes: { es: "Procesos", en: "Processes" },
  q_day: { es: "Día", en: "Day" },
  q_run: { es: "Corrida", en: "Run" },
  q_dataset: { es: "Dataset", en: "Dataset" },
  q_mode: { es: "Modo", en: "Mode" },
  q_status: { es: "Estado", en: "Status" },
  q_extracted: { es: "Extraídas", en: "Extracted" },
  q_new: { es: "Nuevas", en: "New" },
  q_changed: { es: "Cambiadas", en: "Changed" },
  q_deleted: { es: "Borradas", en: "Deleted" },
  q_error: { es: "Error", en: "Error" },
  m_levels: { es: "Nivel alto desde {alto}, medio desde {medio}.", en: "High from {alto}, medium from {medio}." },
  m_eval: { es: "Qué tan bien detecta el modelo", en: "How well the model detects" },
  m_eval_note: {
    es: "Se siembran contratos sintéticos con patrones conocidos entre {n} contratos reales, se reentrena el modelo y se mide qué parte de los sembrados queda en el tope del ranking (promedio de {s} semillas).",
    en: "Synthetic contracts with known patterns are planted among {n} real ones, the model is retrained, and we measure how many planted rows land at the top of the ranking (mean over {s} seeds).",
  },
  m_eval_pattern: { es: "Patrón sembrado", en: "Planted pattern" },
  m_eval_top: { es: "En el {k} % superior", en: "In top {k}%" },
  m_eval_median: { es: "Percentil mediano", en: "Median percentile" },
  m_score: { es: "Cómo se calcula el puntaje", en: "How the score is computed" },
  m_limits: { es: "Límites", en: "Limitations" },
  m_privacy: { es: "Privacidad", en: "Privacy" },
  m_sources: { es: "Fuentes", en: "Sources" },
} as const;

export type Key = keyof typeof STRINGS;

const LangContext = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({ lang: "es", setLang: () => {} });

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem("lang") === "en" ? "en" : "es"));
  const set = (l: Lang) => {
    localStorage.setItem("lang", l);
    document.documentElement.lang = l;
    setLang(l);
  };
  setFormatLang(lang);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  return <LangContext.Provider value={{ lang, setLang: set }}>{children}</LangContext.Provider>;
}

export function useT() {
  const { lang, setLang } = useContext(LangContext);
  const t = (key: Key, vars?: Record<string, string | number>) => {
    let s: string = STRINGS[key][lang];
    for (const [k, v] of Object.entries(vars ?? {})) s = s.replace(`{${k}}`, String(v));
    return s;
  };
  return { t, lang, setLang };
}
