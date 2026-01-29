from __future__ import annotations

import json
import logging
import time

import httpx


class LokiClient:
    def __init__(self, url: str, base_labels: dict[str, str]) -> None:
        self._url = url
        self._base_labels = dict(base_labels)
        self._client = httpx.Client(timeout=10.0)
        self._logger = logging.getLogger(__name__)

    def send(self, line: str, tags: dict[str, str]) -> None:
        labels = dict(self._base_labels)
        labels.update(tags)

        payload = {
            "streams": [
                {
                    "stream": labels,
                    "values": [[str(time.time_ns()), line]],
                }
            ]
        }
        response = self._client.post(
            self._url,
            content=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        if response.status_code < 200 or response.status_code >= 300:
            self._logger.error("Loki push failed (%s): %s", response.status_code, payload)
        response.raise_for_status()

    def close(self) -> None:
        self._client.close()