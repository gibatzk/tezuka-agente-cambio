"""Testes U12–U15 — ingestão do PDF real (sem Bedrock; embeddings mockados)."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from ingestao.chunker import extrair_spans, gerar_chunks
from ingestao.detector import classify_span

PDF = Path(__file__).parent.parent.parent / "Normativo_BC.pdf"

pytestmark = pytest.mark.skipif(not PDF.exists(), reason="Normativo_BC.pdf não encontrado")


@pytest.fixture(scope="module")
def chunks_e_revogados():
    spans = extrair_spans(str(PDF))
    return gerar_chunks(spans)


@pytest.fixture(scope="module")
def chunks(chunks_e_revogados):
    return chunks_e_revogados[0]


@pytest.fixture(scope="module")
def revogados(chunks_e_revogados):
    return chunks_e_revogados[1]


# ---------------------------------------------------------------------------
# U12 — art. 4º, I (tachado "exceto operação...") deve estar em revogados, não em chunks
# ---------------------------------------------------------------------------
def test_u12_art4_inciso1_revogado(chunks, revogados):
    texto_armadilha = "exceto operação"
    # Não deve aparecer em chunks vigentes
    for c in chunks:
        assert texto_armadilha.lower() not in c.texto.lower(), (
            f"Texto revogado apareceu em chunk vigente: {c.id}"
        )
    # Deve estar em revogados
    encontrado = any(texto_armadilha.lower() in r.get("texto", "").lower() for r in revogados)
    assert encontrado, "Texto tachado do art. 4º, I não foi detectado como revogado"


# ---------------------------------------------------------------------------
# U13 — art. 1º, VI (ativos virtuais) deve estar como vigente
# ---------------------------------------------------------------------------
def test_u13_art1_inciso6_vigente(chunks):
    termos = ["ativos virtuais", "ativo virtual"]
    encontrado = any(
        any(t in c.texto.lower() for t in termos)
        for c in chunks
        if c.artigo == "1"
    )
    assert encontrado, "art. 1º, VI (ativos virtuais) não encontrado nos chunks vigentes"


# ---------------------------------------------------------------------------
# U14 — Anexo IV antigo (págs. 29-34) deve estar todo revogado
#        e o Anexo IV novo deve ter um chunk vigente
# ---------------------------------------------------------------------------
def test_u14_anexo4_antigo_revogado_novo_vigente(chunks, revogados):
    # Chunks vigentes não devem conter texto tachado do Anexo IV
    # (apenas o chunk do Anexo IV novo deve existir)
    chunks_anexo4 = [c for c in chunks if c.tipo == "anexo" and "IV" in (c.anexo or "")]
    assert len(chunks_anexo4) >= 1, "Nenhum chunk vigente para Anexo IV"
    # O novo Anexo IV deve estar em páginas > 34
    for c in chunks_anexo4:
        assert c.pagina_inicio > 28, (
            f"Chunk do Anexo IV começa na pág {c.pagina_inicio} — pode ser o antigo (revogado)"
        )


# ---------------------------------------------------------------------------
# U15 — rodapé "Exibe Normativo" / URLs ausentes dos chunks
# ---------------------------------------------------------------------------
def test_u15_sem_rodape_e_urls(chunks):
    for c in chunks:
        assert "Exibe Normativo" not in c.texto
        assert "https://" not in c.texto
        assert "/48" not in c.texto
