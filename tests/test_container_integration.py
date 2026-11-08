"""
Unit and Integration Tests for Container Packaging & Docker Compose Orchestration
(Phase 12 — PKG-01, PKG-04, D-01, D-04, T-12-01, T-12-02)
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def dockerfile_content() -> str:
    """Read Dockerfile content from repository root."""
    df_path = REPO_ROOT / "Dockerfile"
    assert df_path.exists(), f"Dockerfile not found at {df_path}"
    with open(df_path, "r", encoding="utf-8") as f:
        return f.read()


@pytest.fixture
def dockerignore_content() -> list[str]:
    """Read .dockerignore lines from repository root."""
    di_path = REPO_ROOT / ".dockerignore"
    assert di_path.exists(), f".dockerignore not found at {di_path}"
    with open(di_path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]


@pytest.fixture
def docker_compose_config() -> dict:
    """Parse docker-compose.yml configuration as dictionary."""
    dc_path = REPO_ROOT / "docker-compose.yml"
    assert dc_path.exists(), f"docker-compose.yml not found at {dc_path}"
    with open(dc_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_dockerfile_multi_stage_structure(dockerfile_content):
    """Verify Dockerfile defines distinct builder and runner stages using Python 3.12-slim."""
    assert "FROM python:3.12-slim AS builder" in dockerfile_content
    assert "FROM python:3.12-slim AS runner" in dockerfile_content
    assert "COPY --from=builder" in dockerfile_content


def test_dockerfile_non_root_user(dockerfile_content):
    """Verify Dockerfile creates unprivileged appuser (UID 10001) and sets USER 10001:10001 per D-04 and T-12-01."""
    assert "groupadd -g 10001 appgroup" in dockerfile_content
    assert "useradd -u 10001 -g appgroup" in dockerfile_content
    assert "USER 10001:10001" in dockerfile_content


def test_dockerfile_healthcheck_and_ports(dockerfile_content):
    """Verify Dockerfile exposes port 8000 and configures container healthcheck via curl."""
    assert "EXPOSE 8000" in dockerfile_content
    assert "HEALTHCHECK" in dockerfile_content
    assert "http://localhost:8000/health" in dockerfile_content
    assert "uvicorn" in dockerfile_content
    assert "src.service.app:app" in dockerfile_content


def test_dockerignore_exclusions(dockerignore_content):
    """Verify .dockerignore blocks virtualenvs, datasets, git history, and caches."""
    assert any(".venv" in line for line in dockerignore_content)
    assert any(".git" in line for line in dockerignore_content)
    assert any("datasets" in line or "data" in line for line in dockerignore_content)
    assert any(".pcap" in line for line in dockerignore_content)
    assert any("__pycache__" in line for line in dockerignore_content)


def test_docker_compose_syntax_and_structure(docker_compose_config):
    """Verify docker-compose.yml defines valid services with threat-detector."""
    assert "services" in docker_compose_config
    services = docker_compose_config["services"]
    assert "threat-detector" in services

    service = services["threat-detector"]
    assert service.get("container_name") == "ai-ids-threat-detector"
    assert service.get("restart") == "unless-stopped"
    assert "build" in service


def test_docker_compose_port_mapping(docker_compose_config):
    """Verify service maps external port 8000 to internal port 8000."""
    service = docker_compose_config["services"]["threat-detector"]
    ports = service.get("ports", [])
    assert any("8000:8000" in str(p) for p in ports)


def test_docker_compose_readonly_model_volume(docker_compose_config):
    """Verify saved_models directory is mounted with read-only (:ro) flag per D-01 and T-12-02."""
    service = docker_compose_config["services"]["threat-detector"]
    volumes = service.get("volumes", [])
    assert any("saved_models" in str(v) and ":ro" in str(v) for v in volumes), (
        "Expected read-only model volume mount (e.g. ./saved_models:/app/saved_models:ro)"
    )


def test_docker_compose_healthcheck_and_env(docker_compose_config):
    """Verify environment variables and healthcheck are defined in docker-compose.yml."""
    service = docker_compose_config["services"]["threat-detector"]
    env = service.get("environment", [])
    env_str = str(env)
    assert "MODEL_DIR" in env_str
    assert "FUSION_METHOD" in env_str

    hc = service.get("healthcheck", {})
    assert "test" in hc
    assert any("health" in str(elem) for elem in hc["test"])


def test_docker_compose_cli_validation():
    """Execute docker compose config validation subprocess if docker CLI is installed."""
    docker_bin = shutil.which("docker")
    if not docker_bin:
        pytest.skip("Docker CLI not found on host system.")

    result = subprocess.run(
        [docker_bin, "compose", "config", "--quiet"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        # If docker daemon is not running, skip gracefully with warning
        if "daemon" in result.stderr.lower() or "connect" in result.stderr.lower():
            pytest.skip(f"Docker daemon not running: {result.stderr.strip()}")
        pytest.fail(f"docker compose config failed: {result.stderr}")

