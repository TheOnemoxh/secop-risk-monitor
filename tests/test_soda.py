from __future__ import annotations

import httpx
import pytest
import respx

from secop.soda import Cursor, SodaClient, SodaError

BASE = "https://example.test"
URL = f"{BASE}/resource/abcd-1234.json"


def client() -> SodaClient:
    return SodaClient(BASE, max_retries=2, backoff_s=0)


@respx.mock
def test_keyset_pagination_walks_all_pages_in_key_order() -> None:
    pages = [
        [{"id": "A1"}, {"id": "A2"}],
        [{"id": "A3"}, {"id": "A4"}],
        [{"id": "A5"}],
    ]
    route = respx.get(URL).mock(side_effect=[httpx.Response(200, json=p) for p in pages])

    got = list(client().iter_pages("abcd-1234", key_field="id", page_size=2, where="x = 1"))

    assert [r["id"] for rows, _ in got for r in rows] == ["A1", "A2", "A3", "A4", "A5"]
    assert got[-1][1] == Cursor("id", "A5")
    first, second = (call.request.url.params for call in route.calls[:2])
    assert first["$order"] == "id ASC"
    assert first["$where"] == "(id IS NOT NULL) AND (x = 1)"
    assert second["$where"] == "(id IS NOT NULL) AND (x = 1) AND (id > 'A2')"


@respx.mock
def test_resumes_from_cursor_and_escapes_quotes() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=[]))
    list(client().iter_pages("abcd-1234", key_field="id", since=Cursor("id", "O'Brien")))
    assert route.calls[0].request.url.params["$where"] == "(id IS NOT NULL) AND (id > 'O''Brien')"


@respx.mock
def test_max_rows_caps_the_last_page() -> None:
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(200, json=[{"id": "1"}, {"id": "2"}]),
            httpx.Response(200, json=[{"id": "3"}]),
        ]
    )
    got = list(client().iter_pages("abcd-1234", key_field="id", page_size=2, max_rows=3))
    assert sum(len(rows) for rows, _ in got) == 3
    assert route.calls[1].request.url.params["$limit"] == "1"


@respx.mock
def test_retries_throttling_then_succeeds() -> None:
    route = respx.get(URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "0"}),
            httpx.Response(200, json=[{"n": "7"}]),
        ]
    )
    assert client().query("abcd-1234", {"$select": "count(*) AS n"}) == [{"n": "7"}]
    assert route.call_count == 2


@respx.mock
def test_retries_network_errors() -> None:
    respx.get(URL).mock(side_effect=[httpx.ConnectError("boom"), httpx.Response(200, json=[])])
    assert client().query("abcd-1234", {}) == []


@respx.mock
def test_gives_up_after_max_retries() -> None:
    respx.get(URL).mock(return_value=httpx.Response(503, text="down"))
    with pytest.raises(SodaError, match="503"):
        client().query("abcd-1234", {})


@respx.mock
def test_client_errors_are_not_retried() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(400, json={"message": "bad column"}))
    with pytest.raises(SodaError, match="400"):
        client().query("abcd-1234", {})
    assert route.call_count == 1


@respx.mock
def test_row_without_key_is_an_error() -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, json=[{"other": 1}]))
    with pytest.raises(SodaError, match="without id"):
        list(client().iter_pages("abcd-1234", key_field="id"))


@respx.mock
def test_app_token_header_is_sent() -> None:
    route = respx.get(URL).mock(return_value=httpx.Response(200, json=[]))
    with SodaClient(BASE, app_token="tok") as c:
        c.query("abcd-1234", {})
    assert route.calls[0].request.headers["X-App-Token"] == "tok"


@respx.mock
def test_non_list_payload_is_rejected() -> None:
    respx.get(URL).mock(return_value=httpx.Response(200, json={"error": True}))
    with pytest.raises(SodaError, match="unexpected payload"):
        client().query("abcd-1234", {})


def test_soql_literals_escape_quotes() -> None:
    from secop.soda import soql_in, soql_str

    assert soql_str("O'Brien") == "'O''Brien'"
    assert soql_str("a\\b ñ") == "'a\\b ñ'"
    assert soql_in(["x", "y'z"]) == "('x', 'y''z')"
