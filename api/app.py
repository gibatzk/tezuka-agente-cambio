"""
Servidor FastAPI local do agente de câmbio.

Uso:
    uvicorn api.app:app --reload --port 8000

Endpoint:
    POST /chat
    Header: X-Secret: <API_SHARED_SECRET>
    Body:   {"session_id": "abc", "mensagem": "Qual o dólar hoje?"}
"""
from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, field_validator

load_dotenv()

from agente.agent import criar_agente  # noqa: E402 — após load_dotenv

app = FastAPI(title="Agente de Câmbio", version="1.0.0")

_SECRET = os.getenv("API_SHARED_SECRET", "")


class ChatRequest(BaseModel):
    session_id: str
    mensagem: str

    @field_validator("session_id")
    @classmethod
    def _valida_session(cls, v: str) -> str:
        from agente.guardrails import validar_entrada
        validar_entrada("ok", v)  # valida só o session_id
        return v

    @field_validator("mensagem")
    @classmethod
    def _valida_mensagem(cls, v: str) -> str:
        from agente.guardrails import validar_entrada
        validar_entrada(v, "ok")  # valida só a mensagem
        return v


class ChatResponse(BaseModel):
    resposta: str
    session_id: str


@lru_cache(maxsize=256)
def _get_agente(session_id: str):
    return criar_agente(session_id)


@app.post("/chat", response_model=ChatResponse)
def chat(
    req: ChatRequest,
    x_secret: str | None = Header(default=None, alias="X-Secret"),
) -> ChatResponse:
    if _SECRET and x_secret != _SECRET:
        raise HTTPException(status_code=401, detail="Unauthorized")

    agente = _get_agente(req.session_id)
    resposta = agente(req.mensagem)
    return ChatResponse(resposta=str(resposta), session_id=req.session_id)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
