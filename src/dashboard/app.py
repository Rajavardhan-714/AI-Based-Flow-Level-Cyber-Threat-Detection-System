"""
Threat Intelligence Dashboard (Flow-level).

Displays a real-time (simulated) view of network risk scores,
active alerts, and SHAP explanations for anomalies.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import joblib

logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="AI Threat Detection System",
    page_icon="🛡\ufe0f",
    layout="wide",
)

@st.cache_resource
def load_models():
    models_dir = Path("saved_models")
    try:
        ueba = joblib.load(models_dir / "ueba_model.joblib")
        xgb = joblib.load(models_dir / "xgb_model.joblib")
        with open(models_dir / "fusion_model.pkl", "rb") as f:
            import pickle
            fuser = pickle.load(f)
        return ueba, xgb, fuser
    except Exception as e:
        logger.warning(f"Models not found or failed to load: {e}")
        return None, None, None

@st.cache_data
def load_sample_data():
    processed_dir = Path("data/processed")
    try:
        df = pd.read_parquet(processed_dir / "std_test.parquet").sample(1000, random_state=42)
        # Mocking time since there are no timestamps
        df["Simulated_Time"] = pd.date_range("2024-01-01", periods=len(df), freq="S")
        df["Flow_ID"] = [f"Flow_{i}" for i in range(len(df))]
        return df
    except Exception as e:
        logger.warning(f"Data not found: {e}")
        dates = pd.date_range("2024-01-01", periods=100, freq="S")
        dummy_df = pd.DataFrame({
            "Simulated_Time": dates,
            "Flow_ID": [f"Flow_{i}" for i in range(100)],
            "is_attack": np.random.choice([0, 1], p=[0.9, 0.1], size=100),
            "Fwd Packet Length Max": np.random.randint(10, 1000, size=100),
            "Flow Duration": np.random.uniform(0.1, 5.0, size=100),
            "MetricGroup": ["Benign"] * 90 + ["Rare"] * 10
        })
        return dummy_df

def main():
    st.title("🛡\ufe0f Cyber Threat Detection System")
    st.markdown("### Flow-Level Behavioral Analysis")
    
    ueba_model, xgb_model, fuser = load_models()
    df = load_sample_data()
    
    if df is None or len(df) == 0:
        st.error("No data available to display.")
        return
        
    exclude_cols = {"Simulated_Time", "Flow_ID", "Label", "is_attack", "MetricGroup"}
    feature_cols = [c for c in df.columns if c not in exclude_cols]
    
    if ueba_model and xgb_model and fuser:
        X = df[feature_cols].values
        df["ueba_risk"] = ueba_model.predict_risk(X)
        df["xgb_risk"] = xgb_model.predict_risk(X)
        df["fused_risk"] = fuser.fuse(df["ueba_risk"].values, df["xgb_risk"].values)
    else:
        st.warning("Trained models not found. Displaying simulated risk scores.")
        df["ueba_risk"] = np.clip(np.random.normal(0.2, 0.1, size=len(df)) + df["is_attack"] * 0.6, 0, 1)
        df["xgb_risk"] = np.clip(np.random.normal(0.1, 0.05, size=len(df)) + df["is_attack"] * 0.8, 0, 1)
        df["fused_risk"] = df["ueba_risk"] * 0.4 + df["xgb_risk"] * 0.6
        
    df["alert_level"] = pd.cut(
        df["fused_risk"], 
        bins=[0, 0.5, 0.8, 1.0], 
        labels=["Low", "Medium", "High"]
    )
    
    col1, col2, col3, col4 = st.columns(4)
    active_alerts = len(df[df["fused_risk"] > 0.8])
    col1.metric("Active High-Risk Alerts", active_alerts, delta=f"+{np.random.randint(1, 5)}" if active_alerts > 0 else "0")
    col2.metric("Flows Analyzed", len(df))
    col3.metric("Avg Risk Score", f"{df['fused_risk'].mean():.2f}")
    col4.metric("Threat Models Active", "2 (UEBA, XGBoost)")
    
    st.divider()
    
    st.subheader("📈 Global Risk Trend")
    trend_df = df.groupby(df["Simulated_Time"].dt.floor("10S"))["fused_risk"].mean().reset_index()
    fig = px.line(
        trend_df, x="Simulated_Time", y="fused_risk", 
        title="Average Network Risk Over Time",
        labels={"fused_risk": "Fused Risk Score", "Simulated_Time": "Time"}
    )
    fig.add_hline(y=0.8, line_dash="dash", line_color="red", annotation_text="Critical Threshold")
    st.plotly_chart(fig, use_container_width=True)
    
    st.subheader("🚨 High-Risk Alerts")
    alerts_df = df[df["fused_risk"] > 0.8].sort_values("fused_risk", ascending=False)
    
    if len(alerts_df) > 0:
        display_cols = ["Flow_ID", "MetricGroup", "fused_risk", "ueba_risk", "xgb_risk"]
        st.dataframe(
            alerts_df[display_cols].style.background_gradient(cmap="Reds", subset=["fused_risk"]),
            use_container_width=True
        )
        
        st.subheader("🔍 Alert Explanation (SHAP)")
        selected_idx = st.selectbox("Select an alert to explain:", alerts_df.index, format_func=lambda i: f"{alerts_df.loc[i, 'Flow_ID']}")
        
        if xgb_model and hasattr(xgb_model, 'model'):
            try:
                import shap
                explainer = shap.TreeExplainer(xgb_model.model)
                X_inst = alerts_df.loc[selected_idx, feature_cols].values.reshape(1, -1)
                shap_val = explainer.shap_values(X_inst)
                if isinstance(shap_val, list):
                    shap_val = shap_val[1]
                    
                shap_df = pd.DataFrame({
                    "Feature": feature_cols,
                    "SHAP Value": shap_val[0],
                    "Value": X_inst[0]
                })
                shap_df["Abs_SHAP"] = shap_df["SHAP Value"].abs()
                shap_df = shap_df.sort_values("Abs_SHAP", ascending=False).head(10)
                
                fig_shap = px.bar(
                    shap_df, x="SHAP Value", y="Feature", 
                    orientation="h", title="Top Factors Driving Risk Score",
                    color="SHAP Value", color_continuous_scale="RdBu_r"
                )
                fig_shap.update_layout(yaxis={'categoryorder':'total ascending'})
                st.plotly_chart(fig_shap, use_container_width=True)
            except Exception as e:
                st.error(f"Could not generate SHAP explanation: {e}")
        else:
            st.info("SHAP explanation simulated (model not loaded).")
    else:
        st.success("No high-risk alerts currently active.")

if __name__ == "__main__":
    main()
