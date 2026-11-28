"""Runs Horilla's resume parser (https://github.com/horilla-opensource/horilla) and prints JSON.

Must run with the isolated venv built by setup.sh, which also generates
vendor/horilla_resume.py (Horilla's own functions, extracted verbatim):

    bench/baselines/horilla/.venv/bin/python runner.py a.pdf          # one JSON object
    bench/baselines/horilla/.venv/bin/python runner.py a.pdf b.pdf    # JSONL
    bench/baselines/horilla/.venv/bin/python runner.py --serve        # used by the adapter

Each result is the dict returned by Horilla's `extract_info(pdf)`, verbatim: full_name,
address, country, state, phone_number, dob, email_id, zip, portfolio (all strings, "" when
not found). That dict is exactly what the `resume_completion` view returns as JSON. In
--serve mode, one path per stdin line in, one line out: {"ok": true, "result": {...}} or
{"ok": false, "error": "..."}.
"""

import contextlib
import json
import os
import sys
import traceback
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendor"))
warnings.filterwarnings("ignore")

# Importing runs Horilla's module-level `_resume_nlp = spacy.load("en_core_web_sm")`,
# once per process, as in a Horilla worker.
with contextlib.redirect_stdout(sys.stderr):
    import horilla_resume


class UploadedPDF:
    """Stand-in for the Django UploadedFile that `resume_completion` passes in
    (`request.FILES.get("resume")`).

    `extract_info` uses only two things on it: truthiness (`if not pdf`; Django's
    `File.__bool__` is `bool(self.name)`), and `.read()`, which returns the whole upload
    as bytes and is called once, in `extract_text_with_font_info`.
    """

    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)

    def __bool__(self):
        return bool(self.name)

    def read(self):
        with open(self.path, "rb") as fh:
            return fh.read()


def parse(path):
    with contextlib.redirect_stdout(sys.stderr):
        return horilla_resume.extract_info(UploadedPDF(path))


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
        sys.stderr.write("usage: runner.py <file.pdf> [...] | runner.py --serve\n")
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
