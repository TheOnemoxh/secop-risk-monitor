"""``secop fixtures``: the linked sample is fetched with the extractor's own paging."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx

from secop import fixtures
from secop.soda import SodaClient


def test_fetch_builds_a_linked_sample(tmp_path: Path) -> None:
    seen: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        seen.append(params)
        where = params.get("$where", "")
        if "jbjy-vk9h" in request.url.path and "departamento in" in where:
            if "id_contrato >" in where:
                return httpx.Response(200, json=[])
            return httpx.Response(
                200, json=[{"id_contrato": "CO1.PCCNTR.1", "proceso_de_compra": "CO1.BDOS.9"}]
            )
        if "p6dx-8zbt" in request.url.path:
            return httpx.Response(200, json=[])
        if "it5q-hg94" in request.url.path:
            if params.get("$offset", "0") != "0":
                return httpx.Response(200, json=[])
            return httpx.Response(200, json=[{"id_contrato": "CO1.PCCNTR.7", "tipo": "Multa"}])
        if "id_contrato in" in where and "id_contrato >" not in where:
            return httpx.Response(200, json=[{"id_contrato": "CO1.PCCNTR.7", "documento_proveedor": "900"}])
        return httpx.Response(200, json=[])

    client = SodaClient("https://api.test", transport=httpx.MockTransport(handler), backoff_s=0)
    counts = fixtures.fetch(client, ["Vaupés", "San Andrés'"], date(2024, 1, 1), tmp_path)

    assert counts == {"contratos": 1, "procesos": 0, "sanciones": 1, "sancionados": 1}
    contract_where = next(p["$where"] for p in seen if "departamento in" in p.get("$where", ""))
    assert "'San Andrés'''" in contract_where  # quotes escaped, never injected
    sanctions = [p for p in seen if p.get("$order") == ":id"]
    assert sanctions
    assert all(p["$select"] != "*" for p in sanctions)  # only the modelled columns
    manifest = json.loads((tmp_path / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["counts"] == counts
    assert fixtures.load(tmp_path / "sanciones.json.gz") == [{"id_contrato": "CO1.PCCNTR.7", "tipo": "Multa"}]
