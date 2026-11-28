"""Runs Resume Matcher's resume ingestion (https://github.com/srbhr/resume-matcher) on files.

Must run with the isolated Python 3.14 venv built by setup.sh:

    .venv/bin/python runner.py a.pdf            # one JSON object
    .venv/bin/python runner.py a.pdf b.docx     # JSONL
    .venv/bin/python runner.py --serve          # used by bench/adapters/resume_matcher.py
    .venv/bin/python runner.py --selftest a.pdf # offline check used by setup.sh (no LLM call)

What runs is upstream's own code from vendor/resume-matcher/apps/backend, unmodified: the
body of `POST /resumes/upload` (apps/backend/app/routers/resumes.py, upload_resume) minus
the database writes, i.e.

    async with operation_budget(settings.request_timeout_seconds):   # AIOperationRoute
        markdown = await parse_document(content, filename)           # MarkItDown
        require_source_size(markdown)
        processed = await parse_resume_to_json(markdown)             # LiteLLM + prompt + schema

`parse_resume_to_json` is upstream's complete LLM step: PARSE_RESUME_PROMPT with
RESUME_SCHEMA_EXAMPLE, `complete_json` (LiteLLM Router, retries, JSON extraction),
`restore_dates_from_markdown`, `restore_skills_from_markdown` and ResumeData validation.

LLM configuration goes through upstream's own settings (pydantic-settings env vars). This
runner fills them from the benchmark's variables before importing upstream code:

    LLM_PROVIDER  <- RESUME_MATCHER_PROVIDER  (default "groq": upstream's Groq provider,
                                               LiteLLM "groq/<model>", Groq's OpenAI-compatible API)
    LLM_MODEL     <- RESUME_MATCHER_MODEL     (default "openai/gpt-oss-20b")
    LLM_API_BASE  <- RESUME_MATCHER_BASE_URL  (default "https://api.groq.com/openai/v1")
    LLM_API_KEY   <- RESUME_MATCHER_API_KEY, else GROQ_API_KEY
    REASONING_EFFORT, DATABASE_URL, ... are removed: upstream's defaults apply.

Stubs (the complete list):
  * `app.database` is replaced by an in-memory key store before anything imports it. In the
    app, `get_llm_config()` -> `load_config_file()` -> `get_api_keys_from_config()` lazily
    imports `app.database.db` (SQLAlchemy + SQLite in data_dir) only to read the encrypted
    API keys saved in Settings. The stub returns no keys, except for providers upstream
    never reads LLM_API_KEY for (openai_compatible, ollama: `_PROVIDERS_WITHOUT_ENV_KEY_FALLBACK`
    in app/llm.py): there it holds the key encrypted with upstream's own `app.crypto`,
    exactly as if it had been saved in Settings. Nothing else of the DB is reachable on
    this code path.
  * DATA_DIR points at a fresh temporary directory (removed at exit), so no config.json
    from a previous app run is read and upstream's Fernet secret, if created, is throwaway.

Each reply is {"ok": true, "result": {"resume": <upstream ResumeData dict, verbatim>,
"markdown": <MarkItDown output>, "llm_calls": [...], "seconds": {...}}} or
{"ok": false, "error": "...", "transient": bool, "status": int|null, "retry_after": float|null}.
Errors are redacted with upstream's `redact_credentials` and the literal key is masked.
"""

import asyncio
import contextlib
import json
import logging
import os
import shutil
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE / "vendor" / "resume-matcher" / "apps" / "backend"

# Upload limits of POST /resumes/upload (app/routers/resumes.py). That module can't be
# imported without the database, so its two checks are restated here.
ALLOWED_SUFFIXES = {".pdf", ".docx"}  # ALLOWED_TYPES / DOCUMENT_TYPES_BY_EXTENSION
MAX_FILE_SIZE = 4 * 1024 * 1024  # MAX_FILE_SIZE

# Providers upstream never reads LLM_API_KEY for (app/llm.py, _PROVIDERS_WITHOUT_ENV_KEY_FALLBACK);
# their key is only ever read from the Settings key store.
_KEY_STORE_ONLY = {"openai_compatible", "ollama"}

DEFAULT_PROVIDER = "groq"
DEFAULT_MODEL = "openai/gpt-oss-20b"
DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"

# Upstream settings that would otherwise leak in from the caller's shell.
for _var in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_BASE", "LLM_API_KEY", "REASONING_EFFORT",
             "DATABASE_URL", "DATABASE_SCHEMA", "DATA_DIR", "IN_CONTAINER",
             "REQUEST_TIMEOUT_SECONDS", "LITELLM_LOCAL_MODEL_COST_MAP"):
    os.environ.pop(_var, None)
_PROVIDER = (os.environ.get("RESUME_MATCHER_PROVIDER") or DEFAULT_PROVIDER).strip().lower()
_API_KEY = (os.environ.get("RESUME_MATCHER_API_KEY") or os.environ.get("GROQ_API_KEY") or "").strip()
for _var in ("RESUME_MATCHER_API_KEY", "GROQ_API_KEY"):  # keep the key in one place only
    os.environ.pop(_var, None)
os.environ["LLM_PROVIDER"] = _PROVIDER
os.environ["LLM_MODEL"] = os.environ.get("RESUME_MATCHER_MODEL") or DEFAULT_MODEL
os.environ["LLM_API_BASE"] = os.environ.get("RESUME_MATCHER_BASE_URL") or DEFAULT_BASE_URL
if _API_KEY and _PROVIDER not in _KEY_STORE_ONLY:
    os.environ["LLM_API_KEY"] = _API_KEY
_DATA_DIR = tempfile.mkdtemp(prefix="resume-matcher-data-")
os.environ["DATA_DIR"] = _DATA_DIR
os.environ.setdefault("LOG_LLM", "WARNING")

# Keep stdout for JSON only: LiteLLM prints help banners on errors with print().
_JSON_OUT = sys.stdout
sys.stdout = sys.stderr
# pdfminer logs a warning per glyph for some fonts ("Could not get FontBBox ..."). Log
# level only; extraction is unaffected.
logging.getLogger("pdfminer").setLevel(logging.ERROR)


class _KeyStore:
    """Stand-in for app.database.db: only the API-key table is reachable from the parser."""

    def __init__(self):
        self.ciphertexts: dict[str, str] = {}

    def get_api_key_ciphertexts(self) -> dict[str, str]:
        return dict(self.ciphertexts)

    def __getattr__(self, name):
        raise RuntimeError(f"app.database.db.{name} is not available in the benchmark runner")


_db_stub = types.ModuleType("app.database")
_db_stub.__doc__ = "Benchmark stub: in-memory API-key store (see runner.py)."
_db_stub.db = _KeyStore()


class DatabaseBusyError(RuntimeError):
    pass


_db_stub.DatabaseBusyError = DatabaseBusyError

sys.path.insert(0, str(BACKEND))
sys.modules["app.database"] = _db_stub

import app  # noqa: F401  (side effects: LITELLM_LOCAL_MODEL_COST_MAP=True, log redaction)
from app import llm
from app.ai_budget import operation_budget
from app.ai_limits import require_source_size
from app.config import settings
from app.redaction import redact_credentials
from app.services.parser import parse_document, parse_resume_to_json

if settings.llm_provider in _KEY_STORE_ONLY and _API_KEY:
    from app.crypto import encrypt

    _db_stub.db.ciphertexts[llm._PROVIDER_KEY_MAP.get(settings.llm_provider, settings.llm_provider)] = (
        encrypt(_API_KEY)
    )


@contextlib.contextmanager
def _cleanup_data_dir():
    try:
        yield
    finally:
        shutil.rmtree(_DATA_DIR, ignore_errors=True)


# ----------------------------------------------------------------------------- usage capture

_calls: list[dict] = []


def _install_usage_logger() -> None:
    """Record per-call token usage and status (observability only; no behaviour change)."""
    try:
        litellm = llm._litellm()
        from litellm.integrations.custom_logger import CustomLogger
    except Exception:  # noqa: BLE001
        return

    def usage_of(response):
        usage = getattr(response, "usage", None)
        if usage is None:
            return {}
        out = {}
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            v = getattr(usage, k, None)
            if isinstance(v, int):
                out[k] = v
        details = getattr(usage, "completion_tokens_details", None)
        reasoning = getattr(details, "reasoning_tokens", None) if details else None
        if isinstance(reasoning, int):
            out["reasoning_tokens"] = reasoning
        return out

    class _Usage(CustomLogger):
        async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
            with contextlib.suppress(Exception):
                params = kwargs.get("optional_params") or {}
                _calls.append({
                    "ok": True,
                    "model": kwargs.get("model"),
                    "seconds": (end_time - start_time).total_seconds(),
                    "temperature": params.get("temperature"),
                    "response_format": params.get("response_format"),
                    "max_tokens": params.get("max_tokens", params.get("max_completion_tokens")),
                    **usage_of(response_obj),
                })

        async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):
            with contextlib.suppress(Exception):
                exc = kwargs.get("exception")
                _calls.append({
                    "ok": False,
                    "model": kwargs.get("model"),
                    "seconds": (end_time - start_time).total_seconds(),
                    "status": getattr(exc, "status_code", None),
                    "error": type(exc).__name__ if exc is not None else None,
                })

    litellm.callbacks.append(_Usage())


# ----------------------------------------------------------------------------- errors


def _mask(text: str) -> str:
    text = redact_credentials(text or "")
    if _API_KEY and len(_API_KEY) >= 4:
        text = text.replace(_API_KEY, "<redacted>")
    return text


def _header(headers, name):
    if headers is None:
        return None
    try:
        return headers.get(name)
    except Exception:  # noqa: BLE001
        return None


def _retry_after(exc) -> float | None:
    for headers in (
        getattr(exc, "litellm_response_headers", None),
        getattr(getattr(exc, "response", None), "headers", None),
    ):
        ms = _header(headers, "retry-after-ms")
        if ms:
            try:
                return float(ms) / 1000.0
            except ValueError:
                pass
        s = _header(headers, "retry-after")
        if s:
            try:
                return float(s)
            except ValueError:
                pass
    return None


def _classify(exc: BaseException) -> dict:
    """transient: worth retrying later (HTTP 429/5xx, connection errors, timeouts)."""
    status, retry_after, transient = None, None, False
    chain, seen = exc, set()
    while chain is not None and id(chain) not in seen:
        seen.add(id(chain))
        code = getattr(chain, "status_code", None)
        if isinstance(code, int) and status is None:
            status = code
            retry_after = _retry_after(chain)
        name = type(chain).__name__
        if name in ("APIConnectionError", "Timeout", "ServiceUnavailableError",
                    "InternalServerError", "RateLimitError", "APITimeoutError") or isinstance(
            chain, TimeoutError
        ):
            transient = True
        chain = chain.__cause__ or chain.__context__
    if status is not None:
        if status == 429 or status >= 500:
            transient = True
        elif 400 <= status < 500 and status != 408:
            transient = False
    msg = f"{type(exc).__name__}: {exc}"
    return {"ok": False, "error": _mask(msg)[:2000], "transient": transient,
            "status": status, "retry_after": retry_after,
            "traceback": _mask(traceback.format_exc(limit=8))[-4000:]}


# ----------------------------------------------------------------------------- ingestion


async def _ingest(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError(f"Invalid file type {suffix!r}. Allowed: PDF, DOCX")  # upload_resume: 400
    content = path.read_bytes()
    if len(content) > MAX_FILE_SIZE:
        raise ValueError("File too large. Maximum size: 4MB")  # upload_resume: 413
    if not content:
        raise ValueError("Empty file")  # upload_resume: 400
    t0 = time.perf_counter()
    async with operation_budget(settings.request_timeout_seconds):
        markdown = await parse_document(content, path.name)
        t1 = time.perf_counter()
        if not markdown or not markdown.strip():
            raise ValueError("Could not extract text from the uploaded file (upstream 422)")
        require_source_size(markdown)
        resume = await parse_resume_to_json(markdown)
    t2 = time.perf_counter()
    return {"resume": resume, "markdown": markdown,
            "seconds": {"convert": round(t1 - t0, 3), "llm": round(t2 - t1, 3)}}


def parse(runner: asyncio.Runner, path: str) -> dict:
    _calls.clear()
    try:
        result = runner.run(_ingest(Path(path)))
    finally:
        # LiteLLM runs success callbacks as background tasks after the call returns; let
        # them finish so the usage of this document's last call is recorded.
        for _ in range(20):
            runner.run(asyncio.sleep(0.005))
            if _calls and _calls[-1].get("ok"):
                break
    result["llm_calls"] = list(_calls)
    return result


def _config_summary() -> dict:
    """Resolved upstream LLM settings for one parse request (no network)."""
    config = llm.get_llm_config()
    model_name = llm.get_model_name(config)
    max_tokens = llm.get_safe_max_tokens(model_name, config=config)
    # complete_json builds the LiteLLM Router before its capability checks, and building it
    # registers the deployment's model, which can change them (it does for
    # openai_compatible). Build it here too (no network) so the summary matches the wire.
    llm.get_router(config)
    json_mode = config.provider != "chatgpt" and (
        llm._supports_json_mode(model_name) or llm._openai_compatible_supports_json_mode(config)
    )
    return {
        "provider": config.provider,
        "model": config.model,
        "litellm_model": model_name,
        "api_base": config.api_base,
        "api_key_configured": bool(config.api_key),
        "reasoning_effort": config.reasoning_effort,
        "max_tokens": max_tokens,
        "json_mode": json_mode,
        "temperature_by_attempt": [
            llm._get_retry_temperature(model_name, a, reasoning_effort=config.reasoning_effort)
            for a in range(4)
        ],
        "timeout_s": llm._calculate_timeout("json", max_tokens, config.provider),
        "request_budget_s": settings.request_timeout_seconds,
    }


def selftest(path: str) -> int:
    """Upstream conversion on one file plus config resolution. Never calls an LLM."""
    content = Path(path).read_bytes()
    markdown = asyncio.run(parse_document(content, Path(path).name))
    lines = [ln for ln in markdown.splitlines() if ln.strip()]
    if not lines:
        print("selftest: FAILED, MarkItDown returned no text", file=sys.stderr)
        return 1
    summary = _config_summary()
    out = {"selftest": "ok", "converted_chars": len(markdown), "first_line": lines[0][:80],
           "config": summary}
    _JSON_OUT.write(json.dumps(out, indent=2) + "\n")
    _JSON_OUT.flush()
    return 0


def main(argv: list[str]) -> int:
    with _cleanup_data_dir():
        if argv[:1] == ["--selftest"]:
            return selftest(argv[1])
        if argv[:1] == ["--config"]:
            _JSON_OUT.write(json.dumps(_config_summary(), indent=2) + "\n")
            return 0
        _install_usage_logger()
        with asyncio.Runner() as runner:
            if argv[:1] == ["--serve"]:
                for line in sys.stdin:
                    path = line.strip()
                    if not path:
                        continue
                    try:
                        reply = {"ok": True, "result": parse(runner, path)}
                    except Exception as exc:  # noqa: BLE001 - report every failure, keep serving
                        reply = _classify(exc)
                    _JSON_OUT.write(json.dumps(reply, ensure_ascii=False) + "\n")
                    _JSON_OUT.flush()
                return 0
            if not argv or argv[0] in ("-h", "--help"):
                print("usage: runner.py <file.pdf|file.docx> [...] | --serve | --selftest <file> | --config",
                      file=sys.stderr)
                return 0 if argv else 2
            failed = 0
            for path in argv:
                try:
                    out = parse(runner, path)
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    out = {"path": path, **_classify(exc)}
                _JSON_OUT.write(json.dumps(out, ensure_ascii=False,
                                           indent=2 if len(argv) == 1 else None) + "\n")
                _JSON_OUT.flush()
            return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
