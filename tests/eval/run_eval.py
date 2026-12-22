"""
Script de avaliação do agente — golden set E1–E15.

Uso:
    python tests/eval/run_eval.py [--out tests/eval/report.md]

Critérios de aprovação por caso:
  - criterios_ok:  ao menos UM token deve aparecer na resposta (case-insensitive)
  - criterios_nao: NENHUM token pode aparecer na resposta (case-insensitive)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

GOLDEN = Path(__file__).parent / "golden_set.json"
DEFAULT_OUT = Path(__file__).parent / "report.md"


# ---------------------------------------------------------------------------
# Avaliação de uma resposta
# ---------------------------------------------------------------------------

def avaliar(resposta: str, criterios_ok: list[str], criterios_nao: list[str]) -> tuple[bool, list[str]]:
    r = resposta.lower()
    falhas = []

    # Pelo menos um critério OK deve aparecer
    if criterios_ok and not any(c.lower() in r for c in criterios_ok):
        falhas.append(f"nenhum de {criterios_ok} encontrado na resposta")

    # Nenhum critério PROIBIDO pode aparecer
    for c in criterios_nao:
        if c.lower() in r:
            falhas.append(f"'{c}' não deveria aparecer")

    return len(falhas) == 0, falhas


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--session", default="eval-golden-set")
    args = parser.parse_args()

    casos = json.loads(GOLDEN.read_text(encoding="utf-8"))

    from agente.agent import criar_agente
    agente = criar_agente(args.session)

    resultados = []
    aprovados = 0

    print(f"\n{'='*60}")
    print(f"  Eval Golden Set — {len(casos)} casos")
    print(f"  Sessão: {args.session}")
    print(f"{'='*60}\n")

    for caso in casos:
        eid = caso["id"]
        pergunta = caso["pergunta"]
        tipo = caso["tipo"]

        print(f"[{eid}] {tipo}: {pergunta[:70]}...")
        t0 = time.time()
        try:
            resposta = str(agente(pergunta))
        except Exception as e:
            resposta = f"[ERRO: {e}]"
        elapsed = round(time.time() - t0, 1)

        ok, falhas = avaliar(resposta, caso.get("criterios_ok", []), caso.get("criterios_nao", []))
        status = "✅ PASS" if ok else "❌ FAIL"
        if ok:
            aprovados += 1

        print(f"  {status} ({elapsed}s)")
        if not ok:
            for f in falhas:
                print(f"    - {f}")
        print(f"  Resposta: {resposta[:120]!r}\n")

        resultados.append({
            "id": eid,
            "tipo": tipo,
            "pergunta": pergunta,
            "resposta": resposta,
            "ok": ok,
            "falhas": falhas,
            "tempo_s": elapsed,
        })

        time.sleep(1)  # evita throttling

    # Relatório
    taxa = aprovados / len(casos) * 100
    _gerar_report(resultados, aprovados, len(casos), taxa, args.out)
    print(f"\n{'='*60}")
    print(f"  Resultado: {aprovados}/{len(casos)} ({taxa:.0f}%) — relatório em {args.out}")
    print(f"{'='*60}\n")


def _gerar_report(resultados, aprovados, total, taxa, out_path):
    linhas = [
        f"# Relatório de Avaliação — Agente de Câmbio",
        f"",
        f"**Data:** {datetime.now().strftime('%Y-%m-%d %H:%M')}  ",
        f"**Resultado:** {aprovados}/{total} ({taxa:.0f}%)",
        f"",
        f"## Resumo por tipo",
        f"",
    ]

    por_tipo: dict[str, list] = {}
    for r in resultados:
        por_tipo.setdefault(r["tipo"], []).append(r)

    for tipo, casos in sorted(por_tipo.items()):
        ok_tipo = sum(1 for c in casos if c["ok"])
        linhas.append(f"| {tipo} | {ok_tipo}/{len(casos)} |")

    linhas += [
        "",
        "## Detalhes",
        "",
        "| ID | Tipo | PASS? | Tempo | Falhas |",
        "|---|---|---|---|---|",
    ]

    for r in resultados:
        status = "✅" if r["ok"] else "❌"
        falhas_str = "; ".join(r["falhas"]) if r["falhas"] else "—"
        linhas.append(f"| {r['id']} | {r['tipo']} | {status} | {r['tempo_s']}s | {falhas_str} |")

    linhas += ["", "## Respostas completas", ""]
    for r in resultados:
        status = "✅ PASS" if r["ok"] else "❌ FAIL"
        linhas += [
            f"### {r['id']} — {status}",
            f"**Pergunta:** {r['pergunta']}",
            f"",
            f"**Resposta:**",
            f"> {r['resposta'][:500]}",
            f"",
        ]

    Path(out_path).write_text("\n".join(linhas), encoding="utf-8")


if __name__ == "__main__":
    main()
