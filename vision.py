"""Optional Azure Vision 4.0 Read adapter; deprecated service, never required."""
import hashlib
import json
import os
from urllib.parse import urlparse
import httpx
from azure_services import ServiceError
from cloud_guard import Guard


class Vision:
    def __init__(self, root, transport=None):
        self.guard = Guard(root)
        self.transport = transport
        self.key = os.getenv("AZURE_VISION_KEY", "").strip()
        p = urlparse(os.getenv("AZURE_VISION_ENDPOINT", "").strip())
        if (
            not self.key
            or p.scheme != "https"
            or not (p.hostname or "").endswith(".cognitiveservices.azure.com")
            or p.path not in ("", "/")
            or p.username
            or p.password
            or p.query
            or p.fragment
            or p.port
        ):
            raise ServiceError("Set a valid Azure Vision F0 resource endpoint and key.")
        self.url = f"https://{p.hostname}/computervision/imageanalysis:analyze"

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
        except (KeyError, TypeError, ValueError) as e:
            raise ServiceError("Azure Vision response invalid.") from e
