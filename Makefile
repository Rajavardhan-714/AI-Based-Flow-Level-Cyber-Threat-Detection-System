# Makefile for AI-Based Cyber Threat Detection System
# Canonical entry points only. Override the interpreter when needed, e.g.:
#   make train PYTHON=.venv/Scripts/python.exe   (Windows)
#   make train PYTHON=.venv/bin/python           (Linux/macOS)

.PHONY: help setup data synth train ablation streaming evasion eval dashboard serve test lint \
        frontend-install frontend-build frontend-test docker clean

PYTHON ?= python
PIP    ?= $(PYTHON) -m pip
NPM    ?= npm

# ============================================================
# Help
# ============================================================
help:
	@echo "Available targets:"
	@echo "  setup             Install Python dependencies"
	@echo "  data              Deterministic CIC-IDS2017 split + audit"
	@echo "  synth             Synthetic data quality evaluation / gate"
	@echo "  train             Baseline training (reads data/processed/splits)"
	@echo "  ablation          5-seed augmentation ablation (REPRODUCE.md)"
	@echo "  streaming         Streaming latency benchmark"
	@echo "  evasion           Evasion robustness benchmark"
	@echo "  eval              Streaming + evasion + synthesis benchmarks"
	@echo "  dashboard         Streamlit dashboard"
	@echo "  serve             FastAPI service (uvicorn)"
	@echo "  test              Full pytest suite"
	@echo "  lint              Ruff check (src + tests)"
	@echo "  frontend-install  npm ci in frontend/"
	@echo "  frontend-build    Production frontend build"
	@echo "  frontend-test     Frontend unit tests"
	@echo "  docker            Build and run the service via docker compose"
	@echo "  clean             Remove generated data and caches"

# ============================================================
# Setup
# ============================================================
setup:
	$(PIP) install -r requirements.txt
	@echo "Dependencies installed"

# ============================================================
# Data pipeline
# ============================================================
data:
	$(PYTHON) -m src.data_generation.audit_and_split
	@echo "Splits written to data/processed/splits/"

synth:
	$(PYTHON) scripts/synth_quality_eval.py

# ============================================================
# Model training
# ============================================================
train:
	$(PYTHON) src/models/baseline_trainer.py

ablation:
	$(PYTHON) scripts/run_5seed_ablation_v2.py

# ============================================================
# Evaluation
# ============================================================
streaming:
	$(PYTHON) scripts/run_streaming_benchmark.py

evasion:
	$(PYTHON) scripts/run_evasion_benchmark.py

eval: streaming evasion
	$(PYTHON) scripts/run_generalization_synthesis_benchmark.py --from-cache

# ============================================================
# Apps
# ============================================================
dashboard:
	$(PYTHON) -m streamlit run src/dashboard/app.py --server.port 8501

serve:
	$(PYTHON) -m uvicorn src.service.app:app --host 0.0.0.0 --port 8000

# ============================================================
# Testing & linting
# ============================================================
test:
	$(PYTHON) -m pytest -q -p no:cov

lint:
	$(PYTHON) -m ruff check src tests

# ============================================================
# Frontend
# ============================================================
frontend-install:
	cd frontend && $(NPM) ci

frontend-build:
	cd frontend && $(NPM) run build

frontend-test:
	cd frontend && $(NPM) test

# ============================================================
# Packaging
# ============================================================
docker:
	docker compose up --build

# ============================================================
# Utility
# ============================================================
clean:
	$(PYTHON) -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('data/synthetic', 'data/processed', '.pytest_cache', '.ruff_cache')]"
	@echo "Removed generated data and caches"
