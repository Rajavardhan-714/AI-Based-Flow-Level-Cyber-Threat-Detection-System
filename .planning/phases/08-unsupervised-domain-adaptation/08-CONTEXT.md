# Phase 8 Context: Unsupervised & Adversarial Domain Adaptation

**Phase Goal:** Adapt CIC-IDS2017 source models to unlabeled target network domains (UNSW-NB15, CSE-CIC-IDS2018, NSL-KDD, CIC-IoT-2023) using statistical distribution alignment (CORAL, MMD) and adversarial domain adaptation (DANN with Gradient Reversal Layer), establishing zero-shot attack detection without target labels.

---

## Decisions

### D-01: Strict Unsupervised Target Constraint (DA-01, DA-02)
- **Decision:** Target domain labels (`label_binary`, `label_multiclass`) are strictly prohibited during domain adaptation, feature transformation, and neural representation training.
- **Rationale:** Real-world incident response teams often deploy intrusion detectors to new subnets, cloud VPCs, or industrial networks where zero labeled attacks exist. Models must align source and target feature distributions using only unlabeled flow telemetry. Target labels are accessed strictly on held-out test splits during final evaluation.

### D-02: Closed-Form Statistical Alignment (CORAL) (DA-01)
- **Decision:** Implement Correlation Alignment (CORAL; Sun & Saenko, 2016) analytically via covariance matrix square roots and feature whitening/coloring:
  $$C_S = \text{Cov}(X_S) + \lambda I, \quad C_T = \text{Cov}(X_T) + \lambda I$$
  $$X_S^* = (X_S - \mu_S) C_S^{-1/2} C_T^{1/2} + \mu_T$$
- **Rationale:** CORAL provides a deterministic, closed-form second-order statistical alignment with no hyperparameter tuning or stochastic optimization fragility, establishing a robust baseline for distribution matching.

### D-03: Multiscale Gaussian RBF Maximum Mean Discrepancy (MMD) (DA-01, DA-03)
- **Decision:** Use Maximum Mean Discrepancy (MMD) with a multi-kernel Gaussian RBF mixture ($\sigma \in \{0.1, 0.5, 1.0, 2.0, 5.0\}$) both as an optimization discrepancy metric and as a distribution divergence measurement before vs after alignment.
- **Rationale:** MMD measures differences in all statistical moments between source and target empirical distributions in reproducing kernel Hilbert space (RKHS), detecting non-linear domain shifts that second-order covariance cannot capture.

### D-04: PyTorch DANN with Gradient Reversal Layer (GRL) (DA-02)
- **Decision:** Implement a lightweight, CPU-efficient Domain-Adversarial Neural Network (DANN; Ganin et al., 2016) in PyTorch featuring:
  1. **Feature Extractor $G_f$:** Maps 77 aligned features $\rightarrow 64 \rightarrow 32$ latent representation.
  2. **Label Classifier $G_y$:** Maps $32 \rightarrow 16 \rightarrow 1$ binary threat risk (trained with BCE on labeled source).
  3. **Domain Discriminator $G_d$:** Receives latent features via autograd `GradientReversalLayer` ($\lambda_p = \frac{2}{1 + e^{-10p}} - 1$), mapping $32 \rightarrow 16 \rightarrow 1$ domain logits (source=0 vs target=1).
- **Rationale:** Adversarial min-max optimization forces the feature extractor to learn representations that are discriminative for threat detection while maximally confusing the domain discriminator (domain-invariant).

### D-05: Distribution Discrepancy & Divergence Quantification (DA-03)
- **Decision:** Explicitly compute and report covariance Frobenius distance reduction ($\|C_S - C_T\|_F$) and MMD distance reduction ($\text{MMD}^2$) before and after alignment across all 4 datasets.
- **Rationale:** Proves mathematical convergence of feature distributions independent of classifier accuracy.

### D-06: Multi-Seed Zero-Shot Evaluation & Artifact Persistence
- **Decision:** Evaluate zero-shot attack detection over $\ge 3$ random seeds (`[42, 123, 456]`), comparing unadapted zero-shot (Phase 6), CORAL-adapted zero-shot, and DANN-adapted zero-shot against supervised upper bounds (Phase 7).
- **Rationale:** Prepares empirical data directly for the Phase 9 multi-approach synthesis benchmark.

---

## Scope Fences

- **In Scope:**
  - Statistical adaptation engine (`src/models/coral_adapter.py`) implementing CORAL and multi-scale MMD.
  - PyTorch adversarial architecture (`src/models/dann_model.py`) with custom autograd Gradient Reversal Layer and domain-adversarial trainer.
  - Multi-seed domain adaptation benchmark runner (`scripts/run_domain_adaptation_benchmark.py`).
  - Unit and integration tests in `tests/test_coral_adapter.py`, `tests/test_dann_model.py`, and `tests/test_domain_adaptation_benchmark.py`.
  - Benchmark reports in `reports/benchmarks/domain_adaptation_benchmark.{json,md}`.

- **Out of Scope (Deferred to Phase 9 & v1.2):**
  - Cross-approach final evaluation synthesis and Pareto frontier generation (Phase 9).
  - Online streaming adaptation / live network interfaces (Milestone v1.2).
  - Multi-class domain adaptation (binary intrusion vs benign is standard for cross-dataset domain adaptation).

