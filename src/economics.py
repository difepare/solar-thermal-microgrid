import pandas as pd
import numpy as np

def evaluate_microgrid_economics(
    df: pd.DataFrame,
    pv_kw_dc: float = 150.0,
    batt_kwh: float = 100.0,
    tank_liters: float = 6000.0,
    gas_rate_m3: float = 0.55,
    boiler_eff: float = 0.88
) -> dict:
    """Evalúa ahorros OPEX con tarifas Time-of-Use (TOU) de Ontario, CAPEX y Payback."""
    # Tarifas TOU Ontario ($ CAD / kWh): Off-peak (19h-7h), Mid-peak (11h-17h), On-peak (7h-11h, 17h-19h)
    hours = df["hour"].values
    tou_rates = np.where(
        (hours < 7) | (hours >= 19), 0.087,
        np.where(((hours >= 7) & (hours < 11)) | ((hours >= 17) & (hours < 19)), 0.182, 0.122)
    )

    # Costo Caso Base (100% Red + 100% Caldera Gas)
    base_elec_cost = (df["elec_load_kw"].values * tou_rates).sum()
    gas_cost_kwh_th = (gas_rate_m3 / 10.55) / boiler_eff
    base_gas_cost = df["dhw_load_kwh"].sum() * gas_cost_kwh_th
    total_base_cost = base_elec_cost + base_gas_cost

    # Costo Caso Microrred Solar + Almacenamiento Híbrido
    mg_elec_cost = (df["grid_import_kw"].values * tou_rates).sum()
    mg_gas_cost = df["boiler_backup_kwh"].sum() * gas_cost_kwh_th
    total_mg_cost = mg_elec_cost + mg_gas_cost

    annual_savings = total_base_cost - total_mg_cost

    # CAPEX Referencial Comercial Canadá ($ CAD) tras crédito fiscal limpio (30% ITC Canadá)
    gross_capex = (pv_kw_dc * 2100.0) + (batt_kwh * 650.0) + (tank_liters * 2.5) + 12000.0
    net_capex = gross_capex * 0.70  # 30% Clean Technology Investment Tax Credit (Canada)
    payback_yrs = net_capex / annual_savings if annual_savings > 0 else float("inf")

    # Reducción CO2 (kg -> toneladas)
    co2_saved_tons = (
        (df["elec_load_kw"].sum() - df["grid_import_kw"].sum()) * 0.030 +
        (df["dhw_load_kwh"].sum() - df["boiler_backup_kwh"].sum()) * (0.185 / boiler_eff)
    ) / 1000.0

    return {
        "annual_savings_cad": annual_savings,
        "gross_capex_cad": gross_capex,
        "net_capex_cad": net_capex,
        "payback_yrs": payback_yrs,
        "co2_saved_tons": co2_saved_tons,
        "elec_self_suff_pct": (1.0 - df["grid_import_kw"].sum() / df["elec_load_kw"].sum()) * 100.0,
        "thermal_solar_pct": (1.0 - df["boiler_backup_kwh"].sum() / df["dhw_load_kwh"].sum()) * 100.0
    }
