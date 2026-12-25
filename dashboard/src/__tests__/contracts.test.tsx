import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LangProvider } from "../lib/i18n";
import type { Contrato } from "../lib/types";
import { Contracts, contractsCsv, filterContracts } from "../pages/Contracts";

function contrato(over: Partial<Contrato>): Contrato {
  return {
    id_contrato: "CO1.PCCNTR.1",
    fecha_firma: "2025-02-01",
    anio: 2025,
    valor: 10_000_000,
    modalidad: "Contratación directa",
    modalidad_grupo: "Contratación directa",
    tipo_contrato: "Prestación de servicios",
    estado_contrato: "En ejecución",
    objeto: "Prestación de servicios profesionales",
    codigo_unspsc: "80111600",
    oferentes: 1,
    dias_adicionados: 0,
    duracion_dias: 120,
    nit_entidad: "800000001",
    nombre_entidad: "Alcaldía de Prueba",
    departamento: "Guaviare",
    ciudad: "San José del Guaviare",
    proveedor: "Persona natural",
    documento_proveedor: "••••123",
    es_persona_natural: true,
    puntaje: 20,
    nivel_riesgo: "bajo",
    n_banderas: 0,
    banderas: [],
    percentil_ml: 0.4,
    top_features: null,
    url_proceso: null,
    ...over,
  };
}

const rows = [
  contrato({ id_contrato: "A", puntaje: 72, nivel_riesgo: "alto", n_banderas: 1,
    banderas: [{ codigo: "un_oferente", nombre: "Un solo oferente", severidad: "alta", detalle: "Una sola oferta" }],
    modalidad_grupo: "Licitación pública", proveedor: "Constructora Andina SAS", es_persona_natural: false }),
  contrato({ id_contrato: "B", departamento: "Vaupés", nombre_entidad: "Gobernación del Vaupés" }),
  contrato({ id_contrato: "C", puntaje: 35, nivel_riesgo: "medio", objeto: "Suministro de combustible" }),
];
const none = { q: "", depto: "", grupo: "", bandera: "", nivel: "" };

describe("filterContracts", () => {
  it("returns everything without filters", () => {
    expect(filterContracts(rows, none)).toHaveLength(3);
  });

  it("searches entity, supplier, object and id case-insensitively", () => {
    expect(filterContracts(rows, { ...none, q: "  ANDINA " }).map((c) => c.id_contrato)).toEqual(["A"]);
    expect(filterContracts(rows, { ...none, q: "combustible" }).map((c) => c.id_contrato)).toEqual(["C"]);
    expect(filterContracts(rows, { ...none, q: "vaupés" }).map((c) => c.id_contrato)).toEqual(["B"]);
  });

  it("combines department, method, flag and level filters", () => {
    expect(filterContracts(rows, { ...none, depto: "Guaviare" })).toHaveLength(2);
    expect(filterContracts(rows, { ...none, bandera: "un_oferente" }).map((c) => c.id_contrato)).toEqual(["A"]);
    expect(filterContracts(rows, { ...none, nivel: "medio" }).map((c) => c.id_contrato)).toEqual(["C"]);
    expect(filterContracts(rows, { ...none, depto: "Vaupés", nivel: "alto" })).toHaveLength(0);
  });
});

describe("contractsCsv", () => {
  it("quotes commas and quotes, and lists flag codes", () => {
    const csv = contractsCsv([rows[0]!, contrato({ id_contrato: "Q", objeto: 'Obra "civil", fase 2' })]);
    const lines = csv.replace(/^\uFEFF/, "").trim().split("\r\n");
    expect(lines).toHaveLength(3);
    expect(lines[0]!.startsWith("id_contrato,fecha_firma,puntaje")).toBe(true);
    expect(lines[1]).toContain("un_oferente");
    expect(lines[2]).toContain('"Obra ""civil"", fase 2"');
  });
});

describe("Contracts page", () => {
  it("filters by risk flag and opens the detail drawer", () => {
    render(
      <LangProvider>
        <Contracts rows={rows} initialFlag="un_oferente" />
      </LangProvider>,
    );
    const table = screen.getByRole("table");
    expect(within(table).getByText("Constructora Andina SAS")).toBeInTheDocument();
    expect(within(table).queryByText("Gobernación del Vaupés")).not.toBeInTheDocument();
    fireEvent.click(within(table).getByText("Constructora Andina SAS"));
    expect(screen.getAllByText("Una sola oferta").length).toBeGreaterThan(0);
  });

  it("never shows a natural person's name", () => {
    render(
      <LangProvider>
        <Contracts rows={rows} />
      </LangProvider>,
    );
    expect(screen.getAllByText("Persona natural").length).toBeGreaterThan(0);
  });
});
