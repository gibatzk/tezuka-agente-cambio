"""
U18 — POST /chat retorna 200 com resposta do agente (agente mockado)
U19 — POST /chat sem secret retorna 401
U20 — Lambda de ingestão processa evento S3 e publica índice (S3 mockado com moto)
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from moto import mock_aws
import boto3

# ---------------------------------------------------------------------------
# Fixtures globais
# ---------------------------------------------------------------------------

SEGREDO = "segredo-de-teste"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("API_SHARED_SECRET", SEGREDO)
    monkeypatch.setenv("SESSION_BACKEND", "file")
    monkeypatch.setenv("SESSION_DIR", str(Path(__file__).parent.parent.parent / ".sessions_test"))
    monkeypatch.setenv("INDEX_SOURCE", "local")


# ---------------------------------------------------------------------------
# U18 — POST /chat retorna 200 (agente mockado)
# ---------------------------------------------------------------------------

def _agente_fake(session_id: str):
    """Retorna um objeto callable que simula o agente."""
    mock = MagicMock()
    mock.tool_names = ["listar_moedas"]
    mock.return_value = "USD é o Dólar dos Estados Unidos."
    return mock


def test_u18_chat_ok():
    import api.app as app_mod

    # Limpa o cache do lru_cache para o patch funcionar
    app_mod._get_agente.cache_clear()

    with patch.object(app_mod, "criar_agente", side_effect=_agente_fake):
        app_mod._get_agente.cache_clear()
        client = TestClient(app_mod.app)
        resp = client.post(
            "/chat",
            json={"session_id": "sess-u18", "mensagem": "Qual moeda é USD?"},
            headers={"X-Secret": SEGREDO},
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "resposta" in data
    assert data["session_id"] == "sess-u18"


# ---------------------------------------------------------------------------
# U19 — sem secret retorna 401
# ---------------------------------------------------------------------------

def test_u19_sem_secret_retorna_401():
    from api.app import app
    client = TestClient(app)

    resp = client.post(
        "/chat",
        json={"session_id": "sess-u19", "mensagem": "Teste"},
        # sem header X-Secret
    )
    assert resp.status_code == 401, resp.text


def test_u19_secret_errado_retorna_401():
    from api.app import app
    client = TestClient(app)

    resp = client.post(
        "/chat",
        json={"session_id": "sess-u19b", "mensagem": "Teste"},
        headers={"X-Secret": "errado"},
    )
    assert resp.status_code == 401, resp.text


# ---------------------------------------------------------------------------
# U20 — Lambda de ingestão com S3 mockado
# ---------------------------------------------------------------------------

_PDF_FIXTURE = Path(__file__).parent.parent.parent / "Normativo_BC.pdf"


@pytest.mark.skipif(not _PDF_FIXTURE.exists(), reason="PDF real não disponível")
@mock_aws
def test_u20_ingestao_lambda_publica_indice():
    """Lambda de ingestão baixa PDF do S3, roda ingest() e publica o índice (embeddings mockados)."""
    import numpy as np
    import ingestao.ingest as ingest_mod

    # Mock de _embed_batch: retorna vetores normalizados aleatórios sem chamar Bedrock
    def _embed_fake(textos):
        rng = np.random.default_rng(0)
        mat = rng.random((len(textos), 1024)).astype(np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        return mat / np.where(norms > 0, norms, 1)

    bucket = "tezuka-agente-cambio-test"
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=bucket)
    s3.upload_file(str(_PDF_FIXTURE), bucket, "normativos/Normativo_BC.pdf")

    evento = {
        "Records": [{
            "s3": {
                "bucket": {"name": bucket},
                "object": {"key": "normativos/Normativo_BC.pdf"},
            }
        }]
    }

    with patch.object(ingest_mod, "_embed_batch", side_effect=_embed_fake):
        from ingestao.lambda_handler import handler
        resultado = handler(evento, None)

    assert resultado["statusCode"] == 200
    body = json.loads(resultado["body"])
    assert body[0]["status"] in ("publicado", "sem_alteracao")

    if body[0]["status"] == "publicado":
        objetos = s3.list_objects_v2(Bucket=bucket, Prefix="index/latest/")
        nomes = [o["Key"].split("/")[-1] for o in objetos.get("Contents", [])]
        assert "chunks.json" in nomes
        assert "embeddings.npy" in nomes
        assert "manifest.json" in nomes
