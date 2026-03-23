from __future__ import annotations

import json
from pathlib import Path
from urllib import error, parse, request

from packages.common.config import Settings

class WeatherConnector:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.data_dir = Path(settings.connector_data_dir)

    def get_signal(self, site_id: str) -> dict:
        live = self._get_live_signal()
        if live is not None:
            return live
        path = self.data_dir / f"{site_id}_weather.json"
        if not path.exists():
            return {"cloud_cover_risk": "unknown", "pv_uncertainty_ratio": 0.0}
        return json.loads(path.read_text(encoding="utf-8"))

    def _get_live_signal(self) -> dict | None:
        if not self.settings.openweather_api_key:
            return None
        query = parse.urlencode(
            {
                "lat": self.settings.openweather_lat,
                "lon": self.settings.openweather_lon,
                "appid": self.settings.openweather_api_key,
                "units": self.settings.openweather_units,
            }
        )
        url = f"https://api.openweathermap.org/data/2.5/weather?{query}"
        try:
            with request.urlopen(url, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (error.URLError, TimeoutError, json.JSONDecodeError):
            return None
        cloud_pct = float(data.get("clouds", {}).get("all", 0.0))
        risk = "low" if cloud_pct < 25 else "medium" if cloud_pct < 65 else "high"
        return {
            "source": "openweather",
            "city": self.settings.openweather_city,
            "cloud_cover_risk": risk,
            "pv_uncertainty_ratio": round(cloud_pct / 100.0, 2),
            "temperature_c": data.get("main", {}).get("temp"),
        }
