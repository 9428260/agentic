from __future__ import annotations

import json
from pathlib import Path


class DRConnector:
    def __init__(self, data_dir: str | Path) -> None:
        self.data_dir = Path(data_dir)

    def get_signal(self, site_id: str) -> dict:
        path = self.data_dir / f"{site_id}_dr.json"
        if not path.exists():
            return {"dr_active": False, "reward_krw_per_kwh": 0.0, "required_reduction_kw": 0.0}
        return json.loads(path.read_text(encoding="utf-8"))
