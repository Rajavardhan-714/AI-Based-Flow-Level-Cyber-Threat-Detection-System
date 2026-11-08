# Phase 10 Research: Adversarial Evasion Hardening & Robust Regularization

## 1. Root Cause Analysis: Evasion Vulnerability in Hybrid Detector

### Vulnerability Mechanism
In Milestone v1.0, the evasion stress-test (`src/evaluation/evasion_test.py`) simulated feature-space evasion using centroid-directed linear interpolation:
$$X_{\text{adv}} = (1 - \alpha) X_{\text{orig}} + \alpha \mu_{\text{benign}}$$
where $\mu_{\text{benign}}$ is the empirical centroid of benign training flows and $\alpha \in [0.0, 0.5]$ represents the attacker's perturbation intensity.

Empirical evaluation results (`evaluation_results/evasion_robustness.json`) revealed severe degradation:
- **$\alpha = 0.0$ (Clean):** Fused $F_1 = 0.9935$ (Precision $= 0.9949$, Recall $= 0.9921$).
- **$\alpha = 0.1$ (10% Perturbation):** Fused $F_1 = 0.0839$, Recall collapsed to $0.0440$.
- **$\alpha \ge 0.2$ (20% Perturbation):** Fused $F_1 = 0.0000$ (Complete detection blackout; 0 true positives detected).

### Why the Models Collapse
1. **Tree Split Step-Function Cliff:** XGBoost relies on axis-aligned orthogonal decision boundaries. Moving malicious feature values just 10%–20% towards the benign center crosses critical decision thresholds (such as packet size quantiles, flow duration, and TCP window attributes), causing samples to instantly cascade into terminal benign leaves.
2. **UEBA Isolation Forest Vulnerability:** Moving points towards the dense core of the benign distribution directly reduces path length in Isolation Trees, severely lowering anomaly scores.
3. **Late-Fusion Failure:** Since both the supervised classifier ($w=0.7$) and UEBA ($w=0.3$) score perturbed attacks near $0.0$, the linear combination $(0.3 \cdot s_{\text{ueba}} + 0.7 \cdot s_{\text{xgb}})$ remains far below the $0.5$ decision threshold.

---

## 2. Adversarial Training & Hardening Architecture

### Mathematical Formulation
To make the detection engine robust without altering feature definitions or breaking v1.1 contracts (`ADV-04`):
1. **Adversarial Augmentation Generator (`src/features/adversarial_generator.py`):**
   - For a batch of malicious training flows $X_{\text{attack}}$, sample random perturbation intensities $\alpha \sim \mathcal{U}(\alpha_{\min}, \alpha_{\max})$ (with $\alpha_{\max} = 0.35$).
   - Apply centroid perturbation: $X_{\text{adv}} = (1 - \alpha) X_{\text{attack}} + \alpha \mu_{\text{benign}}$.
   - Preserve ground-truth attack labels ($y=1$), forcing the classifier to learn decision boundaries that do not surrender the convex hull between the attack clusters and the benign centroid.
2. **Robust XGBoost Retraining (`src/models/adversarial_trainer.py`):**
   - Blend training set: 50% clean flows + 50% adversarially perturbed attack flows.
   - Regularization hyperparameters:
     - `max_depth = 6` (moderate depth to prevent memorizing exact perturbed points).
     - `min_child_weight = 5` (ensures leaves generalize over smooth neighbourhoods).
     - `reg_lambda = 2.0` (L2 leaf weight regularization).
     - `colsample_bytree = 0.8` (forces ensemble to use redundant feature subsets).
3. **Robust Risk Fusion Recalibration (`src/models/robust_fusion.py`):**
   - Dynamically adjust fusion weights or apply max-pooling / nonlinear soft-or fusion:
     $$S_{\text{robust}} = 1 - (1 - S_{\text{xgb}})(1 - S_{\text{ueba}})$$
     or calibrate optimal threshold $\tau^*$ via precision-recall curve optimization.

---

## 3. Plan Decomposition (Phase 10)

### Plan 10-01: Centroid Adversarial Generator & Augmentation Pipeline
- **Deliverables:** `src/features/adversarial_generator.py`, `tests/test_adversarial_generator.py`.
- **Fulfills:** `ADV-01`, `ADV-04`.
- **Key Functions:**
  - `compute_benign_centroid(df, feature_cols) -> np.ndarray`
  - `generate_centroid_perturbations(attacks_X, centroid, alpha_range=(0.05, 0.35), rng=None) -> np.ndarray`
  - `blend_adversarial_dataset(train_df, feature_cols, blend_ratio=0.5, alpha_range=(0.05, 0.35)) -> pd.DataFrame`

### Plan 10-02: Adversarially Regularized Retraining & Robust Risk Fusion
- **Deliverables:** `src/models/adversarial_trainer.py`, `src/models/robust_fusion.py`, `tests/test_adversarial_trainer.py`.
- **Fulfills:** `ADV-01`, `ADV-02`.
- **Key Functions:**
  - `train_adversarial_xgboost(train_df, feature_cols, params=None) -> xgb.Booster`
  - `RobustRiskFuser` class with configurable threshold and robust fusion rules.
  - Serialization to `saved_models/xgb_adversarial_model.joblib` and `saved_models/robust_fusion_model.pkl`.

### Plan 10-03: Evasion Benchmark Verification & Clean Performance Audit
- **Deliverables:** `scripts/run_evasion_benchmark.py`, `reports/benchmarks/evasion_hardening_benchmark.{json,md}`, `tests/test_evasion_hardening.py`.
- **Fulfills:** `ADV-02`, `ADV-03`, `ADV-04`.
- **Verification Gates:**
  - Fused model $F_1 \ge 0.85$ at $\alpha = 0.2$ (Target met).
  - Clean data ($\alpha = 0.0$) $F_1 \ge 0.9735$ (drop $\le 0.02$).
  - Zero modifications to `FeatureAligner` or prior v1.1 transfer-learning code.

---

## 4. Threat Model & Risks

| Risk | Severity | Mitigation Strategy |
|---|:---:|---|
| False positive rate spike on clean benign traffic | High | Only perturb malicious flows towards benign centroid; never perturb benign flows. Cap blend ratio at 50% and enforce clean $F_1 \ge 0.9735$ in automated tests. |
| Overfitting to the specific mean centroid $\mu_{\text{benign}}$ | Medium | Add Gaussian jitter $\mathcal{N}(0, \sigma^2)$ to centroid during training so the model learns a generalized volume around the centroid rather than a single vector. |
| Incompatible model artifact paths | Low | Save hardened models with distinct filenames (`xgb_adversarial_model.joblib`), keeping original v1.0 models untouched for rollback. |

