"""Offline end-to-end test of the openats_gemini adapter. Never contacts Google.

    uv run python bench/baselines/openats_gemini/offline_test.py

1. Without GEMINI_API_KEY the adapter is unavailable and bench.run skips it.
2. With a fake key and GOOGLE_GEMINI_BASE_URL pointed at a local stub of the Gemini
   REST API, adapter.parse() runs the whole path: Python adapter -> Node runner ->
   upstream ParsedCvWithGemini() -> real @google/genai SDK -> stub. The stub answers
   with test/gemini-response.json (hand-written, in upstream's ParsedCv shape), wrapped
   in a ```json fence the way Gemini often answers. The test checks the request
   (upstream's prompt + the PDF inline) and the mapped record.
3. An answer that says "not a CV" is rejected the way runAnalysis() rejects it.
"""

from __future__ import annotations

import base64
import contextlib
import importlib
import io
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

FIXTURE = json.loads((HERE / "test" / "gemini-response.json").read_text())


class Stub(BaseHTTPRequestHandler):
    answer: ClassVar[dict] = FIXTURE
    requests: ClassVar[list] = []

    def log_message(self, *args):  # quiet
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        Stub.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
        text = "```json\n" + json.dumps(Stub.answer, indent=2) + "\n```"
        out = json.dumps(
            {
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"text": text}]},
                        "finishReason": "STOP",
                        "index": 0,
                    }
                ],
                "modelVersion": "gemini-3-flash-preview",
            }
        ).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def tiny_pdf(lines: list[str]) -> bytes:
    """A minimal valid one-page PDF (Helvetica), like OpenATS's tests/helpers/pdf.ts."""
    stream = "\n".join(
        f"BT /F1 10 Tf 1 0 0 1 50 {780 - 16 * i} Tm ({t.replace('(', '[').replace(')', ']')}) Tj ET"
        for i, t in enumerate(lines)
    )
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            "/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"
        ),
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
    ]
    out, offsets = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


def main() -> int:
    # Nothing may route the SDK to Google: no real key, no Vertex AI settings.
    for k in list(os.environ):
        if k.startswith(
            ("GOOGLE_GENAI", "GOOGLE_CLOUD", "GOOGLE_VERTEX", "GOOGLE_APPLICATION", "GOOGLE_GEMINI")
        ):
            del os.environ[k]
    # Set but empty (upstream trims it to nothing): importing bench.adapters loads
    # bench/.env only for variables that are not set, so a real key there stays out.
    os.environ["GEMINI_API_KEY"] = ""

    from bench import run as bench_run
    from bench.evaluate import coerce_record

    adapter = importlib.import_module("bench.adapters.openats_gemini")

    # 1. Off without a key, and the runner skips it.
    assert adapter.available() is False, "available() must be False without GEMINI_API_KEY"
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert bench_run.load_adapter("openats_gemini") is None
    assert "not available" in err.getvalue(), err.getvalue()
    print("ok: no GEMINI_API_KEY -> available() False, bench.run skips it")

    # 2. Full path against the local stub.
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    os.environ["GEMINI_API_KEY"] = "offline-test-not-a-key"
    os.environ["GOOGLE_GEMINI_BASE_URL"] = base
    os.environ["GOOGLE_VERTEX_BASE_URL"] = base
    try:
        assert adapter.available() is True, "runner not built? run setup.sh"
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "resume.pdf"
            data = tiny_pdf(["Jane Doe", "Skills", "Python, Go, PostgreSQL, Kubernetes"])
            pdf.write_bytes(data)

            rec = adapter.parse(pdf)
            assert len(Stub.requests) == 1, Stub.requests
            req = Stub.requests[0]
            assert (
                req["path"].split("?")[0] == "/v1beta/models/gemini-3-flash-preview:generateContent"
            ), req["path"]
            assert req["headers"].get("x-goog-api-key") == "offline-test-not-a-key"
            parts = json.loads(req["body"])["contents"][0]["parts"]
            assert parts[0]["text"].startswith(
                "You are a strict CV/resume parser and document classifier."
            )
            assert "listedSkills:" in parts[0]["text"] and "jobLevel:" in parts[0]["text"]
            assert parts[1]["inlineData"] == {
                "mimeType": "application/pdf",
                "data": base64.b64encode(data).decode(),
            }
            print(
                f"ok: POST {req['path'].split('?')[0]} with upstream's prompt "
                f"({len(parts[0]['text'])} chars) and the PDF inline"
            )

            fixed, problems = coerce_record(rec)
            assert problems == 0 and fixed == rec, (problems, rec)
            assert rec["skills"] == ["Python", "Go", "PostgreSQL", "Kubernetes"], rec["skills"]
            assert rec["certifications"] == ["AWS Certified Solutions Architect - Associate"]
            assert all(
                rec[k] is None
                for k in (
                    "name",
                    "email",
                    "phone",
                    "location",
                    "linkedin",
                    "github",
                    "website",
                    "summary",
                )
            )
            assert (
                rec["experience"] == rec["education"] == rec["languages"] == rec["projects"] == []
            )
            print(
                f"ok: mapped record skills={rec['skills']} certifications={rec['certifications']}"
            )

            # 3. "Not a CV": rejected like runAnalysis() does.
            Stub.answer = {
                **FIXTURE,
                "documentType": "lab_sheet",
                "isCvOrResume": False,
                "confidence": 0.9,
                "listedSkills": [],
                "certifications": [],
            }
            try:
                adapter.parse(pdf)
            except RuntimeError as exc:
                assert "doesn't look like a CV/resume (type: lab_sheet" in str(exc), exc
                print("ok: isCvOrResume=false -> rejected as in runAnalysis()")
            else:
                raise AssertionError("a non-CV answer must be rejected")
    finally:
        server.shutdown()
        if adapter._worker is not None:
            adapter._worker.close()
    print("all offline checks passed (no request left this machine)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
