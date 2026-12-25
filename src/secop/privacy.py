"""Who counts as a natural person, and pseudonyms for the committed test sample.

``is_person`` mirrors the ``supplier_is_person`` dbt macro: a citizen ID is
always a person, a company-shaped NIT never is, and any other document type is
a person unless the name is clearly an organisation. Keep the two in step
(dbt/tests/macro_cases.sql pins the SQL side, tests/test_privacy.py this one).
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

COMPANY_NAME = re.compile(
    r"(\b(s\.?\s?a\.?\s?s|s\.?\s?a|ltda|inc|llc|gmbh|corp|ltd|limited|s\.?\s?l|e\.?\s?s\.?\s?p|sas|plc|co|ut)"
    r"\.?\b|consorcio|uni[oó]n temporal|fundaci[oó]n|asociaci[oó]n|corporaci[oó]n|cooperativa|sociedad"
    r"|compa[nñ][ií]a|empresa|universidad|instituto|ministerio|municipio|alcald[ií]a|gobernaci[oó]n|hospital"
    r"|e\.\s?s\.\s?e\.?|superintendencia|agencia nacional)",
    re.IGNORECASE,
)
COMPANY_NIT = re.compile(r"^[89][0-9]{8}$")


def normalize_nit(document: str | None) -> str:
    """Mirrors the dbt macro: digits only, and a 10-digit company NIT loses its
    verification digit (``9008387181`` -> ``900838718``)."""
    digits = re.sub(r"\D", "", document or "")
    if len(digits) == 10 and digits[0] in "89":
        return digits[:9]
    return digits


def is_person(tipo: str | None, documento: str | None, nombre: str | None) -> bool:
    tipo = (tipo or "").strip()
    if re.match(r"c.dula de ciudadan", tipo, re.IGNORECASE):
        return True
    if tipo == "NIT":
        return not COMPANY_NIT.match(normalize_nit(documento))
    return not COMPANY_NAME.search(nombre or "")


_FIRST = (
    "Ana",
    "Andrés",
    "Camila",
    "Carlos",
    "Daniela",
    "Diego",
    "Laura",
    "Luis",
    "María",
    "Mateo",
    "Natalia",
    "Pablo",
    "Paula",
    "Santiago",
    "Sofía",
    "Tomás",
    "Valentina",
    "Juan",
    "Lucía",
    "Felipe",
)
_LAST = (
    "Acosta",
    "Benítez",
    "Cárdenas",
    "Duarte",
    "Escobar",
    "Fajardo",
    "Guerrero",
    "Herrera",
    "Ibáñez",
    "Jaramillo",
    "Londoño",
    "Mejía",
    "Narváez",
    "Ospina",
    "Pardo",
    "Quintero",
    "Rojas",
    "Salazar",
    "Trujillo",
    "Uribe",
    "Vargas",
    "Zapata",
)


def _digest(value: str) -> int:
    return int(hashlib.sha256(value.encode("utf-8")).hexdigest(), 16)


def fake_document(document: str) -> str:
    """A stable, made-up 10-digit ID (starts with 19, never a company NIT)."""
    return "19" + str(_digest("doc:" + document) % 10**8).zfill(8)


def fake_name(document: str) -> str:
    h = _digest("name:" + document)
    first = _FIRST[h % len(_FIRST)]
    last1 = _LAST[(h // 97) % len(_LAST)]
    last2 = _LAST[(h // 9973) % len(_LAST)]
    return f"{first} {last1} {last2}".upper()


def _replacer(swaps: dict[str, str]) -> Any:
    """One compiled alternation for all swaps (longest first): thousands of
    names are replaced in a single pass over each text."""
    if not swaps:
        return lambda text: text
    lookup = {k.upper(): v for k, v in swaps.items()}
    pattern = re.compile("|".join(re.escape(k) for k in sorted(swaps, key=len, reverse=True)), re.IGNORECASE)

    def replace(text: Any) -> Any:
        if not isinstance(text, str) or not text:
            return text
        return pattern.sub(lambda m: lookup.get(m.group(0).upper(), m.group(0)), text)

    return replace


FREE_TEXT = ("objeto_del_contrato", "descripcion_del_proceso", "justificacion_modalidad_de")


def pseudonymize(sample: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    """Replace every natural person in the test sample with a made-up one, in place.

    The same real document always maps to the same fake one, so joins between
    contracts, processes and sanctions still hold and every red flag still
    fires. The real data stays on datos.gov.co; the repository never holds it.
    """
    docs: dict[str, str] = {}
    names: dict[str, str] = {}

    def person(tipo: Any, doc: Any, name: Any) -> None:
        raw = str(doc or "").strip()
        key = normalize_nit(raw)
        if not key or not is_person(tipo, raw, name):
            return
        # keyed by the normalized document, as dbt joins on it
        fake = fake_document(key)
        docs.setdefault(raw, fake)
        docs.setdefault(key, fake)
        if name and len(str(name).strip()) >= 5:
            names.setdefault(str(name).strip(), fake_name(key))

    for r in sample.get("contratos", []) + sample.get("sancionados", []):
        person(r.get("tipodocproveedor"), r.get("documento_proveedor"), r.get("proveedor_adjudicado"))

    # Inside free text only names that look like a person's are swapped: two
    # words or more, not an organisation, and not part of a place or entity
    # name (a cédula filed as "MIRAFLORES-GUAVIARE" or as the ICBF must not
    # rename the town or the institute in every description).
    places = " | ".join(
        str(r.get(k) or "").upper()
        for r in sample.get("contratos", [])
        for k in ("nombre_entidad", "ciudad", "departamento")
    )
    personal = {
        n: f
        for n, f in names.items()
        if len(n.split()) >= 2 and len(n) >= 8 and n.upper() not in places and not COMPANY_NAME.search(n)
    }
    text_swaps = personal | {d: f for d, f in docs.items() if len(d) >= 5}
    replace = _replacer(text_swaps)

    for r in sample.get("contratos", []) + sample.get("sancionados", []):
        doc = str(r.get("documento_proveedor") or "").strip()
        if doc in docs:
            r["documento_proveedor"] = docs[doc]
            fallback = fake_name(normalize_nit(doc))
            r["proveedor_adjudicado"] = names.get(str(r.get("proveedor_adjudicado") or "").strip(), fallback)
        for field in FREE_TEXT:
            if field in r:
                r[field] = replace(r[field])
    for r in sample.get("procesos", []):
        nit = str(r.get("nit_del_proveedor_adjudicado") or "").strip()
        if nit in docs or normalize_nit(nit) in docs:
            r["nit_del_proveedor_adjudicado"] = docs.get(nit) or docs[normalize_nit(nit)]
    for r in sample.get("sanciones", []):
        name = str(r.get("nombre_proveedor_objeto_de") or "").strip()
        if name and not COMPANY_NAME.search(name):
            r["nombre_proveedor_objeto_de"] = names.get(name, fake_name(name))
        for field in ("descripcion_otro_tipo_de",):
            if field in r:
                r[field] = replace(r[field])
    return {"documents": len(docs), "names": len(names)}
