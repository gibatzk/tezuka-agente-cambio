"""
Módulo de ingestão: PDF → índice híbrido (chunks.json + embeddings.npy + bm25 + revogados.json).

Uso local:
    python -m ingestao.ingest --pdf data/Normativo_BC.pdf [--out data/index]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

import boto3
import numpy as np
from rank_bm25 import BM25Okapi

from ingestao.chunker import Chunk, extrair_spans, gerar_chunks

_EMBED_MODEL = os.getenv("BEDROCK_EMBED_MODEL_ID", "amazon.titan-embed-text-v2:0")
_REGION = os.getenv("AWS_REGION", "us-east-1")
_EMBED_DIMS = 1024
_MAX_EMBED_WORKERS = int(os.getenv("EMBED_WORKERS", "2"))


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(65536), b""):
            h.update(blk)
    return h.hexdigest()


def _embed_one(client, texto: str) -> list[float]:
    import time
    body = json.dumps({"inputText": texto[:8192], "dimensions": _EMBED_DIMS, "normalize": True})
    for tentativa in range(5):
        try:
            r = client.invoke_model(
                modelId=_EMBED_MODEL,
                body=body,
                contentType="application/json",
                accept="application/json",
            )
            return json.loads(r["body"].read())["embedding"]
        except client.exceptions.ThrottlingException:
            wait = 2 ** tentativa
            time.sleep(wait)
    raise RuntimeError("Titan: throttling persistente após 5 tentativas.")


def _embed_batch(textos: list[str]) -> np.ndarray:
    profile = os.getenv("AWS_PROFILE")
    session = boto3.Session(profile_name=profile, region_name=_REGION) if profile else boto3.Session(region_name=_REGION)
    client = session.client("bedrock-runtime")
    vectors: list[list[float]] = [None] * len(textos)

    def _worker(i_text):
        i, text = i_text
        vectors[i] = _embed_one(client, text)

    with ThreadPoolExecutor(max_workers=_MAX_EMBED_WORKERS) as ex:
        list(ex.map(_worker, enumerate(textos)))

    return np.array(vectors, dtype=np.float32)


def _tokenize(texto: str) -> list[str]:
    return texto.lower().split()


def ingest(pdf_path: str, out_dir: str | None = None) -> dict:
    """
    Processa o PDF e grava o índice em out_dir.
    Retorna manifest com metadados da ingestão.
    """
    pdf_path = str(pdf_path)
    if out_dir is None:
        out_dir = str(Path(pdf_path).parent.parent / "data" / "index")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    sha = _sha256(pdf_path)

    print(f"[ingest] Extraindo spans de {pdf_path}…")
    spans = extrair_spans(pdf_path)
    print(f"[ingest] {len(spans)} spans extraídos.")

    chunks, revogados = gerar_chunks(spans)
    print(f"[ingest] {len(chunks)} chunks vigentes, {len(revogados)} revogados.")

    if len(chunks) == 0:
        raise ValueError("Nenhum chunk vigente gerado — verifique o PDF.")

    # Serializar chunks
    chunks_data = [asdict(c) for c in chunks]
    (out / "chunks.json").write_text(json.dumps(chunks_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # Revogados
    (out / "revogados.json").write_text(json.dumps(revogados, ensure_ascii=False, indent=2), encoding="utf-8")

    # BM25
    corpus_tokens = [_tokenize(c.texto) for c in chunks]
    bm25 = BM25Okapi(corpus_tokens)
    with open(out / "bm25.pkl", "wb") as f:
        pickle.dump(bm25, f)

    # Embeddings (Bedrock Titan)
    textos = [f"{c.contexto}\n{c.texto}" for c in chunks]
    print(f"[ingest] Gerando {len(textos)} embeddings via Bedrock…")
    matrix = _embed_batch(textos)
    np.save(out / "embeddings.npy", matrix)
    print(f"[ingest] Embeddings gravados: shape {matrix.shape}")

    manifest = {
        "sha256": sha,
        "pdf_path": pdf_path,
        "modelo_embedding": _EMBED_MODEL,
        "n_chunks": len(chunks),
        "n_revogados": len(revogados),
        "dims": _EMBED_DIMS,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[ingest] Índice gravado em {out}")
    return manifest


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    parser = argparse.ArgumentParser(description="Ingere o PDF normativo e gera o índice.")
    parser.add_argument("--pdf", default="data/Normativo_BC.pdf")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    if not Path(args.pdf).exists():
        print(f"Erro: arquivo '{args.pdf}' não encontrado.", file=sys.stderr)
        sys.exit(1)

    result = ingest(args.pdf, args.out)
    print(json.dumps(result, indent=2, ensure_ascii=False))
