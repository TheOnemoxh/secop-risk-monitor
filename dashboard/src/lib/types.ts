export type Nivel = "alto" | "medio" | "bajo";
export type Severidad = "alta" | "media" | "baja";

export interface Kpis {
  contratos: number;
  valor_total: number;
  entidades: number;
  proveedores: number;
  pct_contratacion_directa: number;
  contratos_riesgo_alto: number;
  contratos_riesgo_medio: number;
  contratos_con_banderas: number;
  desde: string;
  hasta: string;
}

export interface Mensual {
  mes: string;
  contratos: number;
  valor: number;
  valor_directa: number | null;
  riesgo_alto: number;
}

export interface Modalidad {
  grupo: string;
  contratos: number;
  valor: number;
  riesgo_alto: number;
}

export interface Departamento {
  departamento: string;
  contratos: number;
  valor: number;
  riesgo_alto: number;
  banderas_por_100: number;
}

export interface Bandera {
  codigo: string;
  nombre: string;
  severidad: Severidad;
  puntos: number;
  descripcion: string;
  description_en: string;
  contratos: number;
  valor: number;
}

export interface Metodologia {
  peso_banderas: number;
  peso_anomalia: number;
  umbral_alto: number;
  umbral_medio: number;
  sancion_vigencia_anios: number;
}

export interface Summary {
  generated_at: string;
  window_start: string;
  /** Score weights and thresholds as dbt computed them (absent in older exports). */
  metodologia?: Metodologia;
  kpis: Kpis;
  mensual: Mensual[];
  modalidades: Modalidad[];
  departamentos: Departamento[];
  banderas: Bandera[];
  distribucion: { desde: number; contratos: number }[];
}

export interface BanderaContrato {
  codigo: string;
  nombre: string;
  severidad: Severidad;
  detalle: string;
}

export interface Explicacion {
  feature: string;
  label: string;
  z: number;
  direction: "alto" | "bajo";
}

export interface Contrato {
  id_contrato: string;
  fecha_firma: string;
  anio: number;
  valor: number;
  modalidad: string;
  modalidad_grupo: string;
  tipo_contrato: string | null;
  estado_contrato: string | null;
  objeto: string | null;
  codigo_unspsc: string | null;
  oferentes: number | null;
  dias_adicionados: number;
  duracion_dias: number | null;
  nit_entidad: string;
  nombre_entidad: string;
  departamento: string | null;
  ciudad: string | null;
  proveedor: string;
  documento_proveedor: string;
  es_persona_natural: boolean;
  puntaje: number;
  nivel_riesgo: Nivel;
  n_banderas: number;
  banderas: BanderaContrato[];
  percentil_ml: number | null;
  top_features: Explicacion[] | null;
  url_proceso: string | null;
}

export interface Entidad {
  nit_entidad: string;
  nombre_entidad: string;
  departamento: string | null;
  ciudad: string | null;
  orden: string | null;
  sector: string | null;
  contratos: number;
  valor_total: number;
  proveedores: number;
  pct_contratacion_directa: number;
  pct_valor_directa: number | null;
  hhi: number | null;
  banderas: number;
  banderas_por_100: number;
  contratos_riesgo_alto: number;
  puntaje_promedio: number;
}

export interface Proveedor {
  proveedor_id: string;
  nombre: string;
  documento: string;
  es_pyme: boolean | null;
  primera_firma: string;
  contratos: number;
  entidades: number;
  valor_total: number;
  banderas: number;
  contratos_riesgo_alto: number;
  puntaje_maximo: number;
}

export interface Quality {
  generated_at: string;
  descartes: { motivo: string; contratos: number }[];
  corridas: {
    run_id: string;
    dataset: string;
    mode: string;
    status: string;
    started_at: string;
    finished_at: string | null;
    rows_extracted: number;
    rows_inserted: number;
    rows_updated: number;
    rows_skipped: number;
    rows_deleted?: number | null;
    /** Coarse failure class (network, api_4xx, load_check, ...); the full error stays in the warehouse. */
    error_kind?: string | null;
  }[];
  cargas_diarias: { dia: string; dataset: string; filas: number }[];
  modelo: { model_version: string; contratos: number; scored_at: string }[];
  dbt: { generated_at: string; status: Record<string, number>; tests: number } | null;
  frescura?: { fuente: string; estado: string; max_loaded_at: string | null; horas: number | null }[];
}

export interface Evaluation {
  contracts: number;
  planted_per_profile: number;
  seeds: number[];
  profiles: ({ profile: string; description: string; median_percentile: number } & Record<string, number | string>)[];
}
