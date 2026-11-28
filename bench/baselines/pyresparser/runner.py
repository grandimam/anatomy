"""Runs pyresparser (https://github.com/OmkarPathak/pyresparser) and prints JSON.

Must run with the isolated Python 3.8 venv built by setup.sh:

    bench/baselines/pyresparser/.venv/bin/python runner.py a.pdf          # one JSON object
    bench/baselines/pyresparser/.venv/bin/python runner.py a.pdf b.docx   # JSONL
    bench/baselines/pyresparser/.venv/bin/python runner.py --serve        # used by the adapter

Each result is {"data": <ResumeParser(path).get_extracted_data(), verbatim>,
"text": <the raw text pyresparser extracted>}. The text is returned only so the adapter
can restore document order (pyresparser de-duplicates its NER entities through a
`set`, which scrambles their order). In --serve mode, one path per stdin line in,
one line out: {"ok": true, "result": {...}} or {"ok": false, "error": "..."}.

Python 3.8 compatible on purpose (no 3.10+ syntax).
"""

import contextlib
import json
import sys
import traceback
import warnings

# spaCy warns that pyresparser's bundled NER model was trained with spaCy 2.1 (W031);
# pdfminer and cryptography emit deprecation warnings. None of this is output.
warnings.filterwarnings("ignore")

with contextlib.redirect_stdout(sys.stderr):
    from pyresparser import ResumeParser


def parse(path):
    # Keep stdout clean for JSON even if a library prints.
    with contextlib.redirect_stdout(sys.stderr):
        parser = ResumeParser(path)
        data = parser.get_extracted_data()
        text = getattr(parser, "_ResumeParser__text_raw", "") or ""
    return {"data": data, "text": text}


def _err(exc):
    return f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"


def main(argv):
    out = sys.stdout
    if argv[:1] == ["--serve"]:
        for line in sys.stdin:
            path = line.strip()
            if not path:
                continue
            try:
                reply = {"ok": True, "result": parse(path)}
            except Exception as exc:  # noqa: BLE001 - report every failure, keep serving
                reply = {"ok": False, "error": _err(exc)}
            out.write(json.dumps(reply) + "\n")
            out.flush()
        return 0
    if not argv or argv[0] in ("-h", "--help"):
        sys.stderr.write("usage: runner.py <file.pdf|file.docx> [...] | runner.py --serve\n")
        return 0 if argv else 2
    failed = 0
    for path in argv:
        try:
            result = parse(path)
            out.write(json.dumps(result, indent=2 if len(argv) == 1 else None) + "\n")
        except Exception as exc:  # noqa: BLE001 - report every failure
            failed += 1
            out.write(json.dumps({"path": path, "error": _err(exc)}) + "\n")
        out.flush()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
