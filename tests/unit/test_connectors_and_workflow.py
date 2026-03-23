from pathlib import Path

from packages.common.bootstrap import get_container
from packages.common.config import get_settings
from packages.common.workflow import gather_external_signals


def test_gather_external_signals_reads_connector_samples(monkeypatch) -> None:
    monkeypatch.setenv("CONNECTOR_DATA_DIR", str(Path("data/connectors").resolve()))
    get_container.cache_clear()
    get_settings.cache_clear()

    signals = gather_external_signals("site_001")

    assert signals["tariff_type"] == "tou_rtp_hybrid"
    assert signals["cloud_cover_risk"] == "medium"
    assert signals["dr_active"] is False
