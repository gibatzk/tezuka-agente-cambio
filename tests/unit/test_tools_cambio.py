"""Testes determinísticos U1–U11 — sem LLM, sem rede real."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import respx
import httpx

from agente.brasilapi_client import normalizar_moeda, normalizar_data
from agente.tools.cambio import cotacao_na_data, converter_valor, diferenca_cotacao

FIXTURES = Path(__file__).parent.parent / "fixtures" / "brasilapi"
BASE = "https://brasilapi.com.br/api/cambio/v1"


def _fx(nome: str) -> dict | list:
    return json.loads((FIXTURES / nome).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# U1 — normalização de moeda
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("entrada,esperado", [
    ("usd", "USD"), (" Usd ", "USD"), ("dólar", "USD"),
    ("euro", "EUR"), ("€", "EUR"),
    ("libra", "GBP"), ("iene", "JPY"),
])
def test_u1_normalizar_moeda(entrada, esperado):
    assert normalizar_moeda(entrada) == esperado


# ---------------------------------------------------------------------------
# U2 — normalização de data
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("entrada,esperado", [
    ("15/10/2025", "2025-10-15"),
    ("15-10-2025", "2025-10-15"),
    ("2025-10-15", "2025-10-15"),
])
def test_u2_normalizar_data(entrada, esperado):
    assert normalizar_data(entrada) == esperado


# ---------------------------------------------------------------------------
# U3 — moeda BRL e inválida
# ---------------------------------------------------------------------------
def test_u3_moeda_brl():
    with pytest.raises(ValueError, match="MOEDA_BASE"):
        normalizar_moeda("BRL")


def test_u3_moeda_invalida():
    with pytest.raises(ValueError, match="MOEDA_INVALIDA"):
        normalizar_moeda("XYZ")


# ---------------------------------------------------------------------------
# U4 — datas proibidas (sem chamada HTTP)
# ---------------------------------------------------------------------------
def test_u4_data_futura():
    with pytest.raises(ValueError, match="DATA_FUTURA"):
        normalizar_data("2099-01-01")


def test_u4_data_hoje():
    from datetime import date
    hoje = date.today().isoformat()
    with pytest.raises(ValueError, match="DATA_HOJE_INDISPONIVEL"):
        normalizar_data(hoje)


def test_u4_antes_1984():
    with pytest.raises(ValueError, match="SEM_DADOS_HISTORICOS"):
        normalizar_data("1984-01-02")


def test_u4_data_invalida():
    with pytest.raises(ValueError, match="DATA_INVALIDA"):
        normalizar_data("2025-02-30")


# ---------------------------------------------------------------------------
# U5 — cotação USD 2025-10-15 (fixture)
# ---------------------------------------------------------------------------
@respx.mock
def test_u5_cotacao_usd_ok():
    respx.get(f"{BASE}/moedas").mock(return_value=httpx.Response(200, json=_fx("moedas.json")))
    respx.get(f"{BASE}/cotacao/USD/2025-10-15").mock(
        return_value=httpx.Response(200, json=_fx("usd_2025-10-15_ok.json"))
    )
    r = cotacao_na_data("USD", "2025-10-15")
    assert r["ok"] is True
    assert r["cotacao_compra"] == pytest.approx(5.4458, rel=1e-4)
    assert r["cotacao_venda"] == pytest.approx(5.4464, rel=1e-4)
    assert r["data_ajustada"] is False
    assert r["boletim_usado"] == "FECHAMENTO PTAX"


# ---------------------------------------------------------------------------
# U6 — sábado → retorna sexta com data_ajustada=True
# ---------------------------------------------------------------------------
@respx.mock
def test_u6_sabado_ajusta_data():
    respx.get(f"{BASE}/moedas").mock(return_value=httpx.Response(200, json=_fx("moedas.json")))
    respx.get(f"{BASE}/cotacao/USD/2025-10-18").mock(
        return_value=httpx.Response(200, json=_fx("usd_2025-10-18_sabado_retorna_sexta.json"))
    )
    r = cotacao_na_data("USD", "2025-10-18")
    assert r["ok"] is True
    assert r["data_efetiva"] == "2025-10-17"
    assert r["data_ajustada"] is True
    assert any("fim de semana" in a or "feriado" in a for a in r["avisos"])


# ---------------------------------------------------------------------------
# U7 — diferença de cotação com cálculo correto
# ---------------------------------------------------------------------------
@respx.mock
def test_u7_diferenca_cotacao():
    respx.get(f"{BASE}/moedas").mock(return_value=httpx.Response(200, json=_fx("moedas.json")))
    fx15 = _fx("usd_2025-10-15_ok.json")
    respx.get(f"{BASE}/cotacao/USD/2025-10-15").mock(return_value=httpx.Response(200, json=fx15))
    # Usar mesma fixture para a data final (simplificação — valores conferíveis)
    respx.get(f"{BASE}/cotacao/USD/2025-10-17").mock(return_value=httpx.Response(200, json=fx15))
    r = diferenca_cotacao("USD", "2025-10-15", "2025-10-17")
    assert r["ok"] is True
    assert r["variacao_absoluta_venda"] == pytest.approx(0.0, abs=1e-4)


# ---------------------------------------------------------------------------
# U8 — converter 10.000 USD → BRL em 15/10/2025
# ---------------------------------------------------------------------------
@respx.mock
def test_u8_converter_usd_brl():
    respx.get(f"{BASE}/moedas").mock(return_value=httpx.Response(200, json=_fx("moedas.json")))
    respx.get(f"{BASE}/cotacao/USD/2025-10-15").mock(
        return_value=httpx.Response(200, json=_fx("usd_2025-10-15_ok.json"))
    )
    r = converter_valor(10000, "USD", "BRL", "2025-10-15", taxa="venda")
    assert r["ok"] is True
    assert r["valor_convertido"] == pytest.approx(54464.0, rel=1e-4)


# ---------------------------------------------------------------------------
# U9 — retry: 503 × 2 e depois 200
# ---------------------------------------------------------------------------
@respx.mock
def test_u9_retry_503_depois_200():
    respx.get(f"{BASE}/moedas").mock(return_value=httpx.Response(200, json=_fx("moedas.json")))
    route = respx.get(f"{BASE}/cotacao/USD/2025-10-15")
    route.side_effect = [
        httpx.Response(503, text="erro"),
        httpx.Response(503, text="erro"),
        httpx.Response(200, json=_fx("usd_2025-10-15_ok.json")),
    ]
    r = cotacao_na_data("USD", "2025-10-15")
    assert r["ok"] is True
    assert route.call_count == 3


# ---------------------------------------------------------------------------
# U10 — timeout total → ok=False, retentavel=True
# ---------------------------------------------------------------------------
@respx.mock
def test_u10_timeout_total():
    respx.get(f"{BASE}/moedas").mock(return_value=httpx.Response(200, json=_fx("moedas.json")))
    respx.get(f"{BASE}/cotacao/USD/2025-10-15").mock(
        side_effect=httpx.ReadTimeout("timeout", request=None)
    )
    r = cotacao_na_data("USD", "2025-10-15")
    assert r["ok"] is False
    assert r["erro"]["retentavel"] is True


# ---------------------------------------------------------------------------
# U11 — 400 não faz retry
# ---------------------------------------------------------------------------
@respx.mock
def test_u11_400_sem_retry():
    respx.get(f"{BASE}/moedas").mock(return_value=httpx.Response(200, json=_fx("moedas.json")))
    route = respx.get(f"{BASE}/cotacao/USD/2025-10-15").mock(
        return_value=httpx.Response(400, json=_fx("err_data_hoje_400.json"))
    )
    r = cotacao_na_data("USD", "2025-10-15")
    assert r["ok"] is False
    assert route.call_count == 1  # sem retry
