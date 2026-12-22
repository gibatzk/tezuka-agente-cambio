"""
CLI interativa do agente de câmbio.

Uso:
    python -m agente.cli [--session ID]

Comandos especiais:
    /sair   — encerra a sessão
    /nova   — inicia nova sessão (gera UUID)
    /sessao — exibe o session_id atual
"""
from __future__ import annotations

import argparse
import uuid

from dotenv import load_dotenv

load_dotenv()


def _banner(session_id: str) -> None:
    print("=" * 60)
    print("  Assistente de Câmbio — Res. BCB 277/2022")
    print(f"  Sessão: {session_id}")
    print("  Digite /sair para encerrar, /nova para nova sessão.")
    print("=" * 60)


def main() -> None:
    parser = argparse.ArgumentParser(description="CLI do Agente de Câmbio")
    parser.add_argument("--session", default=None, help="session_id (UUID gerado se omitido)")
    args = parser.parse_args()

    session_id = args.session or str(uuid.uuid4())

    # Import tardio para não falhar sem .env configurado
    from agente.agent import criar_agente
    agente = criar_agente(session_id)
    _banner(session_id)

    while True:
        try:
            entrada = input("\nVocê: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nEncerrando.")
            break

        if not entrada:
            continue

        if entrada.lower() == "/sair":
            print("Sessão encerrada.")
            break

        if entrada.lower() == "/nova":
            session_id = str(uuid.uuid4())
            agente = criar_agente(session_id)
            _banner(session_id)
            continue

        if entrada.lower() == "/sessao":
            print(f"Sessão atual: {session_id}")
            continue

        try:
            resposta = agente(entrada)
            print(f"\nAgente: {resposta}")
        except Exception as e:
            print(f"\n[Erro] {e}")


if __name__ == "__main__":
    main()
