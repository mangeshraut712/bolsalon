"""Check a running build and offline sound recognition, without secrets."""
from pathlib import Path
import json
import os
import urllib.request

base = os.getenv("BOLSALON_URL", "http://127.0.0.1:3000")
with urllib.request.urlopen(base + "/", timeout=8) as r:
    assert b"BolSalon" in r.read()
with urllib.request.urlopen(base + "/health", timeout=8) as r:
    assert json.load(r) == {"ok": True, "mode": "local"}
sample = Path("static/sample-hi.wav").read_bytes()
request = urllib.request.Request(base + "/api/transcribe", data=sample, headers={"Content-Type": "audio/wav"})
with urllib.request.urlopen(request, timeout=60) as r:
    text = json.load(r)["transcript"]
assert text, "A real audio-to-text result is required."
request = urllib.request.Request(
    base + "/api/draft", data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(request, timeout=8) as r:
    result = json.load(r)
assert result["draft"] == {"service": "", "day": "शुक्रवार", "time": "शाम"}, result
print(json.dumps({"transcript": text, **result}, ensure_ascii=False))
