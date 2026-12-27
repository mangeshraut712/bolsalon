"""Local-only BolSalon web app. No account, network STT, or storage."""
from __future__ import annotations

import io
import json
import os
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from intake import parse_transcript

RATE = 16_000
MAX_SECONDS = 30
MAX_AUDIO = RATE * 2 * MAX_SECONDS + 4096
MAX_TEXT = 2_000
# ASCII-escaped JSON can use two six-byte Unicode escapes per code point.
MAX_JSON = MAX_TEXT * 12 + len(b'{"text": ""}')
STATIC = Path(__file__).parent / "static"
PAGES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/style.css": ("style.css", "text/css"),
         "/sample-hi.wav": ("sample-hi.wav", "audio/wav")}

class BadRequest(ValueError):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status

def pcm_from_wav(payload: bytes) -> bytes:
    try:
        with wave.open(io.BytesIO(payload), "rb") as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype()) != (1, 2, RATE, "NONE"):
                raise BadRequest("Use mono 16 kHz PCM WAV audio.")
            frames = w.getnframes()
            if not 0 < frames <= RATE * MAX_SECONDS:
                raise BadRequest("Record at most 30 seconds of audio.")
            pcm = w.readframes(frames)
            if len(pcm) != frames * 2:
                raise BadRequest("The WAV recording is incomplete.")
            return pcm
    except (wave.Error, EOFError):
        raise BadRequest("The recording could not be read as WAV.") from None

class LocalSpeech:
    def __init__(self, path: str):
        self.path = path
        self.model = None

    def __call__(self, pcm: bytes) -> str:
        from vosk import KaldiRecognizer, Model, SetLogLevel
        if self.model is None:
            SetLogLevel(-1)
            self.model = Model(self.path)
        recognizer = KaldiRecognizer(self.model, RATE)
        pieces = []
        for start in range(0, len(pcm), 8000):
            if recognizer.AcceptWaveform(pcm[start:start + 8000]):
                pieces.append(json.loads(recognizer.Result()).get("text", ""))
        pieces.append(json.loads(recognizer.FinalResult()).get("text", ""))
        return " ".join(part.strip() for part in pieces if part.strip())

def make_handler(speech):
    audio_slot = threading.BoundedSemaphore(1)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(12)

        def log_message(self, _format, *_args):
            return  # No local transcript, audio, or request log.

        def send_bytes(self, status, kind, body):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "microphone=(self)")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; object-src 'none'; frame-ancestors 'none'; media-src 'self' blob:")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, status, payload):
            self.send_bytes(status, "application/json; charset=utf-8",
                            json.dumps(payload, ensure_ascii=False).encode())

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/health":
                self.send_json(200, {"ok": True, "mode": "hosted" if os.environ.get("VERCEL") else "local"})
                return
            entry = PAGES.get(path)
            if entry and (STATIC / entry[0]).is_file():
                self.send_bytes(200, entry[1] + ("; charset=utf-8" if entry[1].startswith("text/") else ""),
                                (STATIC / entry[0]).read_bytes())
                return
            self.send_json(404, {"error": "Not found."})

        def body(self, maximum, media):
            if self.headers.get("Transfer-Encoding"):
                raise BadRequest("Use a request with a known size.", 411)
            if self.headers.get_content_type() != media:
                raise BadRequest("Unsupported request format.", 415)
            try:
                count = int(self.headers.get("Content-Length", ""))
            except ValueError:
                raise BadRequest("Use a request with a known size.", 411) from None
            if not 0 < count <= maximum:
                raise BadRequest("This request is too large or empty.", 413)
            result = self.rfile.read(count)
            if len(result) != count:
                raise BadRequest("The request ended early.")
            return result

        def do_POST(self):
            path = urlsplit(self.path).path
            try:
                if path == "/api/draft":
                    raw = self.body(MAX_JSON, "application/json")
                    try:
                        request = json.loads(raw)
                    except (UnicodeError, json.JSONDecodeError):
                        raise BadRequest("Send a valid transcript.") from None
                    if not isinstance(request, dict) or set(request) != {"text"} or not isinstance(request["text"], str):
                        raise BadRequest("Send only the transcript text.")
                    if len(request["text"]) > MAX_TEXT:
                        raise BadRequest("Keep the transcript to 2,000 characters or fewer.")
                    self.send_json(200, {"draft": parse_transcript(request["text"])})
                elif path == "/api/transcribe":
                    if not audio_slot.acquire(blocking=False):
                        raise BadRequest("Another recording is processing. Try again in a moment.", 429)
                    try:
                        pcm = pcm_from_wav(self.body(MAX_AUDIO, "audio/wav"))
                        try:
                            result = speech(pcm)
                        # SystemExit: the model installer exits (not raises Exception) on a bad archive
                        except (Exception, SystemExit):
                            raise BadRequest("Local Hindi recognition is unavailable. You can type the request.", 503) from None
                    finally:
                        audio_slot.release()
                    self.send_json(200, {"transcript": result})
                else:
                    self.send_json(404, {"error": "Not found."})
            except BadRequest as exc:
                self.send_json(exc.status, {"error": str(exc)})

    return Handler

def make_server(host, port, speech):
    return ThreadingHTTPServer((host, port), make_handler(speech))

def hosted_recognize(pcm):
    if not Path(hosted_speech.path).is_dir():
        from scripts.fetch_model import install
        install("https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip",
                "7c50a10866889f0ac21d912c20537a055a597ed09fc1d3e5bcd798f9f0017e48",
                hosted_speech.path)
    return hosted_speech(pcm)

hosted_speech = LocalSpeech("/tmp/bolsalon-hindi-model")

class handler(make_handler(hosted_recognize)):
    """Vercel Python HTTP entry point."""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "3000"))
    speech = LocalSpeech(os.environ.get("VOSK_MODEL", "/app/model"))
    with make_server(os.environ.get("BIND", "127.0.0.1"), port, speech) as server:
        print(f"BolSalon listening on port {port}", file=sys.stderr, flush=True)
        server.serve_forever()
