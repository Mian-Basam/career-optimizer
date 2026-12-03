"""Tests for server.py. Standard library only.

Run from the app folder:   python3 -m unittest discover tests
"""
import base64
import io
import json
import os
import socket
import sys
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server  # noqa: E402

OPENAI = server.BY_ID["openai"]
ANTHROPIC = server.BY_ID["anthropic"]


class ParseEvents(unittest.TestCase):
    def test_openai_text_delta(self):
        ev = {"choices": [{"delta": {"content": "Hello"}, "finish_reason": None}]}
        self.assertEqual(server.parse_event(OPENAI, ev), ("Hello", None))

    def test_openai_content_parts(self):
        ev = {"choices": [{"delta": {"content": [{"text": "a"}, {"text": "b"}]}}]}
        self.assertEqual(server.parse_event(OPENAI, ev)[0], "ab")

    def test_openai_finish_length(self):
        ev = {"choices": [{"delta": {}, "finish_reason": "length"}]}
        self.assertEqual(server.parse_event(OPENAI, ev), ("", "length"))

    def test_openai_empty_choices(self):
        self.assertEqual(server.parse_event(OPENAI, {"choices": []}), ("", None))

    def test_anthropic_text_delta(self):
        ev = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hi"}}
        self.assertEqual(server.parse_event(ANTHROPIC, ev), ("Hi", None))

    def test_anthropic_stop_reason(self):
        ev = {"type": "message_delta", "delta": {"stop_reason": "max_tokens"}}
        self.assertEqual(server.parse_event(ANTHROPIC, ev), ("", "max_tokens"))

    def test_anthropic_other_events_ignored(self):
        self.assertEqual(server.parse_event(ANTHROPIC, {"type": "ping"}), ("", None))

    def test_error_event_raises(self):
        with self.assertRaises(RuntimeError):
            server.parse_event(OPENAI, {"error": {"message": "overloaded"}})

    def test_full_replies(self):
        self.assertEqual(server.parse_full(OPENAI, {"choices": [{"message": {"content": "x"}, "finish_reason": "stop"}]}), ("x", "stop"))
        self.assertEqual(server.parse_full(ANTHROPIC, {"content": [{"type": "text", "text": "y"}], "stop_reason": "max_tokens"}), ("y", "max_tokens"))


class Resolve(unittest.TestCase):
    def test_missing_key_is_config_error(self):
        os.environ.pop("OPENAI_API_KEY", None)
        with self.assertRaises(server.ConfigError):
            server.resolve({"provider": "openai"})

    def test_unknown_provider(self):
        with self.assertRaises(server.ConfigError):
            server.resolve({"provider": "nope"})

    def test_local_provider_needs_no_key(self):
        p, base, key = server.resolve({"provider": "ollama"})
        self.assertEqual(base, "http://localhost:11434/v1")
        self.assertEqual(key, "")

    def test_custom_base_url_trailing_slash(self):
        _, base, _ = server.resolve({"provider": "custom", "baseUrl": "http://x/v1/"})
        self.assertEqual(base, "http://x/v1")


class Docx(unittest.TestCase):
    MD = ("# Summary\nSenior engineer with **8 years** of *backend* work.\n\n"
          "- Cut build time 40%\n- Led a team of `5`\n\n1. First\n2. Second\n\n"
          "| Skill | Level |\n|---|---|\n| Python | Expert |\n\n```\ncode line\n```\n")

    def test_export_is_valid_docx_and_reads_back(self):
        data = server.build_docx("Resume: optimized", [{"title": "Rewrite", "text": self.MD}])
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIn("word/document.xml", z.namelist())
            self.assertIn("[Content_Types].xml", z.namelist())
        text = server.docx_to_text(data)
        for expected in ("Resume: optimized", "Rewrite", "Summary", "8 years", "Cut build time 40%",
                         "Python | Expert", "code line"):
            self.assertIn(expected, text)
        self.assertNotIn("**", text)

    def test_export_strips_control_chars_and_escapes(self):
        data = server.build_docx("T", [{"title": "A & B <c>", "text": "bad\x01char & <tag>"}])
        text = server.docx_to_text(data)
        self.assertIn("A & B <c>", text)
        self.assertIn("badchar & <tag>", text)

    def test_header_text_included(self):
        buf = io.BytesIO()
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", f'<w:document {ns}><w:body><w:p><w:r><w:t>Body</w:t></w:r></w:p></w:body></w:document>')
            z.writestr("word/header1.xml", f'<w:hdr {ns}><w:p><w:r><w:t>Jane Doe, jane@example.com</w:t></w:r></w:p></w:hdr>')
        text = server.docx_to_text(buf.getvalue())
        self.assertTrue(text.startswith("Jane Doe"))
        self.assertIn("Body", text)

    def test_rejects_doctype(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY a "aaaa">]><x/>')
        with self.assertRaises(ValueError):
            server.docx_to_text(buf.getvalue())

    def test_not_a_zip(self):
        with self.assertRaises(ValueError):
            server.docx_to_text(b"not a zip")

    def test_extract_dispatch(self):
        self.assertEqual(server.extract_text("a.txt", b" hello "), "hello")
        with self.assertRaises(ValueError):
            server.extract_text("a.doc", b"")
        with self.assertRaises(ValueError):
            server.extract_text("a.exe", b"")


class PortFallback(unittest.TestCase):
    def test_moves_to_next_free_port(self):
        blocker = socket.socket()
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        busy = blocker.getsockname()[1]
        try:
            srv, port = server.bind(busy, tries=10)
            try:
                self.assertNotEqual(port, busy)
                self.assertTrue(busy < port < busy + 10)
            finally:
                srv.server_close()
        finally:
            blocker.close()


# ---------- end-to-end through the real handler, against a fake provider ----------

class FakeProvider(BaseHTTPRequestHandler):
    """Streams a canned reply. The model name chooses the behaviour."""

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model = body["model"]
        if model == "missing":
            return self.reply_json(404, {"error": {"message": "model not found"}})
        if model == "toolong":
            return self.reply_json(400, {"error": {"message": "max_tokens is too large"}})
        anthropic = self.path.endswith("/messages")
        stop = "max_tokens" if model == "cut" and anthropic else "length" if model == "cut" else ("end_turn" if anthropic else "stop")
        if anthropic:
            events = [{"type": "content_block_delta", "delta": {"text": "Hello "}},
                      {"type": "content_block_delta", "delta": {"text": "world"}},
                      {"type": "message_delta", "delta": {"stop_reason": stop}}]
        else:
            events = [{"choices": [{"delta": {"content": "Hello "}}]},
                      {"choices": [{"delta": {"content": "world"}}]},
                      {"choices": [{"delta": {}, "finish_reason": stop}]}]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for ev in events:
            self.wfile.write(f"data: {json.dumps(ev)}\n\n".encode())
        if not anthropic:
            self.wfile.write(b"data: [DONE]\n\n")

    def reply_json(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeProvider)
        cls.app, _ = server.bind(0)
        cls.port = cls.app.server_address[1]
        for s in (cls.fake, cls.app):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        cls.fake_url = f"http://127.0.0.1:{cls.fake.server_address[1]}/v1"

    @classmethod
    def tearDownClass(cls):
        for s in (cls.fake, cls.app):
            s.shutdown()
            s.server_close()

    def post(self, path, obj):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(obj).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def chat(self, provider, model):
        return self.post("/api/chat", {"provider": provider, "apiKey": "k", "baseUrl": self.fake_url,
                                       "model": model, "prompt": "hi", "maxTokens": 100})

    def test_openai_stream(self):
        code, body = self.chat("custom", "ok")
        self.assertEqual((code, body.decode()), (200, "Hello world"))

    def test_anthropic_stream(self):
        code, body = self.chat("anthropic", "ok")
        self.assertEqual((code, body.decode()), (200, "Hello world"))

    def test_cut_off_note(self):
        for provider in ("custom", "anthropic"):
            code, body = self.chat(provider, "cut")
            self.assertEqual(code, 200)
            self.assertIn("[Cut off:", body.decode())
            self.assertIn("(100)", body.decode())

    def test_missing_model_is_fatal(self):
        code, body = self.chat("custom", "missing")
        self.assertEqual(code, 502)
        self.assertTrue(json.loads(body)["fatal"])

    def test_bad_request_is_not_fatal(self):
        code, body = self.chat("custom", "toolong")
        self.assertEqual(code, 502)
        self.assertFalse(json.loads(body)["fatal"])

    def test_no_model_is_fatal(self):
        code, body = self.chat("custom", "")
        self.assertEqual(code, 400)
        self.assertTrue(json.loads(body)["fatal"])

    def test_extract_and_export_endpoints(self):
        code, data = self.post("/api/export/docx", {"title": "T", "parts": [{"title": "S", "text": "- point"}]})
        self.assertEqual(code, 200)
        code, body = self.post("/api/extract", {"name": "r.docx", "data": base64.b64encode(data).decode()})
        self.assertEqual(code, 200)
        self.assertIn("point", json.loads(body)["text"])

    def test_extract_pdf_without_library_explains(self):
        code, body = self.post("/api/extract", {"name": "r.pdf", "data": base64.b64encode(b"%PDF-1.4").decode()})
        self.assertEqual(code, 400)
        self.assertTrue(json.loads(body)["error"])


if __name__ == "__main__":
    unittest.main()
