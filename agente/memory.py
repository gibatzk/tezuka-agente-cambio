"""Fábrica de session manager (FileSessionManager local / S3SessionManager na AWS)."""
from __future__ import annotations

import os
from pathlib import Path

from strands.session import FileSessionManager, S3SessionManager


def criar_session_manager(session_id: str):
    """
    Retorna FileSessionManager (SESSION_BACKEND=file, padrão) ou
    S3SessionManager (SESSION_BACKEND=s3) conforme variável de ambiente.
    """
    backend = os.getenv("SESSION_BACKEND", "file")

    if backend == "s3":
        bucket = os.getenv("S3_BUCKET", "")
        if not bucket:
            raise ValueError("S3_BUCKET é obrigatório quando SESSION_BACKEND=s3")
        # S3_SESSION_REGION aponta para a região do bucket (us-east-1);
        # AWS_REGION é a região da Lambda (us-east-2) — são diferentes neste deploy.
        region = os.getenv("S3_SESSION_REGION", os.getenv("AWS_REGION", "us-east-1"))
        return S3SessionManager(
            session_id=session_id,
            bucket=bucket,
            prefix="sessions/",
            region_name=region,
        )

    # Padrão: arquivo local em .sessions/
    storage_dir = Path(os.getenv("SESSION_DIR", ".sessions"))
    storage_dir.mkdir(parents=True, exist_ok=True)
    return FileSessionManager(session_id=session_id, storage_dir=str(storage_dir))
