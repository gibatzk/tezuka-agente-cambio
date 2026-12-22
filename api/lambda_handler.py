"""
Lambda handler para a Function URL do agente de câmbio.

Evento esperado (Function URL com payload v2):
    {
        "headers": {"x-secret": "..."},
        "body": "{\"session_id\": \"abc\", \"mensagem\": \"...\"}"
    }

Resposta:
    {"statusCode": 200, "body": "{\"resposta\": \"...\", \"session_id\": \"abc\"}"}
"""
from __future__ import annotations

import json
import logging
import os
import traceback

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

_SECRET = os.getenv("API_SHARED_SECRET", "")


def handler(event: dict, context) -> dict:
    # Autenticação
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    if _SECRET and headers.get("x-secret") != _SECRET:
        return _resp(401, {"erro": "Unauthorized"})

    # Parse body
    body_raw = event.get("body", "{}")
    try:
        body = json.loads(body_raw) if isinstance(body_raw, str) else body_raw
    except json.JSONDecodeError:
        return _resp(400, {"erro": "Body JSON inválido"})

    session_id = body.get("session_id", "").strip()
    mensagem = body.get("mensagem", "").strip()

    if not session_id or not mensagem:
        return _resp(400, {"erro": "session_id e mensagem são obrigatórios"})

    # Guardrails
    try:
        from agente.guardrails import validar_entrada
        validar_entrada(mensagem, session_id)
    except ValueError as e:
        return _resp(400, {"erro": str(e)})

    # Agente
    try:
        from agente.agent import criar_agente
        agente = criar_agente(session_id)
        resposta = agente(mensagem)
        return _resp(200, {"resposta": str(resposta), "session_id": session_id})
    except Exception as e:
        logger.error("Erro no agente: %s\n%s", e, traceback.format_exc())
        return _resp(500, {"erro": f"Erro interno: {type(e).__name__}: {e}"})


def _resp(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False),
    }
