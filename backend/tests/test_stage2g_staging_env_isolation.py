"""Focused Stage 2G tests for SANCHAY_ENV_FILE Isolation, Staging Env Guardrails,
and CORS / Admin Fail-Closed Verification.
"""

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import app.database as db_mod
from app.database import InMemoryMongoCollection
from app.main import _resolve_cors_configuration, app
from app.services import snapshot_store
import tests.test_stage2d_staging_integration as staging_mod


def test_explicit_staging_env_file_isolation_never_mixes_ordinary_env(tmp_path, monkeypatch):
    # Create an isolated temporary root/backend .env vs explicit staging env file
    fake_root_env = tmp_path / ".env"
    fake_root_env.write_text("ORDINARY_SECRET=should_not_load\n", encoding="utf-8")
    fake_staging_env = tmp_path / ".env.staging.tmp"
    fake_staging_env.write_text(
        "ENVIRONMENT=staging\nSTAGING_DATABASE_NAME=sanchay_staging_db\nONLY_IN_STAGING=yes_isolated\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(db_mod, "root_env", fake_root_env)
    monkeypatch.setattr(db_mod, "backend_env", fake_root_env)
    for var in ("ORDINARY_SECRET", "ONLY_IN_STAGING", "ENVIRONMENT", "STAGING_DATABASE_NAME"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SANCHAY_ENV_FILE", str(fake_staging_env))

    try:
        loaded = db_mod.load_configured_env_file()
        assert loaded == fake_staging_env
        assert os.getenv("ONLY_IN_STAGING") == "yes_isolated"
        assert os.getenv("ORDINARY_SECRET") is None

        # Missing SANCHAY_ENV_FILE fails closed cleanly
        monkeypatch.setenv("SANCHAY_ENV_FILE", str(tmp_path / "does_not_exist.env"))
        with pytest.raises(FileNotFoundError):
            db_mod.load_configured_env_file()
    finally:
        for var in ("ONLY_IN_STAGING", "ENVIRONMENT", "STAGING_DATABASE_NAME"):
            os.environ.pop(var, None)


def test_staging_env_empty_uri_fails_closed_even_if_ordinary_mongodb_uri_set(tmp_path, monkeypatch):
    staging_env = tmp_path / ".env.staging.empty"
    staging_env.write_text(
        "\n".join(
            [
                "ENVIRONMENT=staging",
                "STAGING_MONGODB_URI=",
                "STAGING_DATABASE_NAME=sanchay_staging_db",
                "SANCHAY_ENABLE_STAGING_MONGO_TESTS=true",
                "SANCHAY_STAGING_AUTHORIZED=true",
            ]
        ),
        encoding="utf-8",
    )
    for var in ("ENVIRONMENT", "STAGING_DATABASE_NAME", "SANCHAY_ENABLE_STAGING_MONGO_TESTS", "SANCHAY_STAGING_AUTHORIZED"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SANCHAY_ENV_FILE", str(staging_env))
    monkeypatch.setenv("SANCHAY_ENABLE_STAGING_MONGO_TESTS", "true")
    monkeypatch.setenv("SANCHAY_STAGING_AUTHORIZED", "true")
    monkeypatch.setenv("STAGING_DATABASE_NAME", "sanchay_staging_db")
    monkeypatch.delenv("STAGING_MONGODB_URI", raising=False)
    monkeypatch.setenv("MONGODB_URI", "mongodb://prod-only:secret@prod.example.com/sanchay_db")

    try:
        with pytest.raises(RuntimeError, match="refusing to fall back"):
            staging_mod._validate_staging_environment()

        # When explicit staging SANCHAY_ENV_FILE configures ENVIRONMENT=staging and DATABASE_NAME=sanchay_staging_db,
        # matching MONGODB_URI and STAGING_MONGODB_URI on the dedicated staging cluster is permitted.
        full_staging_env = tmp_path / ".env.staging.full"
        full_staging_env.write_text(
            "\n".join(
                [
                    "ENVIRONMENT=staging",
                    "MONGODB_URI=mongodb+srv://stg_user:stg_pw@sanchay-staging-cluster.example.net/?retryWrites=true&w=majority",
                    "DATABASE_NAME=sanchay_staging_db",
                    "STAGING_MONGODB_URI=mongodb+srv://stg_user:stg_pw@sanchay-staging-cluster.example.net/?retryWrites=true&w=majority",
                    "STAGING_DATABASE_NAME=sanchay_staging_db",
                    "SANCHAY_ENABLE_STAGING_MONGO_TESTS=true",
                    "SANCHAY_STAGING_AUTHORIZED=true",
                ]
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("SANCHAY_ENV_FILE", str(full_staging_env))
        monkeypatch.setenv("DATABASE_NAME", "sanchay_staging_db")
        monkeypatch.setenv("MONGODB_URI", "mongodb+srv://stg_user:stg_pw@sanchay-staging-cluster.example.net/?retryWrites=true&w=majority")
        monkeypatch.setenv("STAGING_MONGODB_URI", "mongodb+srv://stg_user:stg_pw@sanchay-staging-cluster.example.net/?retryWrites=true&w=majority")
        uri_out, db_out = staging_mod._validate_staging_environment()
        assert db_out == "sanchay_staging_db"
        assert "sanchay-staging-cluster.example.net" in uri_out
    finally:
        for var in ("ENVIRONMENT", "DATABASE_NAME", "MONGODB_URI", "STAGING_MONGODB_URI"):
            os.environ.pop(var, None)


def test_staging_cors_strict_and_snapshot_dir_atomic_roundtrip(tmp_path, monkeypatch):
    snap_dir = tmp_path / "durable_staging_snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    snap_col = InMemoryMongoCollection(
        tmp_path / "snap_meta.json",
        primary_key="snapshot_id",
        enforce_unique_key=True,
        unique_compound_indexes=[("source_id", "sha256_hash")],
    )

    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("ALLOWED_CORS_ORIGINS", "http://127.0.0.1:3003,http://localhost:3003")
    monkeypatch.setenv("ALLOW_DEV_ADMIN_KEY", "false")

    origins, creds = _resolve_cors_configuration()
    assert origins == ["http://127.0.0.1:3003", "http://localhost:3003"]
    assert creds is True

    # Real disk artifact write + read + SHA-256 verification inside SANCHAY_SNAPSHOT_DIR
    payload = b"<html><body><main><h1>Stage 2G Probe</h1><p>Verify atomic write.</p></main></body></html>"
    expected_sha = hashlib.sha256(payload).hexdigest()
    res = snapshot_store.save_snapshot(
        source_id="src_stage2g_probe",
        source_url="https://example.gov.in/probe",
        final_url="https://example.gov.in/probe",
        http_status=200,
        content_type="text/html; charset=utf-8",
        content_bytes=payload,
        collection_method="http_html",
        snapshot_col=snap_col,
        snapshot_dir=snap_dir,
    )
    assert res["created"] is True
    ref_path = snap_dir / res["snapshot"]["storage_reference"]
    assert ref_path.is_file()
    assert hashlib.sha256(ref_path.read_bytes()).hexdigest() == expected_sha
