"""The person/company rule (Python side of the supplier_is_person macro) and the
pseudonymization of the committed sample."""

from __future__ import annotations

import pytest

from secop.privacy import fake_document, fake_name, is_person, normalize_nit, pseudonymize


@pytest.mark.parametrize(
    ("tipo", "documento", "nombre", "expected"),
    [
        ("NIT", "900123456", "ACME S.A.S.", False),
        ("NIT", "9008387181", "ACME", False),  # verification digit without dash
        ("NIT", "1020304050", "JUAN PÉREZ", True),
        ("NIT", "71234567", "MARÍA GÓMEZ", True),
        ("Cédula de Ciudadanía", "1020304050", "CONSORCIO PEREZ", True),
        ("Cédula de Extranjería", "456789", "ANA SILVA", True),
        ("Pasaporte", "X123", "SIEMENS GMBH", False),
        ("Otro", "123", "GLOBAL SUPPLY LLC", False),
        ("Otro", "123", "UNIÓN TEMPORAL VÍAS 2025", False),
        ("Otro", "123", "UT MIRAFLORES 2026", False),
        ("Otro", "899999239", "INSTITUTO COLOMBIANO DE BIENESTAR FAMILIAR", False),
        ("No Definido", None, None, True),
    ],
)
def test_same_cases_as_the_dbt_macro(
    tipo: str, documento: str | None, nombre: str | None, expected: bool
) -> None:
    assert is_person(tipo, documento, nombre) is expected


def test_normalize_nit_matches_dbt() -> None:
    assert normalize_nit("900.123.456-7") == "900123456"
    assert normalize_nit("9008387181") == "900838718"
    assert normalize_nit("1.020.304.050") == "1020304050"


def test_pseudonyms_are_stable_and_never_company_shaped() -> None:
    assert fake_document("1020304050") == fake_document("1020304050")
    assert fake_document("1020304050") != fake_document("1020304051")
    assert fake_document("1020304050").startswith("19")
    assert len(fake_document("1")) == 10
    assert fake_name("1020304050") == fake_name("1020304050")


def test_pseudonymize_replaces_people_everywhere_and_keeps_companies() -> None:
    sample = {
        "contratos": [
            {
                "tipodocproveedor": "Cédula de Ciudadanía",
                "documento_proveedor": "1.020.304.050",
                "proveedor_adjudicado": "JUAN PÉREZ GÓMEZ",
                "objeto_del_contrato": "Servicios de Juan Pérez Gómez, CC 1020304050, en Mitú",
                "nombre_entidad": "ALCALDÍA DE MITÚ",
                "ciudad": "Mitú",
                "departamento": "Vaupés",
            },
            {
                "tipodocproveedor": "Cédula de Ciudadanía",
                "documento_proveedor": "1999000001",
                "proveedor_adjudicado": "MIRAFLORES-GUAVIARE",  # a place filed as a name
                "objeto_del_contrato": "Obra en MIRAFLORES-GUAVIARE",
            },
            {
                "tipodocproveedor": "NIT",
                "documento_proveedor": "900123456",
                "proveedor_adjudicado": "ACME S.A.S.",
                "objeto_del_contrato": "Interventoría al contrato de JUAN PÉREZ GÓMEZ",
            },
        ],
        "procesos": [
            {"nit_del_proveedor_adjudicado": "1020304050"},
            {"nit_del_proveedor_adjudicado": "900123456"},
        ],
        "sancionados": [
            {
                "tipodocproveedor": "Cédula de Ciudadanía",
                "documento_proveedor": "1020304050",
                "proveedor_adjudicado": "JUAN PÉREZ GÓMEZ",
            }
        ],
        "sanciones": [
            {"nombre_proveedor_objeto_de": "JUAN PÉREZ GÓMEZ"},
            {"nombre_proveedor_objeto_de": "ACME S.A.S."},
        ],
    }
    counts = pseudonymize(sample)
    assert counts["names"] == 2

    person, place, company = sample["contratos"]
    fake_doc = fake_document("1020304050")
    assert person["documento_proveedor"] == fake_doc
    assert person["proveedor_adjudicado"] == fake_name("1020304050")
    assert "PÉREZ" not in person["objeto_del_contrato"].upper()
    assert "1020304050" not in person["objeto_del_contrato"]
    assert "Mitú" in person["objeto_del_contrato"]
    # the same person, wherever they appear, gets the same pseudonym
    assert sample["sancionados"][0]["documento_proveedor"] == fake_doc
    assert sample["procesos"][0]["nit_del_proveedor_adjudicado"] == fake_doc
    assert sample["sanciones"][0]["nombre_proveedor_objeto_de"] == fake_name("1020304050")
    # a place filed as a person's name is replaced as supplier but not in text
    assert place["proveedor_adjudicado"] != "MIRAFLORES-GUAVIARE"
    assert place["objeto_del_contrato"] == "Obra en MIRAFLORES-GUAVIARE"
    # companies stay real
    assert company["documento_proveedor"] == "900123456"
    assert company["proveedor_adjudicado"] == "ACME S.A.S."
    assert "PÉREZ" not in company["objeto_del_contrato"].upper()
    assert sample["procesos"][1]["nit_del_proveedor_adjudicado"] == "900123456"
    assert sample["sanciones"][1]["nombre_proveedor_objeto_de"] == "ACME S.A.S."
