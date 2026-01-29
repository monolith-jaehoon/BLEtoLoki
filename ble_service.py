from __future__ import annotations

import asyncio
import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from bleak import BleakScanner
from home_assistant_bluetooth import BluetoothServiceInfo
from xiaomi_ble.parser import XiaomiBluetoothDeviceData

from config import AppConfig

_LOGGER = logging.getLogger(__name__)


@dataclass
class Measurement:
    temperature: float | None
    humidity: float | None


@dataclass
class MeasurementEvent:
    mac: str
    temperature: float | None
    humidity: float | None
    rssi: int
    place: str
    sensor_type: str


def _extract_measurements(update: Any) -> Measurement | None:
    entity_values = getattr(update, "entity_values", None)
    if not entity_values:
        return None

    temperature = None
    humidity = None

    for key, value in entity_values.items():
        key_name = getattr(key, "key", str(key))
        native_value = getattr(value, "native_value", None)
        if key_name == "temperature":
            temperature = native_value
        elif key_name == "humidity":
            humidity = native_value

    if temperature is None and humidity is None:
        return None

    return Measurement(temperature=temperature, humidity=humidity)


class BleCollector:
    def __init__(
        self,
        config: AppConfig,
        callbacks: list[Callable[[MeasurementEvent], None]],
        callback_lock: threading.Lock,
    ) -> None:
        self._config = config
        self._sensors = {s.mac: s for s in config.sensors}
        self._parsers = {
            s.mac: XiaomiBluetoothDeviceData(
                bindkey=bytes.fromhex(s.bindkey) if s.bindkey else None
            )
            for s in config.sensors
        }
        self._last_publish: dict[str, float] = {}
        self._scanner: BleakScanner | None = None
        self._callbacks = callbacks
        self._callback_lock = callback_lock

    def _build_service_info(
        self, device, advertisement_data, mac: str
    ) -> BluetoothServiceInfo:
        service_data = {
            str(uuid): data for uuid, data in (advertisement_data.service_data or {}).items()
        }
        return BluetoothServiceInfo(
            name=advertisement_data.local_name or device.name or "",
            address=mac,
            rssi=advertisement_data.rssi,
            manufacturer_data=advertisement_data.manufacturer_data or {},
            service_data=service_data,
            service_uuids=[str(uuid) for uuid in (advertisement_data.service_uuids or [])],
            source="bleak",
        )

    def _should_publish(self, mac: str) -> bool:
        now = time.monotonic()
        last = self._last_publish.get(mac, 0)
        min_interval = self._config.scan.min_publish_interval_seconds
        if now - last < min_interval:
            return False
        self._last_publish[mac] = now
        return True

    async def _handle(self, device, advertisement_data) -> None:
        mac = device.address.upper()
        if mac not in self._sensors:
            return
        _LOGGER.debug("Matched MAC %s", mac)
        if not advertisement_data.service_data:
            _LOGGER.debug("No service_data for %s", mac)
            return

        service_info = self._build_service_info(device, advertisement_data, mac)
        parser = self._parsers[mac]

        if not parser.supported(service_info):
            _LOGGER.debug(
                "Parser does not support service_data keys=%s for %s",
                list(service_info.service_data.keys()),
                mac,
            )
            return

        update = parser.update(service_info)
        if not update:
            _LOGGER.debug("Parser update returned no data for %s", mac)
            return

        measurement = _extract_measurements(update)
        if not measurement:
            _LOGGER.debug("No temperature/humidity values for %s", mac)
            return

        if not self._should_publish(mac):
            return

        event = MeasurementEvent(
            mac=mac,
            temperature=measurement.temperature,
            humidity=measurement.humidity,
            rssi=advertisement_data.rssi,
            place=self._sensors[mac].place,
            sensor_type=self._sensors[mac].sensor_type,
        )

        _LOGGER.debug(
            "Measurement: temperature=%s humidity=%s rssi=%s place=%s type=%s",
            measurement.temperature,
            measurement.humidity,
            advertisement_data.rssi,
            self._sensors[mac].place,
            self._sensors[mac].sensor_type,
        )

        self._emit(event)

    def _emit(self, event: MeasurementEvent) -> None:
        with self._callback_lock:
            callbacks = list(self._callbacks)
        for callback in callbacks:
            try:
                callback(event)
            except Exception:
                _LOGGER.exception("Measurement callback failed")

    def _build_scanner(self) -> BleakScanner:
        def detection_callback(device, advertisement_data) -> None:
            asyncio.create_task(self._handle(device, advertisement_data))

        return BleakScanner(detection_callback=detection_callback)

    async def start(self) -> None:
        self._scanner = self._build_scanner()
        await self._scanner.start()

    async def stop(self) -> None:
        if self._scanner is None:
            return
        await self._scanner.stop()
        self._scanner = None


async def run_ble_collector(
    config: AppConfig,
    stop_event: asyncio.Event,
    callbacks: list[Callable[[MeasurementEvent], None]],
    callback_lock: threading.Lock,
) -> None:
    collector = BleCollector(config, callbacks, callback_lock)

    await collector.start()
    try:
        await stop_event.wait()
    finally:
        await collector.stop()


class BleService:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run_loop, name="ble-event-loop")
        self._ready = threading.Event()
        self._stop_event: asyncio.Event | None = None
        self._callbacks: list[Callable[[MeasurementEvent], None]] = []
        self._callback_lock = threading.Lock()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._stop_event = asyncio.Event()
        self._ready.set()
        self._loop.run_until_complete(
            run_ble_collector(
                self._config,
                self._stop_event,
                self._callbacks,
                self._callback_lock,
            )
        )
        self._loop.stop()

    def start(self) -> None:
        if self._thread.is_alive():
            return
        self._thread.start()
        self._ready.wait()

    def register_handler(self, callback: Callable[[MeasurementEvent], None]) -> None:
        with self._callback_lock:
            self._callbacks.append(callback)

    def stop(self) -> None:
        if not self._thread.is_alive():
            return
        if self._stop_event is not None:
            self._loop.call_soon_threadsafe(self._stop_event.set)
        self._thread.join()
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._loop.close()