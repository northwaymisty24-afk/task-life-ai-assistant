"""OpenAI-compatible wire test on localhost. This does not call a paid provider."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from mvp.app import make_pipeline
from mvp.llm_client import build_client_or_none
from mvp.task_fields import business_today


class ModelConfigTest(unittest.TestCase):
    def test_live_missing_key_does_not_silently_use_mock(self):
        with patch.dict(os.environ, {"LLM_MODE": "opencode", "OPENCODE_API_KEY": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                build_client_or_none()

    def test_compatible_http_parser_fallback_and_trace(self):
        seen = []
        class Stub(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_POST(self):
                payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path,payload["model"],self.headers["Authorization"] == "Bearer synthetic-key"))
                if payload["model"] == "model-primary":
                    self.send_response(503)
                    self.end_headers()
                    self.wfile.write(b'{"message":"synthetic failure"}')
                    return
                result={"records":[{"kind":"task","title":"提交论文","content":"提交论文","status":"pending",
                           "occurred_on":business_today().isoformat(),"due_at":None,"confidence":0.99,"evidence":"提交论文","payload":{}}],
                        "clarification":None,"diary_fragments":[]}
                body=json.dumps({"model":"model-returned","choices":[{"message":{"content":json.dumps(result,ensure_ascii=False)},"finish_reason":"stop"}],
                                 "usage":{"prompt_tokens":123,"completion_tokens":77}},ensure_ascii=False).encode()
                self.send_response(200);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        server=HTTPServer(("127.0.0.1",0),Stub)
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with TemporaryDirectory() as d, patch.dict(os.environ, {"LLM_MODE":"opencode","OPENCODE_API_KEY":"synthetic-key",
                "OPENCODE_GO_BASE_URL":f"http://127.0.0.1:{server.server_port}/v1",
                "OPENCODE_GO_MODEL":"model-primary","OPENCODE_GO_FALLBACK_MODEL":"model-fallback"},clear=False):
                pipeline=make_pipeline(Path(d)/"db.sqlite")
                response=pipeline.run_turn(user_id="synthetic-user",source="h5",source_message_id="model-e2e",content="提交论文")
                self.assertEqual(response["code"],"OK")
                self.assertEqual(len(response["data"]["tasks"]),1)
                trace=pipeline.role_two.trace.read(user_id="synthetic-user",event_id=response["data"]["event_id"])
                evidence=next(e["data"] for e in trace["entries"] if e["key"]=="model")
                self.assertEqual([x["status"] for x in evidence["attempts"]],["rejected","accepted"])
                self.assertEqual(evidence["attempts"][-1]["returned_model"],"model-returned")
                self.assertEqual(evidence["attempts"][-1]["usage"]["prompt_tokens"],123)
                self.assertNotIn("synthetic-key",json.dumps(trace))
                self.assertEqual(seen,[("/v1/chat/completions","model-primary",True),("/v1/chat/completions","model-fallback",True)])
        finally:
            server.shutdown();server.server_close();thread.join(timeout=5)
