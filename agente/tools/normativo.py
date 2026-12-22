"""
Tool 04: consultar_normativo — retriever híbrido BM25 + denso (RRF) sobre o índice local/S3.
Carrega o índice uma vez em memória; na AWS recarrega quando latest.json muda.
"""
from __future__ import annotations

import json
import os
import pickle
import re
import threading
import time
from pathlib import Path
from typing import Any

import boto3
import numpy as np
from rank_bm25 import BM25Okapi
from strands import tool

_INDEX_SOURCE = os.getenv("INDEX_SOURCE", "local")
_LOCAL_DIR = Path(os.getenv("INDEX_LOCAL_DIR", "data/index"))
_S3_BUCKET = os.getenv("S3_BUCKET", "")
_INDEX_REFRESH_S = int(os.getenv("INDEX_REFRESH_S", "300"))
_TOP_K = int(os.getenv("RAG_TOP_K", "5"))
_MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.20"))
_RRF_K = 60
_EMBED_MODEL = os.getenv("BEDROCK_EMBED_MODEL_ID", "amazon.titan-embed-text-v2:0")
_REGION = os.getenv("AWS_REGION", "us-east-1")
_EMBED_DIMS = 1024

_RE_ART_REF = re.compile(r"\bart\.?\s*(\d+[-A-Za-z]*)\b", re.IGNORECASE)
_RE_ANEXO_REF = re.compile(r"\banexo\s+([IVXLCDM]+)\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Índice em memória
# ---------------------------------------------------------------------------
class _Indice:
    def __init__(self):
        self.chunks: list[dict] = []
        self.embeddings: np.ndarray | None = None
        self.bm25: BM25Okapi | None = None
        self.revogados: list[dict] = []
        self.versao: str = ""
        self._lock = threading.Lock()
        self._ultimo_check: float = 0.0

    def _tokenize(self, t: str) -> list[str]:
        return t.lower().split()

    def _carregar_local(self):
        d = _LOCAL_DIR
        self.chunks = json.loads((d / "chunks.json").read_text(encoding="utf-8"))
        self.embeddings = np.load(d / "embeddings.npy")
        with open(d / "bm25.pkl", "rb") as f:
            self.bm25 = pickle.load(f)
        rev_path = d / "revogados.json"
        self.revogados = json.loads(rev_path.read_text(encoding="utf-8")) if rev_path.exists() else []
        manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        self.versao = manifest.get("sha256", "local")

    def _carregar_s3(self, prefix: str = "index/latest"):
        import tempfile
        s3 = boto3.client("s3", region_name=_REGION)
        tmp = Path(tempfile.mkdtemp())
        for nome in ("chunks.json", "embeddings.npy", "bm25.pkl", "revogados.json", "manifest.json"):
            key = f"{prefix}/{nome}"
            dest = tmp / nome
            try:
                s3.download_file(_S3_BUCKET, key, str(dest))
            except Exception:
                if nome not in ("revogados.json",):
                    raise
        self.chunks = json.loads((tmp / "chunks.json").read_text(encoding="utf-8"))
        self.embeddings = np.load(tmp / "embeddings.npy")
        with open(tmp / "bm25.pkl", "rb") as f:
            self.bm25 = pickle.load(f)
        rev = tmp / "revogados.json"
        self.revogados = json.loads(rev.read_text(encoding="utf-8")) if rev.exists() else []
        manifest = json.loads((tmp / "manifest.json").read_text(encoding="utf-8"))
        self.versao = manifest.get("sha256", prefix)

    def garantir_carregado(self):
        with self._lock:
            agora = time.time()
            if _INDEX_SOURCE == "local":
                if not self.chunks:
                    self._carregar_local()
                return

            # S3: verifica index/latest/manifest.json a cada INDEX_REFRESH_S
            if agora - self._ultimo_check < _INDEX_REFRESH_S and self.chunks:
                return
            self._ultimo_check = agora
            s3 = boto3.client("s3", region_name=_REGION)
            manifest = json.loads(
                s3.get_object(Bucket=_S3_BUCKET, Key="index/latest/manifest.json")["Body"].read()
            )
            nova_versao = manifest.get("sha256", "")
            if nova_versao != self.versao or not self.chunks:
                self._carregar_s3("index/latest")

    def embed_query(self, texto: str) -> np.ndarray:
        client = boto3.client("bedrock-runtime", region_name=_REGION)
        body = json.dumps({"inputText": texto[:8192], "dimensions": _EMBED_DIMS, "normalize": True})
        r = client.invoke_model(
            modelId=_EMBED_MODEL, body=body,
            contentType="application/json", accept="application/json",
        )
        return np.array(json.loads(r["body"].read())["embedding"], dtype=np.float32)

    def buscar(self, pergunta: str, top_k: int, incluir_revogados: bool) -> list[dict]:
        self.garantir_carregado()
        chunks = self.chunks

        # Atalho por referência direta (art. N ou Anexo X)
        arts = _RE_ART_REF.findall(pergunta)
        anx = _RE_ANEXO_REF.findall(pergunta)
        diretos: list[int] = []
        for a in arts:
            diretos += [i for i, c in enumerate(chunks) if c.get("artigo") == a]
        for x in anx:
            diretos += [i for i, c in enumerate(chunks)
                        if c.get("tipo") == "anexo" and x.upper() in (c.get("anexo") or "").upper()]

        # BM25
        tokens_q = self._tokenize(pergunta)
        bm25_scores = self.bm25.get_scores(tokens_q)
        bm25_rank = {int(i): r + 1 for r, i in enumerate(np.argsort(bm25_scores)[::-1])}

        # Denso
        try:
            qvec = self.embed_query(pergunta)
            sims = self.embeddings @ qvec  # cosine (vetores normalizados)
            denso_rank = {int(i): r + 1 for r, i in enumerate(np.argsort(sims)[::-1])}
            melhor_sim = float(np.max(sims))
        except Exception:
            denso_rank = {}
            melhor_sim = 1.0  # não bloquear por erro de embedding

        # RRF
        indices = set(range(len(chunks)))
        rrf: dict[int, float] = {}
        for i in indices:
            rrf[i] = (
                1.0 / (_RRF_K + bm25_rank.get(i, len(chunks)))
                + 1.0 / (_RRF_K + denso_rank.get(i, len(chunks)))
            )
        # Boost para atalhos
        for i in diretos:
            rrf[i] = rrf.get(i, 0.0) + 1.0

        # Abstenção: score denso muito baixo e sem atalhos
        if melhor_sim < _MIN_SCORE and not diretos:
            return []

        top_idx = sorted(rrf, key=lambda i: rrf[i], reverse=True)[:top_k]
        resultado = []
        for i in top_idx:
            c = chunks[i]
            resultado.append({
                "texto": c["texto"],
                "artigo": c.get("artigo", ""),
                "dispositivo": c.get("contexto", ""),
                "pagina_inicio": c.get("pagina_inicio", 0),
                "pagina_fim": c.get("pagina_fim", 0),
                "status": "vigente",
                "score": round(float(sims[i]) if denso_rank else 0.0, 4),
            })

        if incluir_revogados and diretos:
            arts_encontrados = {chunks[i].get("artigo") for i in diretos}
            for rev in self.revogados:
                if rev.get("artigo") in arts_encontrados:
                    resultado.append({
                        "texto": rev["texto"],
                        "artigo": rev.get("artigo", ""),
                        "dispositivo": f"Art. {rev.get('artigo')} [REVOGADO]",
                        "pagina_inicio": rev.get("pagina", 0),
                        "pagina_fim": rev.get("pagina", 0),
                        "status": "revogado",
                        "score": 0.0,
                    })

        return resultado


_indice = _Indice()


# ---------------------------------------------------------------------------
# Tool 04
# ---------------------------------------------------------------------------
@tool
def consultar_normativo(pergunta: str, incluir_revogados: bool = False) -> dict[str, Any]:
    """
    Consulta a Resolução BCB nº 277/2022 usando busca híbrida (BM25 + semântica).
    Sempre cite artigo e página ao usar o resultado desta tool na resposta.

    Args:
        pergunta: Texto da dúvida sobre o normativo (pode conter referência a artigo ou anexo).
        incluir_revogados: Se True, inclui trechos revogados rotulados como REVOGADO.
                           Usar apenas quando o usuário perguntar sobre redação anterior ou histórico.

    Returns:
        Dicionário com encontrado=True/False e lista de trechos (texto, artigo, dispositivo, páginas, status, score).
    """
    try:
        trechos = _indice.buscar(pergunta, top_k=_TOP_K, incluir_revogados=incluir_revogados)
    except Exception as e:
        return {"ok": False, "erro": {"codigo": "ERRO_RETRIEVER", "mensagem": str(e), "retentavel": False}}

    if not trechos:
        return {"ok": True, "encontrado": False, "trechos": []}

    return {"ok": True, "encontrado": True, "trechos": trechos}
