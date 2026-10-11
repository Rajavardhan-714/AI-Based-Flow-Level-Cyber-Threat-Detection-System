#!/usr/bin/env bash
# ============================================================================
# Download Script for Real Security Datasets
# ============================================================================
# This script documents the real datasets used for validation and provides
# download instructions. Due to dataset sizes, automated download may not
# be feasible in all environments.
#
# IMPORTANT: This project uses SIMULATED data as the primary data source.
# Real datasets are used for validation only when available.
# ============================================================================

set -euo pipefail

DATA_DIR="data/raw"
mkdir -p "$DATA_DIR"

echo "============================================================"
echo " Real Dataset Download Instructions"
echo "============================================================"
echo ""
echo "1. CIC-IDS2017 (Canadian Institute for Cybersecurity)"
echo "   URL:     https://www.unb.ca/cic/datasets/ids-2017.html"
echo "   Size:    ~2.8 GB (CSV files)"
echo "   License: Open for research use"
echo "   Format:  CSV with 80+ flow features"
echo "   Place files in: ${DATA_DIR}/cic-ids-2017/"
echo ""
echo "2. UNSW-NB15 (University of New South Wales)"
echo "   URL:     https://research.unsw.edu.au/projects/unsw-nb15-dataset"
echo "   Size:    ~1.5 GB"
echo "   License: Open for research use"
echo "   Format:  CSV with 49 features"
echo "   Place files in: ${DATA_DIR}/unsw-nb15/"
echo ""
echo "3. CERT Insider Threat (CMU SEI) — r4.2 or later"
echo "   URL:     https://kilthub.cmu.edu/articles/dataset/Insider_Threat_Test_Dataset/12841247"
echo "   Size:    ~2 GB (compressed)"
echo "   License: CMU SEI — request required"
echo "   Format:  CSV (logon, device, email, file, http tables)"
echo "   Place files in: ${DATA_DIR}/cert-insider/"
echo ""
echo "============================================================"
echo " NOTE: If datasets are not available, the project will use"
echo " the built-in simulators. All results will be clearly labeled"
echo " as 'simulated data' in reports and visualizations."
echo "============================================================"
