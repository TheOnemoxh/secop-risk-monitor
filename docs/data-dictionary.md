# Data dictionary

The public interface of the pipeline is the set of files the export writes to
`dashboard/public/data/` (served at `/data/` on the dashboard). Every amount is
in Colombian pesos (COP), every date is ISO 8601, and every natural person is
masked before the file is written.

## summary.json

| Field | Meaning |
|---|---|
| `generated_at` | When the export ran (UTC). The dashboard warns when it is more than 36 h old. |
| `window_start` | First signing date analysed. |
| `metodologia` | Score weights and thresholds used by dbt (`peso_banderas`, `peso_anomalia`, `umbral_alto`, `umbral_medio`, `sancion_vigencia_anios`). |
| `kpis` | Totals: contracts, value, entities, suppliers, % direct awards, contracts per risk level, first and last signing date. |
| `mensual` | Per month: contracts, value, direct-award value, high-risk contracts. |
| `modalidades`, `departamentos` | Contracts, value and high-risk counts per procurement method group and per department. |
| `banderas` | Each red flag with its severity, points, description (es/en), contracts flagged and their value. |
| `distribucion` | Contracts per score band of 10 points. |

## contracts.json

The 2,000 highest-scoring contracts, one object each.

| Field | Meaning |
|---|---|
| `id_contrato` | SECOP II contract id (`CO1.PCCNTR.…`). |
| `puntaje`, `nivel_riesgo` | Combined score 0–100 and its level (`alto`, `medio`, `bajo`). |
| `banderas` | Red flags raised: code, name, severity and a one-line detail. |
| `percentil_ml`, `top_features` | The contract's percentile in the anomaly model and up to three features that make it unusual (robust z-score, direction). |
| `proveedor`, `documento_proveedor`, `es_persona_natural` | Supplier name and document. For a natural person, the name is `Persona natural` and the document is masked (`••••123`). |
| `objeto` | Contract description, cut to 200 characters; a natural person's name and document are replaced inside it. |
| `url_proceso` | Link to the process on `*.secop.gov.co` (other hosts are dropped). |
| other fields | Value, dates, method, type, state, UNSPSC code, bidders, duration, days added, entity and its location. |

## entities.json / suppliers.json

Per entity (top 3,000) and per company supplier (top 2,000): contracts, value,
direct-award share, supplier concentration (HHI), flags per 100 contracts and
high-risk contracts. Natural persons are never listed in `suppliers.json`.

## quality.json

| Field | Meaning |
|---|---|
| `descartes` | Contracts set aside, with the reason (zero value, no supplier document, implausible value, …). |
| `corridas` | The last 60 extraction runs: mode, status, rows extracted, inserted, updated, deleted, and `error_kind` (`network`, `api_4xx`, `api_5xx`, `load_check`, `database`, `other`). The full error text stays in the warehouse. |
| `cargas_diarias` | Rows loaded per day and dataset. |
| `modelo` | Model version and contracts scored. |
| `dbt` | Result counts of the last dbt build and its number of tests. |
| `frescura` | `dbt source freshness` per raw table: status and hours since the last load. |

## evaluation.json

Planted-anomaly evaluation of the model: for each synthetic pattern, the share
of planted rows in the top 1 % and 5 % of the ranking and their median
percentile, averaged over three seeds.

## contratos.parquet

Every contract with at least one indicator (level above `bajo` or one flag or
more), with the main columns of `contracts.json`. The open download behind the
dashboard.

## Warehouse

| Schema | Contents |
|---|---|
| `raw` | One JSONB payload per source row, with `record_key`, `loaded_at` and `extracted_at`. |
| `meta` | `extract_runs` (one row per run and dataset) and `extract_state` (last successful run). |
| `staging`, `intermediate` | Typed and cleaned rows, enrichment, and one model per red flag. |
| `marts` | `fct_contratos`, `fct_banderas_rojas`, dimensions, `mart_riesgo_contrato` and the entity and supplier summaries. |
| `ml` | `contract_scores` (score and explanation per contract) and `model_registry` (one row per trained model). |

Column-level descriptions live in the dbt YAML files and in the generated dbt
docs (`dbt docs generate`; the nightly job keeps a static copy as an artifact).
