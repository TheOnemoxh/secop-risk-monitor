import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { parseRoute, StaleBanner } from "../App";
import { ageHours, useData } from "../lib/data";
import { LangProvider } from "../lib/i18n";
import type { Evaluation, Quality as Q, Summary } from "../lib/types";
import { Methodology } from "../pages/Methodology";
import { Quality } from "../pages/Quality";

const summary: Summary = {
  generated_at: "2026-12-23T09:40:00Z",
  window_start: "2024-01-01",
  metodologia: { peso_banderas: 0.6, peso_anomalia: 40, umbral_alto: 55, umbral_medio: 25, sancion_vigencia_anios: 3 },
  kpis: {
    contratos: 10, valor_total: 1, entidades: 1, proveedores: 1, pct_contratacion_directa: 50,
    contratos_riesgo_alto: 1, contratos_riesgo_medio: 1, contratos_con_banderas: 2, desde: "2024-01-01", hasta: "2026-12-22",
  },
  mensual: [], modalidades: [], departamentos: [], banderas: [], distribucion: [],
};

describe("routing", () => {
  it("reads the page and its query", () => {
    expect(parseRoute("").page).toBe("panorama");
    const r = parseRoute("#/contratos?bandera=un_oferente");
    expect(r.page).toBe("contratos");
    expect(r.params.get("bandera")).toBe("un_oferente");
  });
});

describe("stale data banner", () => {
  const now = new Date("2026-12-25T12:00:00Z");
  it("stays hidden for a recent export", () => {
    render(<LangProvider><StaleBanner generatedAt="2026-12-25T09:00:00Z" now={now} /></LangProvider>);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
  it("warns when the nightly job has missed a run", () => {
    render(<LangProvider><StaleBanner generatedAt="2026-12-23T09:00:00Z" now={now} /></LangProvider>);
    expect(screen.getByRole("status")).toHaveTextContent("51");
  });
  it("computes ages", () => {
    expect(ageHours("not a date")).toBe(Infinity);
    expect(ageHours("2026-12-25T10:00:00Z", now)).toBe(2);
  });
});

describe("methodology", () => {
  it("states the weights and thresholds that dbt used", () => {
    const evaluation: Evaluation = {
      contracts: 200000, planted_per_profile: 2000, seeds: [42, 7, 2024],
      profiles: [{ profile: "p", description: "Planted thing", recall_top_1pct: 0.81, recall_top_5pct: 0.97, median_percentile: 99.4 }],
    };
    render(<LangProvider><Methodology summary={summary} evaluation={evaluation} /></LangProvider>);
    expect(screen.getByText(/round\(0\.6 × min/)).toHaveTextContent("40 × percentil_modelo");
    expect(screen.getByText("Nivel alto desde 55, medio desde 25.")).toBeInTheDocument();
    expect(screen.getByText("Planted thing")).toBeInTheDocument();
    expect(screen.getByText("81 %")).toBeInTheDocument();
  });
});

describe("quality page", () => {
  it("shows freshness and the failure class, in the chosen language", () => {
    const q: Q = {
      generated_at: summary.generated_at,
      descartes: [],
      corridas: [{
        run_id: "r1", dataset: "contratos", mode: "incremental", status: "failed", started_at: "", finished_at: null,
        rows_extracted: 0, rows_inserted: 0, rows_updated: 0, rows_skipped: 0, rows_deleted: 0, error_kind: "load_check",
      }],
      cargas_diarias: [], modelo: [], dbt: null,
      frescura: [{ fuente: "secop_contratos", estado: "warn", max_loaded_at: null, horas: 50.5 }],
    };
    render(<LangProvider><Quality q={q} /></LangProvider>);
    expect(screen.getByText("load_check")).toBeInTheDocument();
    expect(screen.getByText("secop_contratos")).toBeInTheDocument();
    expect(screen.getByText("Extraídas")).toBeInTheDocument();
  });
});

function Probe() {
  const s = useData<{ ok: boolean }>("probe.json");
  if (s.status === "error") return <button onClick={s.retry}>retry</button>;
  return <span>{s.status}</span>;
}

describe("data loading", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("retries a failed file instead of replaying the cached error", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response("", { status: 503 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    render(<Probe />);
    const button = await screen.findByText("retry");
    await act(async () => fireEvent.click(button));
    expect(await screen.findByText("ready")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
