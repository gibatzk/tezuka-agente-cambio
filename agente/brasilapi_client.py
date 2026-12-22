"""Cliente HTTP para a BrasilAPI câmbio com retry e normalização."""
from __future__ import annotations

import os
import re
from datetime import date, datetime
from threading import Lock
from typing import Any

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter

_BASE = os.getenv("BRASILAPI_BASE_URL", "https://brasilapi.com.br/api/cambio/v1")
_READ = float(os.getenv("HTTP_TIMEOUT_S", "8"))
_TIMEOUT = httpx.Timeout(timeout=_READ, connect=3.0)
_MAX_RETRIES = int(os.getenv("HTTP_MAX_RETRIES", "3"))

# Mapa de aliases PT-BR → símbolo ISO
_ALIASES: dict[str, str] = {
    "dolar": "USD", "dólar": "USD", "us$": "USD", "usd": "USD",
    "dolar dos estados unidos": "USD", "dólar dos estados unidos": "USD",
    "euro": "EUR", "eur": "EUR", "€": "EUR",
    "libra": "GBP", "gbp": "GBP", "libra esterlina": "GBP",
    "iene": "JPY", "jpy": "JPY",
    "franco suico": "CHF", "franco suíço": "CHF", "chf": "CHF",
    "coroa dinamarquesa": "DKK", "dkk": "DKK",
    "coroa norueguesa": "NOK", "nok": "NOK",
    "coroa sueca": "SEK", "sek": "SEK",
    "dolar australiano": "AUD", "dólar australiano": "AUD", "aud": "AUD",
    "dolar canadense": "CAD", "dólar canadense": "CAD", "cad": "CAD",
}

_moedas_cache: list[dict] | None = None
_moedas_lock = Lock()


def _should_retry(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TimeoutException | httpx.ConnectError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429, 500, 502, 503, 504)
    return False


def _client() -> httpx.Client:
    return httpx.Client(timeout=_TIMEOUT)


@retry(
    retry=retry_if_exception(_should_retry),
    stop=stop_after_attempt(_MAX_RETRIES),
    wait=wait_exponential_jitter(multiplier=0.5, max=2.0),
    reraise=True,
)
def _get(path: str) -> Any:
    with _client() as c:
        r = c.get(f"{_BASE}{path}")
        r.raise_for_status()
        return r.json()


def listar_moedas_raw() -> list[dict]:
    global _moedas_cache
    with _moedas_lock:
        if _moedas_cache is None:
            _moedas_cache = _get("/moedas")
        return _moedas_cache


def _simbolos_validos() -> set[str]:
    try:
        return {m["simbolo"] for m in listar_moedas_raw()}
    except Exception:
        return {"AUD", "CAD", "CHF", "DKK", "EUR", "GBP", "JPY", "NOK", "SEK", "USD"}


def normalizar_moeda(entrada: str) -> str:
    """Converte alias PT-BR para símbolo ISO maiúsculo ou levanta ValueError."""
    s = entrada.strip().upper()
    alias = _ALIASES.get(entrada.strip().lower())
    if alias:
        s = alias
    if s == "BRL":
        raise ValueError("MOEDA_BASE: Real é a moeda de referência; informe a moeda estrangeira.")
    validas = _simbolos_validos()
    if s not in validas:
        raise ValueError(f"MOEDA_INVALIDA: '{entrada}' não é uma moeda disponível. Use: {sorted(validas)}")
    return s


_DATA_RE = re.compile(
    r"^(?:(\d{4})-(\d{2})-(\d{2})"       # YYYY-MM-DD
    r"|(\d{2})[/-](\d{2})[/-](\d{2,4}))$"  # DD/MM/YYYY ou DD-MM-YY
)
_CORTE_REAL = date(1994, 7, 1)
_INICIO_DADOS = date(1984, 11, 28)


def normalizar_data(entrada: str) -> str:
    """Converte para YYYY-MM-DD. Lança ValueError com código de erro."""
    m = _DATA_RE.match(entrada.strip())
    if not m:
        raise ValueError("DATA_INVALIDA: formato não reconhecido (use YYYY-MM-DD ou DD/MM/YYYY).")

    try:
        if m.group(1):
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        else:
            ano_raw = m.group(6)
            ano = int(ano_raw) + 2000 if len(ano_raw) == 2 else int(ano_raw)
            d = date(ano, int(m.group(5)), int(m.group(4)))
    except ValueError:
        raise ValueError("DATA_INVALIDA: data inexistente no calendário.")

    hoje = date.today()
    if d > hoje:
        raise ValueError("DATA_FUTURA: cotações futuras não estão disponíveis.")
    if d == hoje:
        raise ValueError("DATA_HOJE_INDISPONIVEL: cotação do dia corrente não está disponível; use um dia útil anterior.")
    if d < _INICIO_DADOS:
        raise ValueError(f"SEM_DADOS_HISTORICOS: dados disponíveis a partir de {_INICIO_DADOS}.")

    return d.isoformat()


def cotacao_raw(moeda: str, data_iso: str) -> dict:
    """Retorna dict com moeda, data e lista de cotacoes. Levanta httpx.HTTPStatusError em 4xx/5xx."""
    return _get(f"/cotacao/{moeda}/{data_iso}")
