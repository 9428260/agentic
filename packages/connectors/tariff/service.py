from __future__ import annotations

import json
from pathlib import Path


class TariffConnector:
    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)

    def get_signal(self, site_id: str) -> dict:
        path = self.data_dir / f"{site_id}_tariff.json"
        if not path.exists():
            return {"tariff_type": "default", "peak_price_krw": 0.0, "offpeak_price_krw": 0.0}
        return json.loads(path.read_text(encoding="utf-8"))
