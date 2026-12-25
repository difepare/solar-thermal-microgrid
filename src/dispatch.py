import pandas as pd
import numpy as np

def run_microgrid_simulation(
    weather_csv: str = "data/solar_weather_2025.csv",
    pv_kw_dc: float = 150.0,           # Capacidad instalada Solar FV (kWp)
    batt_kwh: float = 100.0,           # Capacidad Batería Litio LFP (kWh)
    tank_liters: float = 6000.0,       # Volumen Tanque Almacenamiento Térmico (Litros)
    base_elec_kw: float = 45.0,        # Demanda eléctrica base edificio (kW)
    daily_dhw_liters: float = 8000.0   # Consumo diario agua caliente a 60°C (Litros/día)
) -> pd.DataFrame:
    df = pd.read_csv(weather_csv)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["hour"] = df["timestamp"].dt.hour

    # Capacidad térmica del tanque (Delta T = 45°C: de 15°C red a 60°C)
    # Cp agua = 4.186 kJ/(kg·K) -> 1 Litro * 45 K * 4.186 / 3600 = 0.052325 kWh_th/L
    kwh_th_per_liter = 0.052325
    tank_max_kwh = tank_liters * kwh_th_per_liter
    tank_soc_kwh = tank_max_kwh * 0.50  # Inicia al 50%
    batt_soc_kwh = batt_kwh * 0.50      # Inicia al 50%

    batt_max_power = batt_kwh * 0.5     # Tasa carga/descarga 0.5C (kW)
    hpwh_cop = 3.2                      # COP Bomba de Calor Agua Caliente

    # Perfil horario normalizado de demanda eléctrica y agua caliente (24h)
    elec_profile = np.array([
        0.55, 0.50, 0.50, 0.50, 0.55, 0.65, 0.85, 1.05,
        1.20, 1.25, 1.25, 1.20, 1.15, 1.15, 1.15, 1.20,
        1.30, 1.35, 1.25, 1.10, 0.95, 0.80, 0.70, 0.60
    ])
    dhw_profile = np.array([
        0.01, 0.01, 0.01, 0.01, 0.02, 0.04, 0.08, 0.10,
        0.09, 0.06, 0.05, 0.05, 0.06, 0.04, 0.03, 0.03,
        0.04, 0.06, 0.07, 0.06, 0.04, 0.03, 0.01, 0.01
    ])
    dhw_profile = dhw_profile / dhw_profile.sum()

    records = []
    for _, row in df.iterrows():
        h = int(row["hour"])
        ghi = row["ghi_wm2"]
        t_amb = row["temp_c"]

        # 1. Generación Solar FV con factor de inclinación (~1.12 anual en Toronto) y derrateo térmico
        cell_temp = t_amb + (ghi / 800.0) * 25.0
        temp_loss = max(0.82, 1.0 - 0.004 * max(0.0, cell_temp - 25.0))
        pv_gen_kw = pv_kw_dc * (ghi / 1000.0) * 1.12 * 0.86 * temp_loss

        # 2. Demandas horarias del edificio
        elec_load_kw = base_elec_kw * elec_profile[h]
        dhw_load_kwh = (daily_dhw_liters * dhw_profile[h]) * kwh_th_per_liter

        # 3. Balance eléctrico directo
        net_solar = pv_gen_kw - elec_load_kw
        grid_import_kw = 0.0
        pv_to_thermal_kw = 0.0
        pv_curtailed_kw = 0.0

        if net_solar >= 0:
            # Sobra energía solar: primero cargar Batería LFP
            batt_charge = min(net_solar, batt_max_power, (batt_kwh - batt_soc_kwh) / 0.95)
            batt_soc_kwh += batt_charge * 0.95
            surplus_after_batt = net_solar - batt_charge

            # Segundo: desviar excedente a Tanque Térmico vía HPWH (Power-to-Heat)
            if surplus_after_batt > 0 and tank_soc_kwh < tank_max_kwh:
                max_elec_for_tank = (tank_max_kwh - tank_soc_kwh) / hpwh_cop
                pv_to_thermal_kw = min(surplus_after_batt, 30.0, max_elec_for_tank)
                tank_soc_kwh += pv_to_thermal_kw * hpwh_cop
                surplus_after_batt -= pv_to_thermal_kw

            pv_curtailed_kw = max(0.0, surplus_after_batt)
        else:
            # Falta energía eléctrica: descargar Batería LFP (priorizando horas pico 16h-21h)
            deficit = -net_solar
            batt_discharge = min(deficit, batt_max_power, batt_soc_kwh * 0.95)
            batt_soc_kwh -= batt_discharge / 0.95
            grid_import_kw = deficit - batt_discharge

        # 4. Balance Térmico (Tanque Solar vs Caldera Gas de respaldo)
        tank_soc_kwh *= 0.995  # Pérdida térmica aislamiento tanque (0.5%/hora)
        if tank_soc_kwh >= dhw_load_kwh:
            tank_soc_kwh -= dhw_load_kwh
            boiler_backup_kwh = 0.0
        else:
            boiler_backup_kwh = dhw_load_kwh - tank_soc_kwh
            tank_soc_kwh = 0.0

        records.append((
            pv_gen_kw, elec_load_kw, dhw_load_kwh, grid_import_kw,
            boiler_backup_kwh, batt_soc_kwh, tank_soc_kwh, pv_to_thermal_kw, pv_curtailed_kw
        ))

    cols = [
        "pv_gen_kw", "elec_load_kw", "dhw_load_kwh", "grid_import_kw",
        "boiler_backup_kwh", "batt_soc_kwh", "tank_soc_kwh", "pv_to_thermal_kw", "pv_curtailed_kw"
    ]
    return pd.concat([df, pd.DataFrame(records, columns=cols)], axis=1)

if __name__ == "__main__":
    res = run_microgrid_simulation()
    self_suff = (1.0 - res["grid_import_kw"].sum() / res["elec_load_kw"].sum()) * 100
    solar_dhw = (1.0 - res["boiler_backup_kwh"].sum() / res["dhw_load_kwh"].sum()) * 100
    print(f"Generación Solar Anual: {res['pv_gen_kw'].sum()/1000:,.1f} MWh")
    print(f"Autosuficiencia Eléctrica Edificio: {self_suff:.1f}%")
    print(f"Fracción Solar Agua Caliente (Power-to-Heat): {solar_dhw:.1f}%")
