import io
import json
import threading
import unittest
import urllib.error
import urllib.request
import wave

from server import make_server, pcm_from_wav

def wav(rate=16000, frames=320):
    target = io.BytesIO()
    with wave.open(target, "wb") as handle:
        handle.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        handle.writeframes(b"\0\0" * frames)
    return target.getvalue()

class ServerContract(unittest.TestCase):
    def setUp(self):
        self.seen = []
        def fake(pcm):
            self.seen.append(pcm)
            return "बाल कटवाना है शुक्रवार शाम"
        self.server = make_server("127.0.0.1", 0, fake)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def post(self, path, data, media):
        return urllib.request.urlopen(urllib.request.Request(
            self.url + path, data=data, headers={"Content-Type": media}
        ), timeout=4)

    def test_serves_real_main_screen(self):
        with urllib.request.urlopen(self.url, timeout=4) as response:
            self.assertIn("BolSalon", response.read().decode())
            self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_audio_produces_editable_transcript(self):
        with self.post("/api/transcribe", wav(), "audio/wav") as response:
            self.assertEqual(json.load(response)["transcript"], "बाल कटवाना है शुक्रवार शाम")
        self.assertEqual(len(self.seen), 1)
        self.assertEqual(len(self.seen[0]), 640)

    def test_rejects_non_audio_and_wrong_rate_before_engine(self):
        for payload, code in [(b"not audio", 422), (wav(44100), 422), (wav(frames=0), 422)]:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.post("/api/transcribe", payload, "audio/wav")
            self.assertEqual(ctx.exception.code, code)
            ctx.exception.close()
        self.assertEqual(self.seen, [])

    def test_draft_does_not_choose_between_spoken_days(self):
        payload = json.dumps({"text": "हेयरकट शुक्रवार या शनिवार शाम"}).encode()
        with self.post("/api/draft", payload, "application/json") as response:
            self.assertEqual(json.load(response)["draft"],
                             {"service": "हेयरकट", "day": "", "time": "शाम"})

    def test_parse_rejects_unexpected_fields(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post("/api/draft", b'{"text":"hi","customer":"not allowed"}', "application/json")
        self.assertEqual(ctx.exception.code, 422)
        ctx.exception.close()

    def test_audio_duration_is_bounded(self):
        with self.assertRaises(ValueError):
            pcm_from_wav(wav(frames=16000 * 31))


class RecognitionExit(unittest.TestCase):
    def test_engine_exit_becomes_a_503_not_a_dropped_connection(self):
        def installer_exits(pcm):
            raise SystemExit("Hindi model SHA-256 did not match the pinned archive.")

        server = make_server("127.0.0.1", 0, installer_exits)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/api/transcribe",
                data=wav(),
                headers={"Content-Type": "audio/wav"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(request, timeout=4)
            self.assertEqual(ctx.exception.code, 503)
            ctx.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
