# Phase 8 Research: Unsupervised & Adversarial Domain Adaptation

**Domain Focus:** Statistical (CORAL, MMD) and Adversarial (DANN) feature distribution alignment for tabular cyber network telemetry.

---

## 1. Correlation Alignment (CORAL) Mathematics

Correlation Alignment (Sun et al., 2016) aligns the second-order statistics (covariance) of source and target distributions by applying a linear transformation to the source features.

### Formulation
Let $X_S \in \mathbb{R}^{n_S \times d}$ and $X_T \in \mathbb{R}^{n_T \times d}$ denote the centered source and target feature matrices in the 77-dimensional continuous feature space.

1. **Covariance Estimation with Tikhonov Regularization:**
   $$C_S = \frac{1}{n_S - 1} X_S^T X_S + \lambda I_d$$
   $$C_T = \frac{1}{n_T - 1} X_T^T X_T + \lambda I_d$$
   where $\lambda = 1.0$ guarantees positive definiteness and invertible condition numbers even when features have low variance or collinearity.

2. **Whitening and Re-Coloring:**
   - Compute matrix square roots via eigendecomposition ($C = V \Lambda V^T$):
     $$C^{-1/2} = V \Lambda^{-1/2} V^T, \quad C^{1/2} = V \Lambda^{1/2} V^T$$
   - Transform source features into target covariance space:
     $$X_S^* = X_S \cdot C_S^{-1/2} \cdot C_T^{1/2} + \mu_T$$
   - Any classifier (e.g. XGBoost or Logistic Regression) trained on $X_S^*$ now learns decision boundaries calibrated to the target domain's correlation geometry.

3. **Covariance Frobenius Discrepancy:**
   $$\text{Dist}_{\text{cov}}(X_S, X_T) = \frac{1}{4d^2} \|C_S - C_T\|_F^2 = \frac{1}{4d^2} \sum_{i=1}^d \sum_{j=1}^d (C_S(i,j) - C_T(i,j))^2$$

---

## 2. Maximum Mean Discrepancy (MMD) Kernel Formulation

Maximum Mean Discrepancy (Gretton et al., 2012) evaluates distribution distance in a Reproducing Kernel Hilbert Space (RKHS) $\mathcal{H}_k$.

### Multi-Scale RBF Kernel
To capture both localized and global manifold geometry, we use a mixture of $K=5$ Gaussian radial basis function kernels:
$$k(x, x') = \sum_{m=1}^K \exp\left(-\frac{\|x - x'\|^2}{2 \sigma_m^2}\right)$$
with bandwidth multipliers $\sigma_m \in \{0.1, 0.5, 1.0, 2.0, 5.0\} \times \text{median}(\|x - x'\|)$.

### Biased & Unbiased Empirical Estimators
$$\text{MMD}^2(X_S, X_T) = \frac{1}{n_S^2} \sum_{i,j} k(x_S^i, x_S^j) - \frac{2}{n_S n_T} \sum_{i,j} k(x_S^i, x_T^j) + \frac{1}{n_T^2} \sum_{i,j} k(x_T^i, x_T^j)$$

When $X_S$ and $X_T$ originate from identical distributions, $\text{MMD}^2 \to 0$.

---

## 3. Domain-Adversarial Neural Network (DANN) Architecture

Domain-Adversarial Training (Ganin et al., 2016) achieves domain adaptation via adversarial two-player optimization.

```
       Input x (77 features)
                 │
                 ▼
       ┌───────────────────┐
       │ Feature Extractor │
       │      G_f(x)       │  Linear(77->64) -> BN -> ReLU -> Dropout(0.2) -> Linear(64->32) -> BN -> ReLU
       └─────────┬─────────┘
                 │
         f (32-d latent)
         ┌───────┴────────────────┐
         │                        │
         ▼                        ▼
┌──────────────────┐    ┌──────────────────┐
│ Label Classifier │    │ Gradient Reversal│  Forward: y = f
│      G_y(f)      │    │     GRL(f)       │  Backward: df/dx = -λ * df/dy
└────────┬─────────┘    └────────┬─────────┘
         │                        │
         ▼                        ▼
     Threat Logit        ┌──────────────────┐
     (BCE on y_S)        │Domain Discriminator
                         │      G_d(f)      │  Linear(32->16) -> ReLU -> Linear(16->1)
                         └────────┬─────────┘
                                  │
                                  ▼
                             Domain Logit
                             (BCE on d: 0=source, 1=target)
```

### Gradient Reversal Layer (GRL) Autograd Definition
```python
class GradientReversalFunction(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x, alpha):
        ctx.alpha = alpha
        return x.view_as(x)

    @staticmethod
    def backward(ctx, grad_output):
        return grad_output.neg() * ctx.alpha, None
```

Dynamic adaptation schedule:
$$\alpha_p = \frac{2}{1 + \exp(-10 \cdot p)} - 1, \quad p = \frac{\text{epoch}}{\text{max\_epochs}} \in [0, 1]$$
This smoothly ramps up domain adversarial pressure as features stabilize, preventing early collapse.

---

## 4. Key Constraints & Fast CPU Execution

- PyTorch CPU operations: With a 77-dimensional tabular input, batches of 128 samples train in <10 milliseconds per batch on CPU.
- Mini-batch sampling: Joint source-target data loaders yield paired `(X_S, y_S)` and `X_T` batches per step.
- Number of epochs: 15–20 epochs is sufficient for convergence without CPU timeout.

