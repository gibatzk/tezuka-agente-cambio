"""
Lambda handler de ingestão: reage a uploads de PDF no S3.

Evento S3:
    s3://bucket/normativos/<arquivo>.pdf  →  ingest()  →  s3://bucket/index/latest/

Idempotente: compara sha256 do PDF com o manifest anterior; ignora se igual.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

import boto3

_REGION = os.getenv("AWS_REGION", "us-east-1")
_INDEX_PREFIX = "index/latest/"


def handler(event: dict, context) -> dict:
    s3 = boto3.client("s3", region_name=_REGION)

    registros = event.get("Records", [])
    if not registros:
        return {"statusCode": 400, "body": "Sem registros S3 no evento"}

    resultados = []
    for record in registros:
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]

        if not key.lower().endswith(".pdf"):
            resultados.append({"key": key, "status": "ignorado — não é PDF"})
            continue

        resultado = _processar(s3, bucket, key)
        resultados.append(resultado)

    return {"statusCode": 200, "body": json.dumps(resultados, ensure_ascii=False)}


def _processar(s3, bucket: str, key: str) -> dict:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        pdf_path = tmp / "normativo.pdf"
        out_dir = tmp / "index"
        out_dir.mkdir()

        # Baixa o PDF
        s3.download_file(bucket, key, str(pdf_path))

        # Verifica idempotência via sha256
        sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
        manifest_key = _INDEX_PREFIX + "manifest.json"
        try:
            resp = s3.get_object(Bucket=bucket, Key=manifest_key)
            manifest = json.loads(resp["Body"].read())
            if manifest.get("sha256") == sha:
                return {"key": key, "status": "sem_alteracao", "sha256": sha}
        except s3.exceptions.NoSuchKey:
            pass
        except Exception:
            pass

        # Roda ingestão
        from ingestao.ingest import ingest
        ingest(str(pdf_path), str(out_dir))

        # Publica índice no S3
        for arq in out_dir.iterdir():
            s3_key = _INDEX_PREFIX + arq.name
            s3.upload_file(str(arq), bucket, s3_key)

        return {"key": key, "status": "publicado", "sha256": sha}
