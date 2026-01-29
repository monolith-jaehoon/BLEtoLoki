from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class LokiConfig:
    url: str


@dataclass(frozen=True)
class ScanConfig:
    min_publish_interval_seconds: float = 30.0


@dataclass(frozen=True)
class SensorConfig:
    mac: str
    bindkey: str = ""
    place: str = ""
    sensor_type: str = ""


@dataclass(frozen=True)
class AppConfig:
    loki: LokiConfig
    scan: ScanConfig
    sensors: list[SensorConfig]
    log_level: str = "INFO"

    @staticmethod
    def _normalize_mac(mac: str) -> str:
        return mac.strip().upper()

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        loki_raw = data.get("loki") or {}
        url = loki_raw.get("url")
        if not url:
            raise ValueError("loki.url is required")

        loki = LokiConfig(url=url)

        scan_raw = data.get("scan") or {}
        scan = ScanConfig(
            min_publish_interval_seconds=float(scan_raw.get("min_publish_interval_seconds", 30)),
        )

        sensors_raw = data.get("sensors") or []
        if not sensors_raw:
            raise ValueError("sensors must contain at least one item")

        sensors = [
            SensorConfig(
                mac=cls._normalize_mac(item.get("mac", "")),
                bindkey=item.get("bindkey", ""),
                place=item.get("place", ""),
                sensor_type=item.get("type", ""),
            )
            for item in sensors_raw
            if item.get("mac")
        ]

        if not sensors:
            raise ValueError("sensors must include mac values")

        log_level = str(data.get("log_level", "INFO")).upper()
        return cls(loki=loki, scan=scan, sensors=sensors, log_level=log_level)


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    return AppConfig.from_dict(raw)