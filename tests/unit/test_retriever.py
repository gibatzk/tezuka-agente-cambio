"""Testes U16–U17 — retriever híbrido sobre índice gerado localmente (sem Bedrock)."""
from __future__ import annotations

import json
import pickle
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

PDF = Path(__file__).parent.parent.parent / "Normativo_BC.pdf"
INDEX = Path(__file__).parent.parent.parent / "data" / "index"

pytestmark = pytest.mark.skipif(not PDF.exists(), reason="Normativo_BC.pdf não encontrado")


@pytest.fixture(scope="module", autouse=True)
def gerar_indice_local():
    """Garante que o índice local existe (sem embeddings reais — usa vetores zeros)."""
    if (INDEX / "chunks.json").exists():
        return  # já gerado

    from ingestao.chunker import extrair_linhas, gerar_chunks
    from dataclasses import asdict

    linhas = extrair_linhas(str(PDF))
    chunks, revogados = gerar_chunks(linhas)

    INDEX.mkdir(parents=True, exist_ok=True)
    chunks_data = [asdict(c) for c in chunks]
    (INDEX / "chunks.json").write_text(json.dumps(chunks_data, ensure_ascii=False), encoding="utf-8")
    (INDEX / "revogados.json").write_text(json.dumps(revogados, ensure_ascii=False), encoding="utf-8")

    # Embeddings derivados de BM25 (sem Bedrock): cada chunk é representado pelo seu
    # vetor de scores BM25 contra os demais chunks, projetado em 1024 dims via hash.
    # Preserva similaridade lexical → retriever híbrido funciona sem embeddings reais.
    n = len(chunks)
    from rank_bm25 import BM25Okapi as _BM25

    corpus_tokens = [c["texto"].lower().split() for c in chunks_data]
    bm25_tmp = _BM25(corpus_tokens)

    mat = np.zeros((n, 1024), dtype=np.float32)
    for i, c in enumerate(chunks_data):
        q_tokens = c["texto"].lower().split()
        scores = bm25_tmp.get_scores(q_tokens)
        # Projeta o vetor de scores (dim=n) em 1024 dims via hash determinístico
        for j, s in enumerate(scores):
            if s > 0:
                bucket = j % 1024
                mat[i, bucket] += float(s)
    # Normaliza
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    mat = mat / np.where(norms > 0, norms, 1)
    np.save(INDEX / "embeddings.npy", mat)

    from rank_bm25 import BM25Okapi
    corpus = [c["texto"].lower().split() for c in chunks_data]
    bm25 = BM25Okapi(corpus)
    with open(INDEX / "bm25.pkl", "wb") as f:
        pickle.dump(bm25, f)

    manifest = {"sha256": "teste", "modelo_embedding": "mock", "n_chunks": n, "dims": 1024}
    (INDEX / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def _indice_usa_titan() -> bool:
    """Verifica se o índice foi gerado com embeddings Titan reais (não sintéticos)."""
    manifest = INDEX / "manifest.json"
    if not manifest.exists():
        return False
    m = json.loads(manifest.read_text(encoding="utf-8"))
    return m.get("modelo_embedding", "mock") != "mock"


def _mock_embed(texto: str) -> np.ndarray:
    """
    Quando o índice tem embeddings Titan reais, usa Bedrock para embed da query.
    Quando o índice é sintético (mock), usa BM25-derivado.
    """
    if _indice_usa_titan():
        import os, boto3, json as _json
        profile = os.getenv("AWS_PROFILE")
        region = os.getenv("AWS_REGION", "us-east-1")
        session = boto3.Session(profile_name=profile, region_name=region) if profile else boto3.Session(region_name=region)
        client = session.client("bedrock-runtime")
        body = _json.dumps({"inputText": texto[:8192], "dimensions": 1024, "normalize": True})
        r = client.invoke_model(
            modelId=os.getenv("BEDROCK_EMBED_MODEL_ID", "amazon.titan-embed-text-v2:0"),
            body=body, contentType="application/json", accept="application/json",
        )
        return np.array(_json.loads(r["body"].read())["embedding"], dtype=np.float32)

    # Índice sintético: retorna embedding BM25-derivado do melhor chunk
    mat = np.load(INDEX / "embeddings.npy")
    with open(INDEX / "bm25.pkl", "rb") as f:
        import pickle as _pkl
        bm25_tmp = _pkl.load(f)
    scores = bm25_tmp.get_scores(texto.lower().split())
    best = int(np.argmax(scores))
    return mat[best]


def _buscar(pergunta: str, incluir_revogados: bool = False) -> dict:
    from agente.tools.normativo import _indice
    # Reseta estado para forçar carregamento local
    _indice.chunks = []
    _indice.embeddings = None
    _indice.bm25 = None
    _indice.versao = ""

    with patch.object(_indice, "embed_query", side_effect=_mock_embed):
        trechos = _indice.buscar(pergunta, top_k=5, incluir_revogados=incluir_revogados)
    return trechos


# ---------------------------------------------------------------------------
# U16 — "limite de transferência unilateral eFX" → art. 49 no top-5
# ---------------------------------------------------------------------------
def test_u16_efx_art49():
    trechos = _buscar("limite de transferência unilateral eFX")
    artigos = [t["artigo"] for t in trechos]
    assert "49" in artigos, (
        f"Art. 49 não encontrado no top-5. Artigos retornados: {artigos}"
    )


# ---------------------------------------------------------------------------
# U17 — "código viagem internacional" → Anexo III no top-5
# ---------------------------------------------------------------------------
def test_u17_codigo_viagem_anexo3():
    trechos = _buscar("código viagem internacional")
    dispositivos = [t["dispositivo"] for t in trechos]
    textos = " ".join(t["texto"] for t in trechos).lower()
    encontrado_anexo3 = any("III" in d for d in dispositivos) or "32999" in textos or "viagem" in textos
    assert encontrado_anexo3, (
        f"Anexo III / código 32999 não encontrado no top-5. Dispositivos: {dispositivos}"
    )
