"""Optional Azure Vision 4.0 Read adapter; deprecated service, never required."""
import hashlib
import json
import os
import httpx
from azure_services import ServiceError, resource_endpoint
from cloud_guard import Guard


class Vision:
    @staticmethod
    def settings():
        key = os.getenv("AZURE_VISION_KEY", "").strip()
        if not key:
            raise ServiceError("Set a valid Azure Vision F0 resource key.")
        endpoint = resource_endpoint(
            os.getenv("AZURE_VISION_ENDPOINT", ""), "cognitiveservices.azure.com"
        )
        return key, endpoint + "/computervision/imageanalysis:analyze"

    def __init__(self, root, transport=None, *, use_cache=True):
        self.key, self.url = self.settings()
        self.guard = Guard(root, use_cache=use_cache)
        self.transport = transport

    def read(self, path):
        payload = path.read_bytes()

        def request():
            try:
                with httpx.Client(timeout=httpx.Timeout(30, connect=8), transport=self.transport) as client:
                    r = client.post(
                        self.url,
                        params={"api-version": "2024-02-01", "features": "read"},
                        headers={"Ocp-Apim-Subscription-Key": self.key, "Content-Type": "application/octet-stream"},
                        content=payload,
                    )
            except httpx.RequestError as e:
                raise ServiceError("Azure Vision network failure.") from e
            if r.status_code in (401, 403):
                raise ServiceError(f"Azure Vision authentication failed (HTTP {r.status_code}).")
            if r.status_code == 429:
                raise ServiceError("Azure Vision quota exceeded (HTTP 429).")
            if not r.is_success:
                raise ServiceError(f"Azure Vision HTTP {r.status_code}.")
            return r.content

        key = b"ocr" + self.url.encode() + hashlib.sha256(self.key.encode()).digest() + payload
        try:
            data = json.loads(self.guard.call("ocr", 1, key, request))
            return [
                line["text"]
                for block in data["readResult"]["blocks"]
                for line in block["lines"]
                if isinstance(line.get("text"), str)
            ]
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise ServiceError("Azure Vision response invalid.") from e
