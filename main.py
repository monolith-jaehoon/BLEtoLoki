from __future__ import annotations

import argparse
import logging
import signal

from ble_service import BleService, MeasurementEvent
from config import load_config
from loki_client import LokiClient


def _resolve_log_level(level: str) -> int:
    resolved = logging.getLevelName(level.upper())
    if isinstance(resolved, int):
        return resolved
    return logging.INFO


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="BLE LYWSDCGQ to Loki logger")
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to config.json (default: config.json)",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    config = load_config(args.config)
    logging.basicConfig(
        level=_resolve_log_level(config.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("bleak").setLevel(logging.WARNING)
    logging.getLogger("bleak.backends").setLevel(logging.WARNING)
    logging.getLogger("bleak.backends.bluezdbus").setLevel(logging.WARNING)
    logging.getLogger("dbus").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    loki_client = LokiClient(config.loki.url, {})
    service = BleService(config)

    def handle_measurement(event: MeasurementEvent) -> None:
        temperature = "" if event.temperature is None else str(event.temperature)
        humidity = "" if event.humidity is None else str(event.humidity)
        pressure = ""
        rssi = str(event.rssi)

        line = (
            f"temperature={temperature},humidity={humidity},"
            f"pressure={pressure},rssi={rssi}"
        )

        tags = {"weather": event.place}
        loki_client.send(line, tags)

    service.register_handler(handle_measurement)
    service.start()

    def handle_signal(_signum, _frame) -> None:
        service.stop()
        loki_client.close()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    try:
        signal.pause()
    finally:
        service.stop()
        loki_client.close()


if __name__ == "__main__":
    main()