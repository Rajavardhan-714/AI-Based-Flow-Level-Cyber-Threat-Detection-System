# Makefile for AI-Based Cyber Threat Prediction System
# Usage: make <target>

.PHONY: setup data train eval dashboard test lint clean all

# Default Python
PYTHON ?= python
PIP ?= pip

# ============================================================
# Setup
# ============================================================
setup:
	$(PIP) install -r requirements.txt
	@echo "✓ Dependencies installed"

# ============================================================
# Data pipeline
# ============================================================
data:
	$(PYTHON) -m src.data_generation.network_flow_generator
	$(PYTHON) -m src.data_generation.user_behavior_generator
	$(PYTHON) -m src.data_generation.scenario_simulator
	$(PYTHON) -m src.data_generation.synthetic_augmentor
	$(PYTHON) -m src.data_generation.quality_checks
	@echo "✓ Data generation complete"

# ============================================================
# Feature engineering
# ============================================================
features:
	$(PYTHON) -m src.features.behavioral_features
	$(PYTHON) -m src.features.windowing
	$(PYTHON) -m src.features.splitting
	@echo "✓ Feature engineering complete"

# ============================================================
# Model training
# ============================================================
train: features
	$(PYTHON) -m src.models.autoencoder
	$(PYTHON) -m src.models.isolation_forest
	$(PYTHON) -m src.models.classifier
	$(PYTHON) -m src.models.sequence_model
	$(PYTHON) -m src.models.fusion
	@echo "✓ Model training complete"

# ============================================================
# Evaluation
# ============================================================
eval:
	$(PYTHON) -m src.evaluation.tstr
	$(PYTHON) -m src.evaluation.ablation
	$(PYTHON) -m src.evaluation.evasion_test
	$(PYTHON) -m src.evaluation.plots
	@echo "✓ Evaluation complete"

# ============================================================
# Dashboard
# ============================================================
dashboard:
	streamlit run src/dashboard/app.py --server.port 8501

# ============================================================
# Testing & Linting
# ============================================================
test:
	$(PYTHON) -m pytest tests/ -v --tb=short --co -q 2>NUL || $(PYTHON) -m pytest tests/ -v --tb=short

lint:
	$(PYTHON) -m ruff check src/ tests/

# ============================================================
# Utility
# ============================================================
clean:
	@if exist data\synthetic rd /s /q data\synthetic
	@if exist data\processed rd /s /q data\processed
	@mkdir data\synthetic
	@mkdir data\processed
	@echo "✓ Cleaned generated data"

all: setup data train eval
	@echo "✓ Full pipeline complete"
