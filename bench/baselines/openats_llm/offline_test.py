"""Offline end-to-end test of the openats_llm adapter. No LLM API is called.

    uv run python bench/baselines/openats_llm/offline_test.py

1. Without RESUME_PARSER_BASE_URL / RESUME_PARSER_API_KEY / GROQ_API_KEY the adapter is
   unavailable and bench.run skips it.
2. RESUME_PARSER_BASE_URL points at a local stub of the OpenAI chat-completions API
   (127.0.0.1 is "your own server" to upstream, so no key is needed). For a TXT, a DOCX
   and a PDF resume, adapter.parse() runs the whole path: Python adapter -> Node runner
   -> upstream extractText() (worker thread) -> sanitizeResumeText() ->
   completeResumeJson() -> stub -> validateParsedResume() -> mapping. The stub checks
   the request (upstream's prompt, the resume between markers, strict json_schema
   response_format with upstream's schema, max_tokens, reasoning_effort) and answers
   with a schema-valid profile that also carries an invented email and phone number,
   which upstream's validator must drop, and a "Jan 2017" date it must normalize.
3. A 401 is reported as provider_auth; a 400 refusing json_schema makes upstream retry
   with json_object (and the JSON-only prompt), whose fenced answer it still parses.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import sys
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

RESUME = [
    "Jane Doe",
    "San Francisco, CA | jane.doe@example.com | +1 (415) 555-0134",
    "linkedin.com/in/janedoe | github.com/janedoe",
    "Summary",
    "Backend engineer with eight years of experience building payment systems.",
    "Experience",
    "Senior Software Engineer, Stripe, Remote, Mar 2021 - Present",
    "- Led the migration of the ledger service to Go.",
    "Software Engineer, Square, San Francisco, CA, Jan 2017 - Feb 2021",
    "Education",
    "University of Michigan, B.S. in Computer Science, 2013 - 2017",
    "Skills",
    "Python, Go, PostgreSQL, Kubernetes",
]

# What a model would answer (schema-valid). Two values are NOT in the resume and must be
# dropped by upstream's validator; "Jan 2017" must be normalized to 2017-01.
ANSWER = {
    "name": "Jane Doe",
    "headline": "Senior Software Engineer",
    "location": "San Francisco, CA",
    "summary": "Backend engineer with eight years of experience building payment systems.",
    "emails": ["jane.doe@example.com", "recruiter@invented.example"],
    "phones": ["+1 (415) 555-0134", "+1 (212) 555-0199"],
    "links": ["linkedin.com/in/janedoe", "https://github.com/janedoe"],
    "skills": ["Python", "Go", "PostgreSQL", "Kubernetes"],
    "experience": [
        {
            "title": "Senior Software Engineer",
            "company": "Stripe",
            "location": "Remote",
            "start": "2021-03",
            "end": "present",
        },
        {
            "title": "Software Engineer",
            "company": "Square",
            "location": "San Francisco, CA",
            "start": "Jan 2017",
            "end": "2021-02",
        },
    ],
    "education": [
        {
            "school": "University of Michigan",
            "degree": "B.S.",
            "field": "Computer Science",
            "start": "2013",
            "end": "2017",
        },
    ],
}


class Stub(BaseHTTPRequestHandler):
    requests: ClassVar[list] = []
    script: ClassVar[list] = []  # queued (status, body) answers; default: 200 with ANSWER

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
        Stub.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
        if Stub.script:
            status, payload = Stub.script.pop(0)
        else:
            status, payload = 200, ANSWER
        if status == 200:
            content = payload if isinstance(payload, str) else json.dumps(payload)
            payload = {
                "id": "chatcmpl-offline", "object": "chat.completion", "model": body.get("model"),
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 900, "completion_tokens": 300, "total_tokens": 1200},
            }  # fmt: skip
        out = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def tiny_pdf(lines: list[str]) -> bytes:
    """A minimal valid one-page PDF (Helvetica, ASCII)."""

    def esc(t: str) -> str:
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    stream = "\n".join(
        f"BT /F1 10 Tf 1 0 0 1 50 {780 - 16 * i} Tm ({esc(t)}) Tj ET" for i, t in enumerate(lines)
    )
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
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


def tiny_docx(lines: list[str]) -> bytes:
    """A minimal valid .docx: one paragraph per line."""
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    paras = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{escape(t)}</w:t></w:r></w:p>' for t in lines
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
                   'officedocument.wordprocessingml.document.main+xml"/></Types>')  # fmt: skip
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                   'relationships/officeDocument" Target="word/document.xml"/></Relationships>')  # fmt: skip
        z.writestr("word/document.xml",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   f'<w:document xmlns:w="{w}"><w:body>{paras}</w:body></w:document>')  # fmt: skip
    return buf.getvalue()


def check_request(req: dict, fmt: str) -> None:
    body = req["body"]
    assert req["path"] == "/v1/chat/completions", req["path"]
    assert "authorization" not in {k.lower() for k in req["headers"]}, (
        "no key is sent to a local server"
    )
    assert body["model"] == "openai/gpt-oss-20b"
    system, user = body["messages"]
    assert system["role"] == "system" and user["role"] == "user"
    assert system["content"].startswith(
        "You extract facts from one resume into JSON matching the schema."
    )
    assert (
        "Only use facts the resume states; use null or [] when missing; never guess."
        in system["content"]
    )
    assert user["content"].startswith("<<<RESUME_") and "<<<END_RESUME_" in user["content"]
    assert "jane.doe@example.com" in user["content"] and "Kubernetes" in user["content"], fmt
    rf = body["response_format"]
    assert (
        rf["type"] == "json_schema"
        and rf["json_schema"]["name"] == "resume"
        and rf["json_schema"]["strict"] is True
    )
    schema = rf["json_schema"]["schema"]
    assert schema["required"] == [
        "name",
        "headline",
        "location",
        "summary",
        "emails",
        "phones",
        "links",
        "skills",
        "experience",
        "education",
    ]
    assert schema["properties"]["education"]["items"]["required"] == [
        "school",
        "degree",
        "field",
        "start",
        "end",
    ]
    assert body["max_tokens"] == 3000 and body["stream"] is False
    assert body["reasoning_effort"] == "low" and "temperature" not in body  # gpt-oss rules
    assert (
        "include_reasoning" not in body and "provider" not in body
    )  # generic profile, not Groq/OpenRouter


def check_record(rec: dict) -> None:
    from bench.evaluate import coerce_record

    fixed, problems = coerce_record(rec)
    assert problems == 0 and fixed == rec, (problems, rec)
    assert rec["name"] == "Jane Doe" and rec["location"] == "San Francisco, CA"
    assert rec["email"] == "jane.doe@example.com" and rec["phone"] == "+1 (415) 555-0134"
    assert rec["linkedin"] == "linkedin.com/in/janedoe" and rec["github"] == "github.com/janedoe"
    assert rec["website"] is None
    assert rec["summary"].startswith("Backend engineer")
    assert rec["skills"] == ["Python", "Go", "PostgreSQL", "Kubernetes"]
    assert [
        (e["title"], e["company"], e["location"], e["start"], e["end"]) for e in rec["experience"]
    ] == [
        ("Senior Software Engineer", "Stripe", "Remote", "2021-03", "present"),
        ("Software Engineer", "Square", "San Francisco, CA", "2017-01", "2021-02"),
    ], rec["experience"]
    assert rec["education"] == [{
        "institution": "University of Michigan", "degree": "B.S.", "degree_level": "bachelor",
        "field": "Computer Science", "start": "2013", "end": "2017", "gpa": None,
    }], rec["education"]  # fmt: skip
    assert rec["certifications"] == rec["languages"] == rec["projects"] == []


def main() -> int:
    for k in (
        "RESUME_PARSER_BASE_URL",
        "RESUME_PARSER_API_KEY",
        "GROQ_API_KEY",
        "RESUME_PARSER",
        "RESUME_PARSER_MODEL",
        "RESUME_PARSER_TIMEOUT_MS",
        "RESUME_PARSER_MAX_CHARS",
    ):
        # Set but empty (upstream treats an empty variable as unset): importing
        # bench.adapters loads bench/.env only for variables that are not set, so a
        # real key or endpoint there stays out.
        os.environ[k] = ""

    from bench import run as bench_run

    adapter = importlib.import_module("bench.adapters.openats_llm")

    # 1. Off without an endpoint or key, and the runner skips it.
    assert adapter.available() is False, "available() must be False with no endpoint/key set"
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert bench_run.load_adapter("openats_llm") is None
    assert "not available" in err.getvalue(), err.getvalue()
    print(
        "ok: no RESUME_PARSER_BASE_URL / RESUME_PARSER_API_KEY / GROQ_API_KEY -> available() False, bench.run skips it"
    )

    server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ["RESUME_PARSER_BASE_URL"] = f"http://127.0.0.1:{server.server_address[1]}/v1"
    os.environ["RESUME_PARSER_MODEL"] = "openai/gpt-oss-20b"  # upstream's default, named explicitly
    try:
        cfg = adapter.describe()
        assert (
            cfg["state"] == "on"
            and cfg["providerLabel"] == "Your own server"
            and cfg["thirdParty"] is False
        ), cfg
        assert adapter.available() is True, "runner not built? run setup.sh"
        print(
            f"ok: upstream config with the local stub: {cfg['state']}, {cfg['providerLabel']}, {cfg['model']}"
        )

        # 2. TXT, DOCX and PDF through the whole pipeline.
        with tempfile.TemporaryDirectory() as tmp:
            files = {
                "txt": ("\n".join(RESUME) + "\n").encode(),
                "docx": tiny_docx(RESUME),
                "pdf": tiny_pdf(RESUME),
            }
            for fmt, data in files.items():
                path = Path(tmp) / f"resume.{fmt}"
                path.write_bytes(data)
                Stub.requests.clear()
                native = adapter.run_native(path)
                assert native["format"] == fmt and native["textStatus"] == "OK", native
                assert (
                    len(Stub.requests) == 1
                    and native["calls"] == 1
                    and native["mode"] == "json_schema"
                )
                check_request(Stub.requests[0], fmt)
                profile = native["profile"]
                assert profile["emails"] == ["jane.doe@example.com"], profile[
                    "emails"
                ]  # invented one dropped
                assert profile["phones"] == ["+1 (415) 555-0134"], profile[
                    "phones"
                ]  # invented one dropped
                check_record(adapter.to_record(profile))
                print(
                    f"ok: {fmt}: request checked; validator dropped the invented email and phone; record mapped"
                )

            pdf = Path(tmp) / "resume.pdf"
            # 3a. Provider errors carry upstream's code.
            Stub.script = [
                (
                    401,
                    {
                        "error": {
                            "message": "Invalid API Key",
                            "type": "invalid_request_error",
                            "code": "invalid_api_key",
                        }
                    },
                )
            ]
            try:
                adapter.parse(pdf)
            except RuntimeError as exc:
                assert "provider_auth" in str(exc), exc
                print("ok: HTTP 401 -> provider_auth")
            else:
                raise AssertionError("a 401 must fail")

            # 3b. json_schema refused -> upstream falls back to json_object + the JSON-only prompt.
            Stub.requests.clear()
            Stub.script = [
                (
                    400,
                    {
                        "error": {
                            "message": "response_format json_schema is not supported by this model",
                            "type": "invalid_request_error",
                        }
                    },
                ),
                (200, "Here is the JSON:\n```json\n" + json.dumps(ANSWER) + "\n```"),
            ]
            native = adapter.run_native(pdf)
            assert native["calls"] == 2 and native["mode"] == "json_object", native
            second = Stub.requests[1]["body"]
            assert second["response_format"] == {"type": "json_object"}
            assert (
                "Reply with one JSON object only, matching this JSON schema:"
                in second["messages"][0]["content"]
            )
            check_record(adapter.to_record(native["profile"]))
            print(
                "ok: 400 on json_schema -> retried with json_object and the JSON-only prompt; fenced answer parsed"
            )
    finally:
        server.shutdown()
        if adapter._worker is not None:
            adapter._worker.close()
    print("all offline checks passed (no request left this machine)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
