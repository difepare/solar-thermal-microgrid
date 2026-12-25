import sys
import os
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

sys.path.append(os.path.join(os.path.dirname(__file__), "src"))
from dispatch import run_microgrid_simulation
from economics import evaluate_microgrid_economics

st.set_page_config(page_title="Solar + Thermal & Battery Microgrid Simulator", layout="wide")

st.title("☀️ Solar PV + Thermal & Battery Storage Microgrid Optimizer")
st.markdown(
    "Hourly (**8,760 h**) energy dispatch and Ontario Time-of-Use (TOU) financial model pairing **Solar PV**, "
    "**LFP Battery Storage**, and **Power-to-Heat Hot Water Storage** for commercial buildings."
)

# --- SIDEBAR PARAMETERS ---
st.sidebar.header("☀️ Microgrid Sizing")
pv_kw = st.sidebar.slider("Solar PV Capacity (kWp DC)", 30.0, 400.0, 150.0, step=10.0)
batt_kwh = st.sidebar.slider("LFP Battery Capacity (kWh)", 0.0, 400.0, 100.0, step=20.0)
tank_liters = st.sidebar.slider("Thermal Storage Tank (Liters @ 60°C)", 1000.0, 20000.0, 6000.0, step=1000.0)

st.sidebar.header("🏢 Building Loads & Rates")
base_elec = st.sidebar.slider("Base Electrical Load (kW)", 15.0, 150.0, 45.0, step=5.0)
daily_dhw = st.sidebar.slider("Daily Hot Water Demand (Liters/day)", 1000.0, 25000.0, 8000.0, step=1000.0)
gas_rate = st.sidebar.slider("Natural Gas + Carbon Price ($ CAD / m³)", 0.35, 1.20, 0.55, step=0.05)

st.sidebar.header("📅 Dispatch Inspection Window")
sim_month = st.sidebar.selectbox(
    "Inspect Sample Week in Month",
    options=[1, 4, 7, 10],
    format_func=lambda m: {1: "January (Winter)", 4: "April (Spring)", 7: "July (Summer)", 10: "October (Fall)"}[m],
    index=2
)

# --- RUN SIMULATION ---
df_sim = run_microgrid_simulation(
    weather_csv="data/solar_weather_2025.csv",
    pv_kw_dc=pv_kw,
    batt_kwh=batt_kwh,
    tank_liters=tank_liters,
    base_elec_kw=base_elec,
    daily_dhw_liters=daily_dhw
)

econ = evaluate_microgrid_economics(
    df_sim,
    pv_kw_dc=pv_kw,
    batt_kwh=batt_kwh,
    tank_liters=tank_liters,
    gas_rate_m3=gas_rate
)

# --- ROW 1: ENERGY & STORAGE KPIS ---
st.subheader("⚡ Annual Energy & Hybrid Storage Performance")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Annual Solar Generation", f"{df_sim['pv_gen_kw'].sum()/1000:,.1f} MWh", f"{pv_kw:.0f} kWp installed")
c2.metric("Electrical Self-Sufficiency", f"{econ['elec_self_suff_pct']:.1f}%", f"Battery: {batt_kwh:.0f} kWh")
c3.metric("Solar Hot Water Fraction", f"{econ['thermal_solar_pct']:.1f}%", f"Tank: {tank_liters:,.0f} L")
c4.metric("Annual CO₂ Reduction", f"{econ['co2_saved_tons']:,.1f} tonnes/yr")

# --- ROW 2: FINANCIAL KPIS ---
st.subheader("💰 Ontario TOU & 30% Clean Tech ITC Financial Summary")
f1, f2, f3, f4 = st.columns(4)
f1.metric("Annual Utility Savings", f"${econ['annual_savings_cad']:,.0f} CAD/yr")
f2.metric("Gross System CAPEX", f"${econ['gross_capex_cad']:,.0f} CAD")
f3.metric("Net CAPEX (After 30% ITC)", f"${econ['net_capex_cad']:,.0f} CAD")
f4.metric("Simple Payback Period", f"{econ['payback_yrs']:.1f} yrs")

st.divider()

# --- CHARTS: HOURLY DISPATCH & DUAL STORAGE SOC ---
df_week = df_sim[df_sim["timestamp"].dt.month == sim_month].iloc[:168]  # First 7 days (168h) of selected month

col1, col2 = st.columns(2)

with col1:
    st.subheader("1. Weekly Electrical Dispatch (kW)")
    fig_power = go.Figure()
    fig_power.add_trace(go.Scatter(x=df_week["timestamp"], y=df_week["pv_gen_kw"], name="Solar PV Gen", fill="tozeroy", line=dict(color="#f39c12")))
    fig_power.add_trace(go.Scatter(x=df_week["timestamp"], y=df_week["elec_load_kw"], name="Building Load", line=dict(color="#2c3e50", width=2)))
    fig_power.add_trace(go.Scatter(x=df_week["timestamp"], y=df_week["grid_import_kw"], name="Grid Import", line=dict(color="#e74c3c", dash="dot")))
    fig_power.update_layout(yaxis_title="Power (kW)", hovermode="x unified", legend=dict(orientation="h", y=1.12))
    st.plotly_chart(fig_power, use_container_width=True)

with col2:
    st.subheader("2. Hybrid Storage State of Charge (kWh)")
    fig_soc = go.Figure()
    fig_soc.add_trace(go.Scatter(x=df_week["timestamp"], y=df_week["batt_soc_kwh"], name="LFP Battery SOC (kWh)", line=dict(color="#27ae60", width=2.5)))
    fig_soc.add_trace(go.Scatter(x=df_week["timestamp"], y=df_week["tank_soc_kwh"], name="Thermal Tank SOC (kWh_th)", line=dict(color="#2980b9", width=2.5)))
    fig_soc.update_layout(yaxis_title="Stored Energy (kWh)", hovermode="x unified", legend=dict(orientation="h", y=1.12))
    st.plotly_chart(fig_soc, use_container_width=True)
