"""
Guardrails do agente:
- Validação de entrada (tamanho, session_id).
- Hook que cancela tool calls além do limite por turno.
"""
from __future__ import annotations

import os
import re

from strands.hooks import BeforeToolCallEvent, HookProvider, HookRegistry

_MAX_INPUT = int(os.getenv("MAX_INPUT_CHARS", "2000"))
_MAX_TOOL_CALLS = int(os.getenv("MAX_TOOL_CALLS_PER_TURN", "8"))
_RE_SESSION_ID = re.compile(r"^[a-zA-Z0-9_\-]{1,128}$")


# ---------------------------------------------------------------------------
# Validação de entrada (chamada antes de criar o agente)
# ---------------------------------------------------------------------------
def validar_entrada(mensagem: str, session_id: str) -> None:
    """Levanta ValueError se a entrada violar as regras de guardrail."""
    if len(mensagem) > _MAX_INPUT:
        raise ValueError(
            f"Mensagem muito longa ({len(mensagem)} chars); máximo {_MAX_INPUT}."
        )
    if not _RE_SESSION_ID.match(session_id):
        raise ValueError(
            "session_id inválido: use apenas letras, números, hífens e underscores (1–128 chars)."
        )


# ---------------------------------------------------------------------------
# Hook de limite de tool calls por turno
# ---------------------------------------------------------------------------
class ToolCallLimiter(HookProvider):
    """Cancela tool calls além de MAX_TOOL_CALLS_PER_TURN por turno."""

    def __init__(self):
        self._contagem = 0

    def reset(self):
        self._contagem = 0

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(BeforeToolCallEvent, self._verificar_limite)

    def _verificar_limite(self, event: BeforeToolCallEvent) -> None:
        self._contagem += 1
        if self._contagem > _MAX_TOOL_CALLS:
            event.cancel_tool(
                f"Limite de {_MAX_TOOL_CALLS} chamadas de tool por turno atingido. "
                "Responda com as informações já obtidas."
            )
