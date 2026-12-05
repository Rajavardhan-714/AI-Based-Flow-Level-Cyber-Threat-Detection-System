"""
Unit and Integration Tests for Container Packaging & Docker Compose Orchestration
(Phase 12 — PKG-01, PKG-04, D-01, D-04, T-12-01, T-12-02)
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from src.service.app import app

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


@pytest.fixture
def sample_e2e_attack_flow() -> dict:
    """Simulated malicious flow telemetry for end-to-end alert verification."""
    return {
        "flow_id": "attack_flow_e2e_01",
        "src_ip": "192.168.1.100",
        "dst_ip": "10.0.0.1",
        "src_port": 54321,
        "dst_port": 80,
        "protocol": 6,
        "timestamp": 1700000500.0,
        "duration": 1.5,
        "features": {
            "Total Fwd Packets": 10.0,
            "Total Backward Packets": 8.0,
            "Total Length of Fwd Packets": 1500.0,
            "Total Length of Bwd Packets": 4000.0,
        },
    }


def test_dockerfile_multi_stage_structure(dockerfile_content):
    """Verify Dockerfile defines distinct, digest-pinned builder and runner stages."""
    from_lines = [
        line.strip()
        for line in dockerfile_content.splitlines()
        if line.startswith("FROM ")
    ]
    assert any(
        line.startswith("FROM python:3.12-slim@sha256:") and line.endswith("AS builder")
        for line in from_lines
    )
    assert any(
        line.startswith("FROM python:3.12-slim@sha256:") and line.endswith("AS runner")
        for line in from_lines
    )
    assert "COPY --from=builder" in dockerfile_content
    assert "--ws-max-size" in dockerfile_content
    assert "--no-server-header" in dockerfile_content
    # Runtime image installs only the service dependency subset.
    assert "requirements-service.txt" in dockerfile_content
    assert "COPY requirements.txt" not in dockerfile_content


def test_service_requirements_exclude_research_stack():
    """Verify the runtime requirements omit the heavy research stack."""
    req_path = REPO_ROOT / "requirements-service.txt"
    assert req_path.exists(), "requirements-service.txt missing"
    lines = [
        line.split("#", 1)[0].strip().lower()
        for line in req_path.read_text(encoding="utf-8").splitlines()
    ]
    packages = {re.split(r"[<>=!~ ]", line, maxsplit=1)[0] for line in lines if line}
    for forbidden in ("torch", "ctgan", "sdv", "streamlit", "shap", "matplotlib", "seaborn"):
        assert forbidden not in packages, f"{forbidden} must not be a service dependency"


def test_service_import_closure_is_lean():
    """Verify importing the service pulls neither the test tree nor research stack."""
    code = (
        "import sys; import src.service.app; "
        "bad = sorted(m for m in sys.modules if m == 'tests' or m.startswith('tests.') "
        "or m.split('.')[0] in {'torch','streamlit','sdv','shap','ctgan'}); "
        "assert not bad, bad"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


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
    assert "CORS_ALLOW_ORIGINS" in env_str
    assert "MAX_WS_FRAME_BYTES" in env_str
    assert "MAX_STREAM_BATCH" in env_str

    hc = service.get("healthcheck", {})
    assert "test" in hc
    assert any("health" in str(elem) for elem in hc["test"])


def test_docker_compose_runtime_hardening(docker_compose_config):
    """Verify the container runs with an immutable root, no caps, and resource limits."""
    service = docker_compose_config["services"]["threat-detector"]
    assert service.get("read_only") is True
    assert service.get("cap_drop") == ["ALL"]
    assert "no-new-privileges:true" in service.get("security_opt", [])
    assert service.get("pids_limit") == 256

    limits = service.get("deploy", {}).get("resources", {}).get("limits", {})
    assert limits.get("cpus") == "2.0"
    assert limits.get("memory") == "2g"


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


def test_docker_compose_up_readiness():
    """Verify live docker compose up command execution when daemon is active per PKG-04."""
    docker_bin = shutil.which("docker")
    if not docker_bin:
        pytest.skip("Docker CLI not found on host system.")

    check = subprocess.run([docker_bin, "info"], capture_output=True, text=True)
    if check.returncode != 0:
        pytest.skip(f"Docker daemon is not running (skipped live compose up): {check.stderr.strip()[:100]}")

    res = subprocess.run(
        [docker_bin, "compose", "up", "--no-start"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"docker compose up --no-start failed: {res.stderr}"


# ==============================================================================
# End-to-End Pipeline & Security Hardening Verification (PKG-04, D-01, D-04)
# ==============================================================================


def test_e2e_flow_to_cef_alert(sample_e2e_attack_flow):
    """Verify feeding simulated attack flow telemetry yields compliant ArcSight CEF alert matching regex."""
    with TestClient(app) as client:
        response = client.post("/predict?format=cef", json=sample_e2e_attack_flow)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/plain")
        cef_pattern = re.compile(
            r"CEF:0\|AI-IDS\|HybridThreatDetector\|1\.2\|THREAT-HYBRID\|.+cs1Label=FusedRisk"
        )
        assert cef_pattern.search(response.text) is not None, f"CEF output failed regex: {response.text}"
        assert "externalId=attack_flow_e2e_01" in response.text
        assert "src=192.168.1.100" in response.text
        assert "dst=10.0.0.1" in response.text


def test_e2e_flow_to_ecs_json_alert(sample_e2e_attack_flow):
    """Verify feeding simulated attack flow telemetry yields valid ECS JSON alert events."""
    with TestClient(app) as client:
        response = client.post("/predict?format=json", json=sample_e2e_attack_flow)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/json")
        records = response.json()
        assert isinstance(records, list)
        assert len(records) == 1
        event = records[0]

        # Validate required ECS top-level keys
        for key in ("@timestamp", "ecs", "event", "source", "destination", "network", "threat", "ai_ids"):
            assert key in event, f"Missing required ECS top-level key: {key}"

        # Validate ISO 8601 UTC timestamp format
        ts = datetime.fromisoformat(event["@timestamp"])
        assert ts.tzinfo is not None

        # Validate threat classification
        assert event["event"]["kind"] == "alert"
        assert event["threat"]["indicator"]["confidence"] in ("low", "medium", "high")
        assert event["threat"]["indicator"]["score"] >= 0.0
        assert event["threat"]["tactic"]["name"] == "Evasion-Resilient Defense"

        # Validate AI-IDS enriched telemetry
        assert event["ai_ids"]["flow_id"] == "attack_flow_e2e_01"
        assert event["ai_ids"]["is_threat"] is True
        assert event["ai_ids"]["fused_risk"] > 0.5


def test_e2e_compose_configuration_and_ports(docker_compose_config):
    """Verify docker-compose configuration contains threat-detector, port 8000, ro volume, and healthcheck."""
    assert "services" in docker_compose_config
    assert "threat-detector" in docker_compose_config["services"]
    service = docker_compose_config["services"]["threat-detector"]

    # Port mapping 8000:8000
    ports = service.get("ports", [])
    assert any("8000:8000" in str(p) for p in ports)

    # Read-only model mount ./saved_models:/app/saved_models:ro
    volumes = service.get("volumes", [])
    assert any("saved_models" in str(v) and ":ro" in str(v) for v in volumes)

    # Healthcheck configuration
    assert "healthcheck" in service
    hc = service["healthcheck"]
    assert any("health" in str(elem) for elem in hc.get("test", []))


def test_e2e_dockerfile_security_hardened(dockerfile_content):
    """Verify Dockerfile enforces non-root UID 10001, curl healthcheck, and a digest-pinned multi-stage build."""
    from_lines = [
        line.strip()
        for line in dockerfile_content.splitlines()
        if line.startswith("FROM ")
    ]
    assert any(
        line.startswith("FROM python:3.12-slim@sha256:") and line.endswith("AS builder")
        for line in from_lines
    )
    assert any(
        line.startswith("FROM python:3.12-slim@sha256:") and line.endswith("AS runner")
        for line in from_lines
    )
    assert "USER 10001:10001" in dockerfile_content or "USER 10001" in dockerfile_content
    assert "HEALTHCHECK" in dockerfile_content
    assert "curl" in dockerfile_content
    assert "saved_models" in dockerfile_content


