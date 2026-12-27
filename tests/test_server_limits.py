"""Request-limit and fallback paths of the local BolSalon server.

These go through a real socket with http.client so the server sees the exact
headers under test (urllib would add or fix Content-Length itself).
"""
import http.client
import json
import socket
import sys
import threading
import types
import unittest
from unittest.mock import patch

import server
from server import MAX_JSON, MAX_TEXT, LocalSpeech, make_server
from test_server import wav


class ServerLimits(unittest.TestCase):
    def setUp(self):
        self.calls = 0
        self.release = threading.Event()
        self.entered = threading.Event()

        def fake(pcm):
            self.calls += 1
            self.entered.set()
            self.release.wait(4)
            return "ok"

        self.server = make_server("127.0.0.1", 0, fake)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_port

    def tearDown(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=4)
        try:
            conn.putrequest(method, path, skip_accept_encoding=True)
            for key, value in (headers or {}).items():
                conn.putheader(key, value)
            conn.endheaders(body)
            response = conn.getresponse()
            return response.status, json.loads(response.read() or b"null")
        finally:
            conn.close()

    def draft(self, raw, media="application/json"):
        return self.request("POST", "/api/draft", raw,
                            {"Content-Type": media, "Content-Length": str(len(raw))})

    def test_health_reports_local_mode(self):
        with patch.dict(server.os.environ, {}, clear=False) as env:
            env.pop("VERCEL", None)
            self.assertEqual(self.request("GET", "/health"), (200, {"ok": True, "mode": "local"}))

    def test_health_reports_hosted_mode_on_vercel(self):
        with patch.dict(server.os.environ, {"VERCEL": "1"}):
            self.assertEqual(self.request("GET", "/health")[1]["mode"], "hosted")

    def test_unknown_paths_are_404_for_get_and_post(self):
        self.assertEqual(self.request("GET", "/server.py")[0], 404)
        self.assertEqual(self.draft(b"{}")[0], 422)
        status, body = self.request("POST", "/api/other", None,
                                    {"Content-Type": "application/json", "Content-Length": "1"})
        self.assertEqual((status, body), (404, {"error": "Not found."}))

    def test_draft_returns_parsed_fields(self):
        status, body = self.draft(json.dumps({"text": "बाल कटवाना है"}).encode())
        self.assertEqual(status, 200)
        self.assertIn("draft", body)

    def test_draft_rejects_wrong_media_type(self):
        # A header-only rejection can close the connection before a body is read.
        status, _ = self.request("POST", "/api/draft", None,
                                 {"Content-Type": "text/plain", "Content-Length": "1"})
        self.assertEqual(status, 415)

    def test_draft_rejects_chunked_body(self):
        # Without the transfer-encoding check, a zero length would return 413.
        status, _ = self.request("POST", "/api/draft", None, {
            "Content-Type": "application/json",
            "Transfer-Encoding": "chunked",
            "Content-Length": "0",
        })
        self.assertEqual(status, 411)

    def test_draft_rejects_missing_or_bad_length(self):
        status, _ = self.request("POST", "/api/draft", None, {"Content-Type": "application/json"})
        self.assertEqual(status, 411)
        status, _ = self.request("POST", "/api/draft", None,
                                 {"Content-Type": "application/json", "Content-Length": "ten"})
        self.assertEqual(status, 411)

    def test_draft_rejects_empty_and_oversized_bodies(self):
        self.assertEqual(self.draft(b"")[0], 413)
        status, _ = self.request("POST", "/api/draft", None,
                                 {"Content-Type": "application/json", "Content-Length": str(MAX_JSON + 1)})
        self.assertEqual(status, 413)

    def test_draft_rejects_a_body_shorter_than_its_length(self):
        conn = socket.create_connection(("127.0.0.1", self.port), timeout=4)
        try:
            conn.sendall(b"POST /api/draft HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                         b'Content-Length: 50\r\n\r\n{"text":"hi"}')
            conn.shutdown(socket.SHUT_WR)
            reply = b""
            while chunk := conn.recv(4096):
                reply += chunk
        finally:
            conn.close()
        self.assertTrue(reply.startswith(b"HTTP/1.0 422") or reply.startswith(b"HTTP/1.1 422"), reply[:40])
        self.assertIn("ended early", reply.decode())

    def test_draft_rejects_invalid_json_and_wrong_shapes(self):
        for raw in (b"{", b"\xff\xfe", b'["hi"]', b'{"text": 3}', b"{}"):
            with self.subTest(raw=raw):
                self.assertEqual(self.draft(raw)[0], 422)

    def test_draft_text_length_limit(self):
        self.assertEqual(self.draft(json.dumps({"text": "a" * MAX_TEXT}).encode())[0], 200)
        status, body = self.draft(json.dumps({"text": "a" * (MAX_TEXT + 1)}).encode())
        self.assertEqual(status, 422)
        self.assertIn("2,000", body["error"])

    def test_draft_limit_accepts_equivalent_utf8_and_escaped_json(self):
        for unit in ("क", "💇"):
            with self.subTest(unit=unit):
                payload = {"text": unit * MAX_TEXT}
                raw = json.dumps(payload, ensure_ascii=False).encode()
                escaped = json.dumps(payload).encode()
                status, result = self.draft(raw)
                self.assertEqual(status, 200)
                self.assertEqual(self.draft(escaped), (status, result))

    def test_second_recording_while_one_is_processing_is_429(self):
        audio = wav()
        headers = {"Content-Type": "audio/wav", "Content-Length": str(len(audio))}
        first = {}
        worker = threading.Thread(
            target=lambda: first.update(result=self.request("POST", "/api/transcribe", audio, headers)))
        worker.start()
        self.assertTrue(self.entered.wait(4))
        status, body = self.request("POST", "/api/transcribe", None, headers)
        self.release.set()
        worker.join(4)
        self.assertEqual(status, 429)
        self.assertIn("Another recording", body["error"])
        self.assertEqual(first["result"], (200, {"transcript": "ok"}))
        self.assertEqual(self.calls, 1)
        # The slot is released afterwards.
        self.assertEqual(self.request("POST", "/api/transcribe", audio, headers)[0], 200)


class FakeRecognizer:
    def __init__(self, model, rate):
        self.chunks = []
        self.rate = rate

    def AcceptWaveform(self, chunk):
        self.chunks.append(len(chunk))
        return len(self.chunks) == 1

    def Result(self):
        return json.dumps({"text": " namaste "})

    def FinalResult(self):
        return json.dumps({"text": "" if len(self.chunks) < 3 else "kal shaam"})


class LocalSpeechTests(unittest.TestCase):
    def setUp(self):
        self.models = []
        fake = types.SimpleNamespace(
            KaldiRecognizer=FakeRecognizer,
            Model=lambda path: self.models.append(path) or object(),
            SetLogLevel=lambda level: None,
        )
        patcher = patch.dict(sys.modules, {"vosk": fake})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_feeds_8000_byte_chunks_and_joins_non_empty_text(self):
        speech = LocalSpeech("/models/hi")
        self.assertEqual(speech(b"\0" * 20000), "namaste kal shaam")
        self.assertEqual(speech(b"\0" * 100), "namaste")

    def test_loads_the_model_once(self):
        speech = LocalSpeech("/models/hi")
        speech(b"\0" * 10)
        speech(b"\0" * 10)
        self.assertEqual(self.models, ["/models/hi"])


if __name__ == "__main__":
    unittest.main()
