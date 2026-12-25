import { lazy, Suspense, useEffect, useState, type ReactNode } from "react";
import { Status } from "./components/ui";
import { ageHours, useData, type Loaded } from "./lib/data";
import { date, int } from "./lib/format";
import { useT, type Key } from "./lib/i18n";
import type { Contrato, Entidad, Evaluation, Proveedor, Quality as Q, Summary } from "./lib/types";

// Each page is its own chunk: the charts library only loads with the Overview.
const Overview = lazy(() => import("./pages/Overview").then((m) => ({ default: m.Overview })));
const Contracts = lazy(() => import("./pages/Contracts").then((m) => ({ default: m.Contracts })));
const Entities = lazy(() => import("./pages/Tables").then((m) => ({ default: m.Entities })));
const Suppliers = lazy(() => import("./pages/Tables").then((m) => ({ default: m.Suppliers })));
const Quality = lazy(() => import("./pages/Quality").then((m) => ({ default: m.Quality })));
const Methodology = lazy(() => import("./pages/Methodology").then((m) => ({ default: m.Methodology })));

const ROUTES: { id: string; label: Key }[] = [
  { id: "panorama", label: "nav_overview" },
  { id: "contratos", label: "nav_contracts" },
  { id: "entidades", label: "nav_entities" },
  { id: "proveedores", label: "nav_suppliers" },
  { id: "calidad", label: "nav_quality" },
  { id: "metodologia", label: "nav_method" },
];

/** The dashboard is older than this when the nightly job has missed a run. */
export const STALE_HOURS = 36;

export type Route = { page: string; params: URLSearchParams };

export function parseRoute(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  return { page: path || "panorama", params: new URLSearchParams(query) };
}

function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash));
  useEffect(() => {
    const on = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

function Ready<T>({ state, children }: { state: Loaded<T>; children: (data: T) => ReactNode }) {
  const { t } = useT();
  if (state.status === "loading") return <Status>{t("loading")}</Status>;
  if (state.status === "error")
    return (
      <Status>
        {t("load_error")}: {state.error}{" "}
        <button className="btn" onClick={state.retry}>
          {t("retry")}
        </button>
      </Status>
    );
  return <>{children(state.data)}</>;
}

const FILES: Record<string, string> = {
  contratos: "contracts.json",
  entidades: "entities.json",
  proveedores: "suppliers.json",
  calidad: "quality.json",
};

function Page({ route, summary }: { route: Route; summary: Loaded<Summary> }) {
  const { t } = useT();
  // Only the file the current page needs is requested.
  const page = useData<unknown>(FILES[route.page] ?? null);
  const evaluation = useData<Evaluation>(route.page === "metodologia" ? "evaluation.json" : null);
  const fallback = <Status>{t("loading")}</Status>;
  let body: ReactNode;
  switch (route.page) {
    case "contratos":
      body = (
        <Ready state={page as Loaded<Contrato[]>}>
          {(rows) => <Contracts key={route.params.toString()} rows={rows} initialFlag={route.params.get("bandera") ?? ""} />}
        </Ready>
      );
      break;
    case "entidades":
      body = <Ready state={page as Loaded<Entidad[]>}>{(rows) => <Entities rows={rows} />}</Ready>;
      break;
    case "proveedores":
      body = <Ready state={page as Loaded<Proveedor[]>}>{(rows) => <Suppliers rows={rows} />}</Ready>;
      break;
    case "calidad":
      body = <Ready state={page as Loaded<Q>}>{(q) => <Quality q={q} />}</Ready>;
      break;
    case "metodologia":
      body = (
        <Ready state={summary}>
          {(s) => <Methodology summary={s} evaluation={evaluation.status === "ready" ? evaluation.data : null} />}
        </Ready>
      );
      break;
    default:
      body = <Ready state={summary}>{(s) => <Overview summary={s} />}</Ready>;
  }
  return <Suspense fallback={fallback}>{body}</Suspense>;
}

export function StaleBanner({ generatedAt, now }: { generatedAt: string; now?: Date }) {
  const { t } = useT();
  const hours = ageHours(generatedAt, now);
  if (hours <= STALE_HOURS || !Number.isFinite(hours)) return null;
  return (
    <div className="stale" role="status">
      {t("stale", { h: int(Math.floor(hours)) })}
    </div>
  );
}

export function App() {
  const { t, lang, setLang } = useT();
  const route = useRoute();
  const summary = useData<Summary>("summary.json");
  return (
    <div className="shell">
      <header className="masthead">
        <div>
          <span className="eyebrow">SECOP II · Colombia</span>
          <h1>{t("title")}</h1>
          <p>{t("subtitle")}</p>
        </div>
        <div className="meta">
          <div className="lang" role="group" aria-label="Language / Idioma">
            <button aria-pressed={lang === "es"} onClick={() => setLang("es")}>
              ES
            </button>
            <button aria-pressed={lang === "en"} onClick={() => setLang("en")}>
              EN
            </button>
          </div>
          {summary.status === "ready" && (
            <div>
              {t("updated")}: {date(summary.data.generated_at)}
              <br />
              {t("window")} {date(summary.data.window_start)}
            </div>
          )}
        </div>
      </header>
      {summary.status === "ready" && <StaleBanner generatedAt={summary.data.generated_at} />}
      <nav className="tabs" aria-label={t("sections")}>
        {ROUTES.map((r) => (
          <a key={r.id} href={`#/${r.id}`} aria-current={route.page === r.id ? "page" : undefined}>
            {t(r.label)}
          </a>
        ))}
      </nav>
      <main>
        <Page route={route} summary={summary} />
      </main>
      <footer>
        {t("footer_data")}: Colombia Compra Eficiente, datos.gov.co · Pipeline: Airflow + dbt + PostgreSQL ·{" "}
        <a href="#/metodologia">{t("nav_method")}</a>
      </footer>
    </div>
  );
}
