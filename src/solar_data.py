import os
import requests
import pandas as pd

def fetch_solar_weather(year: int = 2025, lat: float = 43.6532, lon: float = -79.3832) -> pd.DataFrame:
    base_url = "https://archive-api." + "open-meteo.com" + "/v1/archive"
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": f"{year}-01-01",
        "end_date": f"{year}-12-31",
        "hourly": "temperature_2m,shortwave_radiation",
        "timezone": "America/Toronto"
    }
    response = requests.get(base_url, params=params)
    response.raise_for_status()
    data = response.json()

    df = pd.DataFrame({
        "timestamp": pd.to_datetime(data["hourly"]["time"]),
        "temp_c": data["hourly"]["temperature_2m"],
        "ghi_wm2": data["hourly"]["shortwave_radiation"]  # Irradiancia Global Horizontal (W/m²)
    })
    return df

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    df = fetch_solar_weather(2025)
    df.to_csv("data/solar_weather_2025.csv", index=False)
    print(f"Horas descargadas: {len(df)}")
    print(f"Irradiancia máxima registrada: {df['ghi_wm2'].max()} W/m²")
    print(f"Recurso solar anual: {df['ghi_wm2'].sum() / 1000:.1f} kWh/m²-año")
