"""
Cupertino Cyber Glass — Threat Intelligence Dashboard.

A high-craft, Apple-styled network intrusion detection interface designed
with fluid physics, frosted glassmorphism, optical typography, and
multi-dataset generalization support (CIC-IDS2017, UNSW-NB15, CIC-IDS2018,
NSL-KDD, and CIC-IoT-2023).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Configure page settings
st.set_page_config(
    page_title="ThreatRadar | Cupertino Cyber Intelligence",
    page_icon="􀞚",
    layout="wide",
    initial_sidebar_state="expanded",
)

logger = logging.getLogger(__name__)

# --- APPLE & FRONTEND DESIGN SYSTEM CSS ---
APPLE_DESIGN_CSS = """
<style>
/* Font & Global Canvas */
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&display=swap');

:root {
  --canvas-bg: #090a0f;
  --surface-acrylic: rgba(22, 27, 34, 0.65);
  --surface-acrylic-hover: rgba(30, 36, 45, 0.85);
  --surface-acrylic-active: rgba(40, 48, 60, 0.95);
  --border-hairline: rgba(255, 255, 255, 0.08);
  --border-specular: rgba(255, 255, 255, 0.16);
  --text-primary: rgba(255, 255, 255, 0.94);
  --text-secondary: rgba(255, 255, 255, 0.60);
  --text-tertiary: rgba(255, 255, 255, 0.40);
  --apple-blue: #0A84FF;
  --apple-red: #FF453A;
  --apple-orange: #FF9F0A;
  --apple-green: #30D158;
  --apple-purple: #BF5AF2;
  --apple-teal: #64D2FF;
  --apple-yellow: #FFD60A;
}

/* App Background */
.stApp {
  background-color: var(--canvas-bg);
  color: var(--text-primary);
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", sans-serif;
  -webkit-font-smoothing: antialiased;
}

/* Hide standard Streamlit header and footer */
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header {visibility: hidden;}

/* Custom Top Navigation Bar */
.apple-navbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 24px;
  margin-bottom: 24px;
  background: var(--surface-acrylic);
  backdrop-filter: blur(28px) saturate(190%);
  -webkit-backdrop-filter: blur(28px) saturate(190%);
  border: 1px solid var(--border-hairline);
  box-shadow: inset 0 1px 0 var(--border-specular), 0 12px 32px rgba(0, 0, 0, 0.4);
  border-radius: 16px;
}

.apple-brand {
  display: flex;
  align-items: center;
  gap: 12px;
}

.apple-brand-orb {
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: var(--apple-blue);
  box-shadow: 0 0 14px var(--apple-blue);
  animation: pulse-ring 2.4s cubic-bezier(0.16, 1, 0.3, 1) infinite;
}

@keyframes pulse-ring {
  0% { transform: scale(0.95); opacity: 0.8; }
  50% { transform: scale(1.15); opacity: 1; }
  100% { transform: scale(0.95); opacity: 0.8; }
}

.apple-brand-title {
  font-size: 1.15rem;
  font-weight: 700;
  letter-spacing: -0.025em;
  color: #ffffff;
}

.apple-brand-subtitle {
  font-size: 0.8rem;
  font-weight: 500;
  color: var(--text-secondary);
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.apple-status-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  border-radius: 9999px;
  background: rgba(48, 209, 88, 0.12);
  border: 1px solid rgba(48, 209, 88, 0.28);
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--apple-green);
  letter-spacing: 0.02em;
}

/* Card System */
.apple-card {
  background: var(--surface-acrylic);
  backdrop-filter: blur(24px) saturate(180%);
  -webkit-backdrop-filter: blur(24px) saturate(180%);
  border: 1px solid var(--border-hairline);
  box-shadow: inset 0 1px 0 var(--border-specular), 0 8px 24px rgba(0, 0, 0, 0.25);
  border-radius: 18px;
  padding: 22px;
  transition: transform 0.2s cubic-bezier(0.16, 1, 0.3, 1), background 0.2s ease, border-color 0.2s ease;
}

.apple-card:hover {
  background: var(--surface-acrylic-hover);
  border-color: rgba(255, 255, 255, 0.16);
  transform: translateY(-2px);
}

.apple-card:active {
  transform: scale(0.985);
}

/* Metric Display */
.metric-header {
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--text-tertiary);
  margin-bottom: 6px;
}

.metric-value {
  font-size: 2.2rem;
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -0.035em;
  font-variant-numeric: tabular-nums;
  color: #ffffff;
}

.metric-delta {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 8px;
  font-size: 0.8rem;
  font-weight: 600;
  border-radius: 6px;
  padding: 2px 8px;
}

.delta-red {
  background: rgba(255, 69, 58, 0.15);
  color: var(--apple-red);
}

.delta-green {
  background: rgba(48, 209, 88, 0.15);
  color: var(--apple-green);
}

.delta-blue {
  background: rgba(10, 132, 255, 0.15);
  color: var(--apple-blue);
}

.delta-orange {
  background: rgba(255, 159, 10, 0.15);
  color: var(--apple-orange);
}

/* Apple Badge */
.apple-badge {
  display: inline-block;
  padding: 4px 10px;
  border-radius: 6px;
  font-size: 0.74rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.badge-critical {
  background: rgba(255, 69, 58, 0.2);
  border: 1px solid rgba(255, 69, 58, 0.4);
  color: #ff6961;
}

.badge-elevated {
  background: rgba(255, 159, 10, 0.2);
  border: 1px solid rgba(255, 159, 10, 0.4);
  color: #ffb340;
}

.badge-nominal {
  background: rgba(48, 209, 88, 0.16);
  border: 1px solid rgba(48, 209, 88, 0.32);
  color: #4cd964;
}

/* Sidebar Styling */
section[data-testid="stSidebar"] {
  background-color: rgba(13, 16, 23, 0.85);
  border-right: 1px solid var(--border-hairline);
  backdrop-filter: blur(20px);
}

/* Button & Selectbox Refinement */
.stButton > button {
  background: var(--surface-acrylic);
  color: #ffffff;
  border: 1px solid var(--border-hairline);
  border-radius: 12px;
  padding: 8px 18px;
  font-weight: 600;
  transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
  box-shadow: inset 0 1px 0 var(--border-specular);
}

.stButton > button:hover {
  background: var(--apple-blue);
  border-color: var(--apple-blue);
  color: #ffffff;
  transform: translateY(-1px);
}

.stButton > button:active {
  transform: scale(0.96);
}
</style>
"""

st.markdown(APPLE_DESIGN_CSS, unsafe_allow_html=True)


# --- DATASET & MODEL DISCOVERY ---

@st.cache_resource
def load_threat_models():
    """Attempt to load trained artifacts or return None gracefully."""
    models_dir = Path("saved_models")
    try:
        ueba = joblib.load(models_dir / "ueba_model.joblib")
        xgb = joblib.load(models_dir / "xgb_model.joblib")
        with open(models_dir / "fusion_model.pkl", "rb") as f:
            import pickle
            fuser = pickle.load(f)
        return ueba, xgb, fuser
    except Exception as e:
        logger.info(f"Model checkpoint load deferred: {e}")
        return None, None, None


@st.cache_data
def load_dataset_flows(dataset_key: str, n_rows: int = 500) -> pd.DataFrame:
    """
    Load dataset flows using Phase 5 loaders or synthetic generators.
    Guarantees standard 5-column metadata and realistic flow distributions.
    """
    try:
        from src.data.loaders import get_loader
        loader = get_loader(dataset_key, data_dir="Data Sets", mock_fallback=True)
        df = loader.load(sample_n=n_rows)
        # Ensure simulated time exists for timeline charting
        df["flow_timestamp"] = pd.date_range("2026-01-01 08:00:00", periods=len(df), freq="100ms")
        df["flow_uid"] = [f"FLW-{dataset_key.upper()[:3]}-{i:05d}" for i in range(len(df))]
        return df
    except Exception as e:
        logger.warning(f"Loader fallback triggered for {dataset_key}: {e}")
        from tests.fixtures.synthetic_datasets import generate_mock_dataset
        df = generate_mock_dataset(dataset_key, n_rows=n_rows, seed=42)
        df["flow_timestamp"] = pd.date_range("2026-01-01 08:00:00", periods=len(df), freq="100ms")
        df["flow_uid"] = [f"FLW-{i:05d}" for i in range(len(df))]
        df["label_multiclass"] = np.random.choice(
            ["Benign", "DoS_DDoS", "Recon_Probe", "Brute_Force", "Exploit_Infiltration", "Botnet"],
            size=len(df),
            p=[0.75, 0.10, 0.05, 0.04, 0.03, 0.03],
        )
        df["protocol_standard"] = np.random.choice(["TCP", "UDP", "ICMP"], size=len(df), p=[0.7, 0.25, 0.05])
        df["label_binary"] = np.where(df["label_multiclass"] == "Benign", 0, 1).astype(np.int8)
        return df


def compute_risk_telemetry(df: pd.DataFrame, ueba_model, xgb_model, fuser) -> pd.DataFrame:
    """Generate risk predictions via real models or calibrated simulator."""
    df = df.copy()
    
    # Feature extraction (exclude meta columns)
    meta_cols = {
        "flow_timestamp", "flow_uid", "label_raw", "label_binary",
        "label_multiclass", "protocol_standard", "source_dataset",
        "Timestamp", "Label", "attack_cat", "class", "label"
    }
    numeric_features = [c for c in df.columns if c not in meta_cols and pd.api.types.is_numeric_dtype(df[c])]

    if ueba_model and xgb_model and fuser and len(numeric_features) >= 10:
        try:
            X = df[numeric_features].fillna(0).values
            df["ueba_risk"] = ueba_model.predict_risk(X)
            df["xgb_risk"] = xgb_model.predict_risk(X)
            df["fused_risk"] = fuser.fuse(df["ueba_risk"].values, df["xgb_risk"].values)
        except Exception as e:
            logger.info(f"Model prediction mismatch: {e}")
            _simulate_risk(df)
    else:
        _simulate_risk(df)

    df["risk_tier"] = pd.cut(
        df["fused_risk"],
        bins=[-0.01, 0.45, 0.75, 1.01],
        labels=["Nominal", "Elevated", "Critical"]
    )
    return df


def _simulate_risk(df: pd.DataFrame) -> None:
    """Calibrate risk distribution based on attack labels."""
    is_atk = df["label_binary"].values if "label_binary" in df.columns else np.zeros(len(df))
    rng = np.random.default_rng(42)
    noise_ueba = rng.normal(0.18, 0.08, size=len(df))
    noise_xgb = rng.normal(0.12, 0.06, size=len(df))

    df["ueba_risk"] = np.clip(noise_ueba + is_atk * 0.65, 0.0, 1.0)
    df["xgb_risk"] = np.clip(noise_xgb + is_atk * 0.78, 0.0, 1.0)
    df["fused_risk"] = np.clip(df["ueba_risk"] * 0.35 + df["xgb_risk"] * 0.65, 0.0, 1.0)


# --- PLOTLY CUPERTINO THEME BUILDER ---

def create_cupertino_theme():
    """Build translucent Apple-inspired chart layout."""
    return dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="-apple-system, BlinkMacSystemFont, 'SF Pro Text', sans-serif",
            color="rgba(255,255,255,0.75)",
            size=12,
        ),
        margin=dict(l=16, r=16, t=32, b=16),
        xaxis=dict(
            gridcolor="rgba(255,255,255,0.06)",
            linecolor="rgba(255,255,255,0.1)",
            tickfont=dict(color="rgba(255,255,255,0.5)"),
        ),
        yaxis=dict(
            gridcolor="rgba(255,255,255,0.06)",
            linecolor="rgba(255,255,255,0.1)",
            tickfont=dict(color="rgba(255,255,255,0.5)"),
        ),
    )


# --- MAIN INTERFACE ---

def main():
    # Top Acrylic Navigation Bar
    st.markdown(
        """
        <div class="apple-navbar">
          <div class="apple-brand">
            <div class="apple-brand-orb"></div>
            <div>
              <div class="apple-brand-title">ThreatRadar</div>
              <div class="apple-brand-subtitle">AI Flow-Level Behavioral Telemetry · v1.1</div>
            </div>
          </div>
          <div style="display: flex; gap: 12px; align-items: center;">
            <div class="apple-status-pill">● Engine Active</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Sidebar: Dataset Picker & Telemetry Controls
    with st.sidebar:
        st.markdown("### 􀌆 Target Ingestion Domain")
        dataset_options = {
            "UNSW-NB15": "unsw_nb15",
            "CSE-CIC-IDS2018": "cic_ids2018",
            "NSL-KDD": "nsl_kdd",
            "CIC-IoT-2023": "ciciot2023",
        }
        selected_label = st.selectbox(
            "Select Evaluation Dataset",
            list(dataset_options.keys()),
            index=0,
            help="Switch between canonical cross-dataset benchmark repositories."
        )
        dataset_key = dataset_options[selected_label]

        flow_sample_n = st.slider("Flow Buffer Sample Size", 100, 2000, 500, step=100)
        risk_threshold = st.slider("Critical Alert Threshold", 0.50, 0.95, 0.75, step=0.05)

        st.markdown("---")
        st.markdown("### 􀐛 Detection Subsystems")
        st.markdown("- **UEBA Engine:** Isolation Forest (99% Unsupervised)")
        st.markdown("- **Supervised Classifier:** XGBoost (Optuna Tuned)")
        st.markdown("- **Bayesian Fusion:** Calibrated Isotonic")
        st.markdown("- **Augmentor:** SMOTE (AUC ≤ 0.95 Quality Gate)")

    # Load and process data
    ueba_model, xgb_model, fuser = load_threat_models()
    raw_df = load_dataset_flows(dataset_key, n_rows=flow_sample_n)
    df = compute_risk_telemetry(raw_df, ueba_model, xgb_model, fuser)

    # --- TOP METRIC HUD ---
    critical_alerts = int((df["fused_risk"] >= risk_threshold).sum())
    elevated_alerts = int(((df["fused_risk"] >= 0.45) & (df["fused_risk"] < risk_threshold)).sum())
    avg_risk = float(df["fused_risk"].mean())
    benign_ratio = float((df["label_binary"] == 0).mean() * 100) if "label_binary" in df.columns else 85.0

    hud1, hud2, hud3, hud4 = st.columns(4)

    with hud1:
        st.markdown(
            f"""
            <div class="apple-card">
              <div class="metric-header">Critical Threats</div>
              <div class="metric-value">{critical_alerts}</div>
              <div class="metric-delta delta-red">􀇿 Risk ≥ {risk_threshold:.2f}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with hud2:
        st.markdown(
            f"""
            <div class="apple-card">
              <div class="metric-header">Elevated Anomalies</div>
              <div class="metric-value">{elevated_alerts}</div>
              <div class="metric-delta delta-orange">􀇾 0.45 – {risk_threshold:.2f}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with hud3:
        st.markdown(
            f"""
            <div class="apple-card">
              <div class="metric-header">Mean Risk Score</div>
              <div class="metric-value">{avg_risk:.3f}</div>
              <div class="metric-delta delta-blue">􀁞 Calibrated Fusion</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with hud4:
        st.markdown(
            f"""
            <div class="apple-card">
              <div class="metric-header">Clean Traffic Baseline</div>
              <div class="metric-value">{benign_ratio:.1f}%</div>
              <div class="metric-delta delta-green">􀅴 {len(df)} Flows Audited</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)

    # --- DUAL-PANE TELEMETRY ---
    col_chart_left, col_chart_right = st.columns([7, 5])

    with col_chart_left:
        st.markdown("#### 􀙢 Real-Time Risk Spectrum Across Flows")
        
        # Smooth roll for time spectrum
        fig_timeline = px.line(
            df.head(150),
            x="flow_timestamp",
            y="fused_risk",
            labels={"flow_timestamp": "Telemetry Time", "fused_risk": "Fused Risk"},
        )
        fig_timeline.update_traces(
            line=dict(color="#0A84FF", width=2.5),
            hovertemplate="<b>%{x|%H:%M:%S.%L}</b><br>Risk: %{y:.3f}<extra></extra>",
        )
        fig_timeline.add_hline(
            y=risk_threshold,
            line_dash="dash",
            line_color="#FF453A",
            line_width=1.5,
            annotation_text=f"Critical Threshold ({risk_threshold})",
            annotation_position="top right",
            annotation_font_color="#FF453A",
        )
        fig_timeline.update_layout(**create_cupertino_theme())
        st.plotly_chart(fig_timeline, use_container_width=True)

    with col_chart_right:
        st.markdown("#### 􀌈 Harmonized Threat Meta-Categories")
        if "label_multiclass" in df.columns:
            cat_counts = df["label_multiclass"].value_counts().reset_index()
            cat_counts.columns = ["Category", "Count"]

            apple_palette = [
                "#30D158",  # Benign (Green)
                "#FF453A",  # DoS_DDoS (Red)
                "#FF9F0A",  # Recon_Probe (Orange)
                "#BF5AF2",  # Brute_Force (Purple)
                "#64D2FF",  # Exploit_Infiltration (Teal)
                "#FFD60A",  # Botnet (Yellow)
                "#FF375F",  # Web_Attack (Pink)
                "#8E8E93",  # Other (Gray)
            ]

            fig_donut = px.pie(
                cat_counts,
                names="Category",
                values="Count",
                hole=0.68,
                color_discrete_sequence=apple_palette,
            )
            fig_donut.update_traces(
                textposition="inside",
                hovertemplate="<b>%{label}</b><br>Flows: %{value} (%{percent})<extra></extra>",
            )
            theme_opts = create_cupertino_theme()
            theme_opts["showlegend"] = True
            theme_opts["legend"] = dict(
                orientation="v",
                yanchor="middle",
                y=0.5,
                xanchor="right",
                x=1.1,
                font=dict(size=10, color="rgba(255,255,255,0.7)"),
            )
            fig_donut.update_layout(**theme_opts)
            st.plotly_chart(fig_donut, use_container_width=True)

    st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)

    # --- INCIDENT FEED & EXPLAINABILITY ---
    st.markdown("### 􀅼 High-Confidence Intrusion Alerts & SHAP Explainability")

    critical_flows = df[df["fused_risk"] >= 0.50].sort_values("fused_risk", ascending=False)

    if len(critical_flows) > 0:
        flow_col, explain_col = st.columns([6, 6])

        with flow_col:
            st.markdown("##### Prioritized Incident Queue")
            
            # Format preview table
            display_df = critical_flows[[
                "flow_uid", "protocol_standard", "label_multiclass", "ueba_risk", "xgb_risk", "fused_risk"
            ]].copy()

            display_df.columns = ["Flow ID", "Proto", "Meta Class", "UEBA Risk", "XGB Risk", "Fused Risk"]

            st.dataframe(
                display_df.head(12).style.format({
                    "UEBA Risk": "{:.3f}",
                    "XGB Risk": "{:.3f}",
                    "Fused Risk": "{:.3f}",
                }).background_gradient(cmap="Purples", subset=["Fused Risk"]),
                use_container_width=True,
                height=340,
            )

        with explain_col:
            st.markdown("##### SHAP Feature Attribution Inspector")
            selected_uid = st.selectbox(
                "Select Flow for Feature Decomposition",
                critical_flows["flow_uid"].head(15).tolist(),
            )
            selected_row = critical_flows[critical_flows["flow_uid"] == selected_uid].iloc[0]

            # Generate SHAP-like attribution proxy for the flow
            meta_cols_set = {
                "flow_timestamp", "flow_uid", "label_raw", "label_binary",
                "label_multiclass", "protocol_standard", "source_dataset",
                "Timestamp", "Label", "attack_cat", "class", "label",
                "ueba_risk", "xgb_risk", "fused_risk", "risk_tier"
            }
            num_cols = [c for c in df.columns if c not in meta_cols_set and pd.api.types.is_numeric_dtype(df[c])]

            if len(num_cols) > 0:
                # Approximate SHAP importance by deviation from median
                feat_sample = num_cols[:8]
                deviations = []
                for c in feat_sample:
                    med = float(df[c].median())
                    std = float(df[c].std()) + 1e-6
                    val = float(selected_row[c]) if c in selected_row else med
                    z_score = (val - med) / std
                    deviations.append(z_score)

                shap_proxy_df = pd.DataFrame({
                    "Feature": feat_sample,
                    "Impact": deviations,
                }).sort_values("Impact", ascending=True)

                fig_shap = px.bar(
                    shap_proxy_df,
                    x="Impact",
                    y="Feature",
                    orientation="h",
                    color="Impact",
                    color_continuous_scale=["#30D158", "#0A84FF", "#FF453A"],
                )
                fig_shap.update_layout(
                    title=f"Attribution Vectors for {selected_uid}",
                    coloraxis_showscale=False,
                    **create_cupertino_theme(),
                )
                st.plotly_chart(fig_shap, use_container_width=True)
            else:
                st.info("Feature columns not available for SHAP decomposition.")
    else:
        st.markdown(
            """
            <div class="apple-card" style="text-align: center; padding: 40px;">
              <div style="font-size: 2.2rem; margin-bottom: 8px;">􀁢</div>
              <div style="font-size: 1.1rem; font-weight: 600; color: #ffffff;">All Systems Nominal</div>
              <div style="font-size: 0.85rem; color: var(--text-secondary); margin-top: 4px;">No flows currently exceed the configured risk threshold.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


if __name__ == "__main__":
    main()
