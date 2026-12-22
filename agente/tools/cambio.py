"""Tools de câmbio para o agente Strands (01, 02, 03, 05)."""
from __future__ import annotations

import concurrent.futures
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN
from typing import Any

import httpx
from strands import tool

from agente.brasilapi_client import (
    cotacao_raw,
    listar_moedas_raw,
    normalizar_data,
    normalizar_moeda,
)

_QUATRO = Decimal("0.0001")
_DOIS = Decimal("0.01")


def _erro(codigo: str, mensagem: str, retentavel: bool = False, detalhe: str = "") -> dict:
    return {"ok": False, "erro": {"codigo": codigo, "mensagem": mensagem,
                                   "retentavel": retentavel, "detalhe_api": detalhe}}


def _extrair_ptax(cotacoes: list[dict]) -> dict | None:
    """Retorna o boletim FECHAMENTO PTAX ou o último boletim disponível."""
    for c in reversed(cotacoes):
        if c.get("tipo_boletim") == "FECHAMENTO PTAX":
            return c
    return cotacoes[-1] if cotacoes else None


def _cotacao_interna(moeda_raw: str, data_raw: str) -> dict:
    """Lógica central compartilhada entre as tools; retorna dict padronizado."""
    try:
        moeda = normalizar_moeda(moeda_raw)
    except ValueError as e:
        codigo = str(e).split(":")[0]
        return _erro(codigo, str(e))

    try:
        data_iso = normalizar_data(data_raw)
    except ValueError as e:
        codigo = str(e).split(":")[0]
        return _erro(codigo, str(e))

    try:
        raw = cotacao_raw(moeda, data_iso)
    except httpx.HTTPStatusError as e:
        body = e.response.text[:200]
        codigo = "API_4XX" if e.response.status_code < 500 else "API_5XX"
        retentavel = e.response.status_code >= 500
        return _erro(codigo, f"BrasilAPI retornou {e.response.status_code}.", retentavel, body)
    except (httpx.TimeoutException, httpx.ConnectError) as e:
        return _erro("TIMEOUT", f"Falha de conexão com BrasilAPI: {e}", retentavel=True)

    cotacoes = raw.get("cotacoes", [])
    if not cotacoes:
        return _erro("SEM_COTACAO", "BrasilAPI não retornou cotações para esta data.")

    ptax = _extrair_ptax(cotacoes)
    data_efetiva = raw.get("data", data_iso)
    ajustada = data_efetiva != data_iso
    avisos: list[str] = []
    boletim = ptax.get("tipo_boletim", "")

    if boletim != "FECHAMENTO PTAX":
        avisos.append(f"FECHAMENTO PTAX indisponível; usando boletim '{boletim}'.")
    if ajustada:
        avisos.append(
            f"Data solicitada ({data_iso}) não tem cotação (fim de semana/feriado); "
            f"usando o dia útil anterior ({data_efetiva})."
        )
    if date.fromisoformat(data_efetiva) < date(1994, 7, 1):
        avisos.append("Atenção: valor anterior ao Plano Real; pode não estar em BRL.")

    return {
        "ok": True,
        "moeda": moeda,
        "data_solicitada": data_iso,
        "data_efetiva": data_efetiva,
        "data_ajustada": ajustada,
        "boletim_usado": boletim,
        "cotacao_compra": ptax["cotacao_compra"],
        "cotacao_venda": ptax["cotacao_venda"],
        "paridade_compra": ptax.get("paridade_compra"),
        "paridade_venda": ptax.get("paridade_venda"),
        "avisos": avisos,
    }


@tool
def listar_moedas() -> dict[str, Any]:
    """
    Lista as moedas estrangeiras disponíveis para consulta de câmbio.

    Returns:
        Dicionário com ok=True e lista de moedas (simbolo, nome, tipo_moeda).
    """
    try:
        moedas = listar_moedas_raw()
        return {"ok": True, "moedas": moedas}
    except Exception as e:
        return _erro("ERRO_MOEDAS", f"Não foi possível listar moedas: {e}", retentavel=True)


@tool
def cotacao_na_data(moeda: str, data: str) -> dict[str, Any]:
    """
    Retorna a cotação PTAX de fechamento de uma moeda estrangeira em uma data específica.

    Use esta tool para qualquer pergunta sobre o valor de câmbio em uma data passada.
    Datas relativas ("ontem", "semana passada") já devem ter sido convertidas para YYYY-MM-DD
    ou DD/MM/YYYY pelo sistema antes de chamar esta tool.

    Args:
        moeda: Código ISO da moeda (USD, EUR, GBP, JPY, etc.) ou nome em português.
        data: Data no formato YYYY-MM-DD ou DD/MM/YYYY.

    Returns:
        Dicionário com cotacao_compra, cotacao_venda, data_efetiva e avisos.
    """
    return _cotacao_interna(moeda, data)


@tool
def diferenca_cotacao(moeda: str, data_inicial: str, data_final: str) -> dict[str, Any]:
    """
    Calcula a variação da cotação de uma moeda entre duas datas.

    Args:
        moeda: Código ISO ou nome em português da moeda.
        data_inicial: Data inicial (YYYY-MM-DD ou DD/MM/YYYY).
        data_final: Data final (YYYY-MM-DD ou DD/MM/YYYY).

    Returns:
        Cotações nas duas datas e variação absoluta e percentual (PTAX venda).
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(_cotacao_interna, moeda, data_inicial)
        f2 = ex.submit(_cotacao_interna, moeda, data_final)
        r1, r2 = f1.result(), f2.result()

    if not r1["ok"]:
        return r1
    if not r2["ok"]:
        return r2

    # Se datas efetivas iguais (ex.: sábado e domingo ambos recuam para sexta)
    avisos = r1.get("avisos", []) + r2.get("avisos", [])
    if r1["data_efetiva"] == r2["data_efetiva"]:
        avisos.append(
            "As duas datas foram ajustadas para o mesmo dia útil; variação é zero por ajuste de data."
        )

    v1 = Decimal(str(r1["cotacao_venda"]))
    v2 = Decimal(str(r2["cotacao_venda"]))
    var_abs = (v2 - v1).quantize(_QUATRO, ROUND_HALF_EVEN)
    var_pct = ((v2 - v1) / v1 * 100).quantize(_DOIS, ROUND_HALF_EVEN) if v1 else Decimal("0")

    c1 = Decimal(str(r1["cotacao_compra"]))
    c2 = Decimal(str(r2["cotacao_compra"]))
    var_abs_compra = (c2 - c1).quantize(_QUATRO, ROUND_HALF_EVEN)

    return {
        "ok": True,
        "moeda": r1["moeda"],
        "cotacao_inicial": r1,
        "cotacao_final": r2,
        "variacao_absoluta_venda": float(var_abs),
        "variacao_percentual_venda": float(var_pct),
        "variacao_absoluta_compra": float(var_abs_compra),
        "avisos": avisos,
    }


@tool
def converter_valor(
    valor: float,
    moeda_origem: str,
    moeda_destino: str,
    data: str,
    taxa: str = "venda",
) -> dict[str, Any]:
    """
    Converte um valor entre moedas usando PTAX do BCB na data informada.
    Cálculos sempre feitos em código (nunca estimados pelo LLM).

    Args:
        valor: Valor numérico a converter (use ponto como separador decimal).
        moeda_origem: Moeda de origem (ISO ou nome PT-BR). Use BRL para reais.
        moeda_destino: Moeda de destino (ISO ou nome PT-BR). Use BRL para reais.
        data: Data da cotação (YYYY-MM-DD ou DD/MM/YYYY).
        taxa: "venda" (padrão, mais conservador) ou "compra".

    Returns:
        valor_convertido, taxa_aplicada, data_efetiva e fórmula de cálculo.
    """
    taxa = taxa.lower().strip()
    if taxa not in ("venda", "compra"):
        return _erro("TAXA_INVALIDA", "Parâmetro 'taxa' deve ser 'venda' ou 'compra'.")

    campo_taxa = f"cotacao_{taxa}"
    v = Decimal(str(valor))

    # BRL → Estrangeira
    if moeda_origem.strip().upper() == "BRL":
        try:
            dest = normalizar_moeda(moeda_destino)
        except ValueError as e:
            return _erro(str(e).split(":")[0], str(e))
        r = _cotacao_interna(dest, data)
        if not r["ok"]:
            return r
        ptax = Decimal(str(r[campo_taxa]))
        resultado = (v / ptax).quantize(_DOIS, ROUND_HALF_EVEN)
        formula = f"{v} / {ptax} (PTAX {taxa} {dest})"
        return {
            "ok": True,
            "valor_origem": float(v), "moeda_origem": "BRL",
            "valor_convertido": float(resultado), "moeda_destino": dest,
            "taxa_aplicada": float(ptax), "data_efetiva": r["data_efetiva"],
            "data_ajustada": r["data_ajustada"], "avisos": r["avisos"],
            "formula": formula,
        }

    # Estrangeira → BRL
    if moeda_destino.strip().upper() == "BRL":
        try:
            orig = normalizar_moeda(moeda_origem)
        except ValueError as e:
            return _erro(str(e).split(":")[0], str(e))
        r = _cotacao_interna(orig, data)
        if not r["ok"]:
            return r
        ptax = Decimal(str(r[campo_taxa]))
        resultado = (v * ptax).quantize(_DOIS, ROUND_HALF_EVEN)
        formula = f"{v} × {ptax} (PTAX {taxa} {orig})"
        return {
            "ok": True,
            "valor_origem": float(v), "moeda_origem": orig,
            "valor_convertido": float(resultado), "moeda_destino": "BRL",
            "taxa_aplicada": float(ptax), "data_efetiva": r["data_efetiva"],
            "data_ajustada": r["data_ajustada"], "avisos": r["avisos"],
            "formula": formula,
        }

    # Estrangeira → Estrangeira (cruzamento via BRL)
    try:
        orig = normalizar_moeda(moeda_origem)
        dest = normalizar_moeda(moeda_destino)
    except ValueError as e:
        return _erro(str(e).split(":")[0], str(e))

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        ro = ex.submit(_cotacao_interna, orig, data)
        rd = ex.submit(_cotacao_interna, dest, data)
        r_orig, r_dest = ro.result(), rd.result()

    if not r_orig["ok"]:
        return r_orig
    if not r_dest["ok"]:
        return r_dest

    ptax_orig = Decimal(str(r_orig[campo_taxa]))
    ptax_dest = Decimal(str(r_dest[campo_taxa]))
    resultado = (v * ptax_orig / ptax_dest).quantize(_DOIS, ROUND_HALF_EVEN)
    formula = f"{v} × {ptax_orig} / {ptax_dest} (PTAX {taxa} {orig} e {dest})"
    avisos = r_orig.get("avisos", []) + r_dest.get("avisos", [])

    return {
        "ok": True,
        "valor_origem": float(v), "moeda_origem": orig,
        "valor_convertido": float(resultado), "moeda_destino": dest,
        "taxa_aplicada": {"origem_brl": float(ptax_orig), "destino_brl": float(ptax_dest)},
        "data_efetiva": r_orig["data_efetiva"],
        "data_ajustada": r_orig["data_ajustada"] or r_dest["data_ajustada"],
        "avisos": avisos,
        "formula": formula,
    }
