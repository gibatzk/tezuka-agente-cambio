"""
Fábrica do agente de câmbio (Strands + Bedrock Haiku).
Uso:
    from agente.agent import criar_agente
    agente = criar_agente(session_id="minha-sessao")
    resultado = agente("Qual a cotação do dólar em 15/10/2025?")
"""
from __future__ import annotations

import os

from strands import Agent
from strands.agent.conversation_manager import SlidingWindowConversationManager
from strands.models import BedrockModel

from strands.hooks import BeforeInvocationEvent, HookRegistry

from agente.guardrails import ToolCallLimiter
from agente.memory import criar_session_manager
from agente.prompts import system_prompt
from agente.tools.cambio import (
    converter_valor,
    cotacao_na_data,
    diferenca_cotacao,
    listar_moedas,
)
from agente.tools.normativo import consultar_normativo


class _ResetLimiterOnInvocation:
    """Hook que reseta o ToolCallLimiter a cada nova invocação do agente."""

    def __init__(self, limiter: ToolCallLimiter):
        self._limiter = limiter

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeInvocationEvent, self._reset)

    def _reset(self, event: BeforeInvocationEvent) -> None:
        self._limiter.reset()

_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
_REGION = os.getenv("AWS_REGION", "us-east-1")
_WINDOW = int(os.getenv("MEMORY_WINDOW", "20"))


def criar_agente(session_id: str) -> Agent:
    """
    Cria e retorna um agente Strands configurado para o projeto.
    Cada session_id produz uma instância independente com memória própria.
    """
    # Usa perfil boto3 nomeado quando definido (local dev); em Lambda usa a role.
    aws_profile = os.getenv("AWS_PROFILE")
    if aws_profile:
        import boto3
        boto_session = boto3.Session(profile_name=aws_profile, region_name=_REGION)
        model = BedrockModel(
            model_id=_MODEL_ID,
            boto_session=boto_session,
            temperature=0,
            max_tokens=2048,
        )
    else:
        model = BedrockModel(
            model_id=_MODEL_ID,
            region_name=_REGION,
            temperature=0,
            max_tokens=2048,
        )

    limiter = ToolCallLimiter()
    resetter = _ResetLimiterOnInvocation(limiter)

    agente = Agent(
        model=model,
        tools=[listar_moedas, cotacao_na_data, diferenca_cotacao, converter_valor, consultar_normativo],
        system_prompt=system_prompt(),
        conversation_manager=SlidingWindowConversationManager(window_size=_WINDOW),
        session_manager=criar_session_manager(session_id),
        hooks=[limiter, resetter],
    )

    return agente
