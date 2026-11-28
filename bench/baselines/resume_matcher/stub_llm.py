"""Offline stand-in for an OpenAI-compatible chat-completions endpoint (stdlib only).

Lets the whole Resume Matcher path (adapter -> runner -> upstream parser -> LiteLLM ->
HTTP -> upstream JSON handling -> mapping) run without an API key or network access:

    uv run python bench/baselines/resume_matcher/stub_llm.py --port 8765 \
        --manifest bench/corpus/manifest.jsonl --log /tmp/stub_requests.jsonl &
    RESUME_MATCHER_API_KEY=offline-dummy RESUME_MATCHER_BASE_URL=http://127.0.0.1:8765/v1 \
        uv run python -m bench.run --corpus bench/corpus --parsers resume_matcher --limit 3 ...

For each POST .../chat/completions it finds the corpus document whose gold email (or
name) appears in the prompt and answers with that gold record rewritten in Resume
Matcher's ResumeData shape, the way a good model would (dates as "Mar 2021 - Present",
"B.S. in Computer Science", "English (Native)"...). It is a test double for the plumbing
and the mapping, not a model: scores against gold are expected to be near-perfect.

--fail-first N answers the first N requests with HTTP 429 + Retry-After: 1, to exercise
LiteLLM's and the adapter's retry paths. --log records each request's model, sampling
parameters and sizes (never headers, so never the key).
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _date(d):
    if not d:
        return ""
    if d == "present":
        return "Present"
    if len(d) == 7:
        return f"{_MONTHS[int(d[5:7]) - 1]} {d[:4]}"
    return d


def _years(start, end):
    a, b = _date(start), _date(end)
    return f"{a} - {b}" if a and b else (a or b)


def to_resume_data(g: dict) -> dict:
    """Gold record -> upstream ResumeData JSON (app/prompts/templates.py RESUME_SCHEMA_EXAMPLE)."""
    return {
        "personalInfo": {
            "name": g.get("name") or "", "title": "", "email": g.get("email") or "",
            "phone": g.get("phone") or "", "location": g.get("location") or "",
            "website": g.get("website"), "linkedin": g.get("linkedin"), "github": g.get("github"),
        },
        "summary": g.get("summary") or "",
        "workExperience": [
            {"id": i, "title": e.get("title") or "", "company": e.get("company") or "",
             "location": e.get("location"), "years": _years(e.get("start"), e.get("end")),
             "description": e.get("bullets") or [],
             "descriptionStyles": ["bullet"] * len(e.get("bullets") or [])}
            for i, e in enumerate(g.get("experience") or [], 1)
        ],
        "education": [
            {"id": i, "institution": e.get("institution") or "",
             "degree": " in ".join(x for x in (e.get("degree"), e.get("field")) if x),
             "years": _years(e.get("start"), e.get("end")),
             "description": f"GPA: {e['gpa']}" if e.get("gpa") else None}
            for i, e in enumerate(g.get("education") or [], 1)
        ],
        "personalProjects": [
            {"id": i, "name": p, "role": "", "years": "", "description": [], "descriptionStyles": []}
            for i, p in enumerate(g.get("projects") or [], 1)
        ],
        "additional": {
            "technicalSkills": g.get("skills") or [],
            "languages": [f"{lang} (Professional)" for lang in g.get("languages") or []],
            "certificationsTraining": g.get("certifications") or [],
            "awards": [],
        },
        "customSections": {},
    }


class Stub:
    def __init__(self, manifest: Path | None, fail_first: int, log: Path | None, fenced: bool):
        self.golds = []
        if manifest:
            for line in manifest.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self.golds.append(row["gold"])
        self.fail_left = fail_first
        self.log = log
        self.fenced = fenced
        self.lock = threading.Lock()
        self.n = 0

    def find(self, prompt: str) -> dict | None:
        resume = prompt.split("Resume to parse:", 1)[-1]
        low = resume.lower()
        for key in ("email", "name"):
            for g in self.golds:
                v = (g.get(key) or "").lower()
                if v and v in low:
                    return g
        return None

    def answer(self, body: dict) -> tuple[int, dict, dict]:
        with self.lock:
            self.n += 1
            n = self.n
            fail = self.fail_left > 0
            if fail:
                self.fail_left -= 1
        messages = body.get("messages") or []
        prompt = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "user")
        gold = self.find(prompt)
        if self.log:
            entry = {
                "n": n, "model": body.get("model"), "temperature": body.get("temperature"),
                "seed": body.get("seed"), "response_format": body.get("response_format"),
                "max_tokens": body.get("max_tokens"), "max_completion_tokens": body.get("max_completion_tokens"),
                "reasoning_effort": body.get("reasoning_effort"), "roles": [m.get("role") for m in messages],
                "prompt_chars": len(prompt), "matched": (gold or {}).get("email"), "status": 429 if fail else 200,
            }
            with self.lock, self.log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
        if fail:
            return 429, {"retry-after": "1"}, {"error": {"message": "Rate limit reached (stub)",
                                                         "type": "tokens", "code": "rate_limit_exceeded"}}
        data = to_resume_data(gold) if gold else {"personalInfo": {"name": "Unknown"}}
        content = json.dumps(data, ensure_ascii=False)
        if self.fenced:
            content = f"```json\n{content}\n```"
        # Shaped like a Groq response: LiteLLM's Groq transformer reads `service_tier`.
        return 200, {}, {
            "id": f"chatcmpl-stub-{n}", "object": "chat.completion", "created": int(time.time()),
            "model": body.get("model"), "service_tier": "on_demand",
            "system_fingerprint": "fp_stub", "x_groq": {"id": f"req_stub_{n}"},
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": len(prompt) // 4, "completion_tokens": len(content) // 4,
                      "total_tokens": (len(prompt) + len(content)) // 4},
        }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--manifest", type=Path, default=None)
    ap.add_argument("--fail-first", type=int, default=0)
    ap.add_argument("--log", type=Path, default=None)
    ap.add_argument("--fenced", action="store_true", help="wrap the JSON in a ```json fence")
    args = ap.parse_args(argv)
    stub = Stub(args.manifest, args.fail_first, args.log, args.fenced)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):  # quiet; and never print headers
            pass

        def _send(self, code, headers, payload):
            raw = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            if not self.path.rstrip("/").endswith("/chat/completions"):
                return self._send(404, {}, {"error": {"message": f"no route {self.path}"}})
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if body.get("stream"):
                return self._send(400, {}, {"error": {"message": "stream not supported by stub"}})
            self._send(*stub.answer(body))

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"stub listening on http://127.0.0.1:{args.port}/v1", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
