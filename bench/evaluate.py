"""Parser-agnostic scoring of predicted resume records against gold records.

Both sides use the record format in bench/SCHEMA.md. See bench/README.md for
the meaning of every metric. Standalone use:

    uv run python -m bench.evaluate --corpus bench/corpus --predictions bench/results/anatomy.predictions.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
from rapidfuzz import fuzz
from scipy.optimize import linear_sum_assignment

FUZZY_THRESHOLD = 90  # rapidfuzz fuzz.ratio on normalized strings
MATCH_MIN_SIM = 0.4  # minimum combined similarity for an entry pairing to count

SCALARS = ["name", "email", "phone", "location", "linkedin", "github", "website"]
SET_FIELDS = ["skills", "certifications", "languages", "projects"]
EXP_TEXT = ["title", "company", "location"]
EDU_TEXT = ["institution", "degree", "field"]
DATE_FIELDS = ["start", "end"]
EXP_SCORED = ["title", "company", "location", "start", "end"]
EDU_SCORED = ["institution", "degree", "degree_level", "field", "end", "gpa"]
GROUPS = ["contact", "experience", "bullets", "education", "skills", "summary", "other_sections"]

EMPTY_RECORD = {
    "name": None, "email": None, "phone": None, "location": None, "linkedin": None, "github": None,
    "website": None, "summary": None, "experience": [], "education": [], "skills": [],
    "certifications": [], "languages": [], "projects": [],
}

# ------------------------------------------------------------------ normalization

_PUNCT = re.compile(r"[^\w\s+#.]", re.UNICODE)


def norm_text(s) -> str:
    """NFKC, lowercase, collapse whitespace, strip punctuation except + # . inside tokens."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).lower()
    s = s.replace("'", "").replace("’", "").replace("‘", "")
    s = _PUNCT.sub(" ", s).replace("_", " ")
    tokens = []
    for tok in s.split():
        # "." survives only between two alphanumerics (node.js, 3.8, b.s)
        tok = re.sub(r"(?<![^\W_])\.|\.(?![^\W_])", "", tok)
        if not any(ch.isalnum() for ch in tok):
            continue  # lone "+", "#", "." are punctuation
        tokens.append(tok)
    return " ".join(tokens)


def norm_email(s) -> str:
    s = (str(s) if s is not None else "").strip().lower()
    return s[7:] if s.startswith("mailto:") else s


def norm_phone(s) -> str:
    """Compare national significant numbers: '+31 (0)6 58402365', '+31 6 58402365'
    and '06 58402365' are the same phone. Drop a parenthesised trunk '(0)' and
    compare the last 9 digits, so international vs national formatting (with or
    without the trunk 0) doesn't count as an error."""
    text = re.sub(r"\(\s*0\s*\)", "", str(s) if s is not None else "")
    digits = re.sub(r"\D", "", text)
    return digits[-9:]


def norm_url(s) -> str:
    s = (str(s) if s is not None else "").strip().lower()
    s = re.sub(r"^[a-z][a-z0-9+.-]*://", "", s)
    s = re.sub(r"^www\.", "", s)
    return s.rstrip("/")


PRESENT_WORDS = {"present", "current", "now", "ongoing", "today", "till date", "to date"}


def norm_date(s) -> str | None:
    if s is None:
        return None
    s = str(s).strip().lower()
    if not s:
        return None
    return "present" if s in PRESENT_WORDS else s


def _num(s) -> float | None:
    m = re.search(r"\d+(?:\.\d+)?", str(s) if s is not None else "")
    return float(m.group()) if m else None


def is_blank(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v)


# ------------------------------------------------------------------ record coercion

def coerce_record(rec) -> tuple[dict, int]:
    """Bring an adapter's output into the schema shape. Returns (record, n_problems)."""
    problems = 0
    if not isinstance(rec, dict):
        return json.loads(json.dumps(EMPTY_RECORD)), 1
    out = {}
    for k in ("name", "email", "phone", "location", "linkedin", "github", "website", "summary"):
        v = rec.get(k)
        if v is not None and not isinstance(v, str):
            problems += 1
            v = " ".join(map(str, v)) if isinstance(v, list) else str(v)
        out[k] = v if not is_blank(v) else None
    for k in SET_FIELDS:
        v = rec.get(k) or []
        if not isinstance(v, list):
            problems += 1
            v = [v]
        out[k] = [str(x) for x in v if not is_blank(x)]
    for k, fields in (("experience", ["title", "company", "location", "start", "end"]),
                      ("education", ["institution", "degree", "degree_level", "field", "start", "end", "gpa"])):
        entries = rec.get(k) or []
        if not isinstance(entries, list):
            problems += 1
            entries = []
        clean = []
        for e in entries:
            if not isinstance(e, dict):
                problems += 1
                continue
            ce = {f: (None if is_blank(e.get(f)) else str(e.get(f))) for f in fields}
            if k == "experience":
                b = e.get("bullets") or []
                ce["bullets"] = [str(x) for x in (b if isinstance(b, list) else [b]) if not is_blank(x)]
            clean.append(ce)
        out[k] = clean
    return out, problems


# ------------------------------------------------------------------ comparisons

def text_match(g, p) -> tuple[bool, bool]:
    """(fuzzy, exact) match of two text values after normalization."""
    a, b = norm_text(g), norm_text(p)
    if not a or not b:
        return False, False
    return fuzz.ratio(a, b) >= FUZZY_THRESHOLD, a == b


def scalar_match(field: str, g, p) -> tuple[bool, bool]:
    if is_blank(p):
        return False, False
    if field == "email":
        ok = norm_email(g) == norm_email(p)
        return ok, ok
    if field == "phone":
        ok = len(norm_phone(g)) > 0 and norm_phone(g) == norm_phone(p)
        return ok, ok
    if field in ("linkedin", "github", "website"):
        ok = norm_url(g) == norm_url(p)
        return ok, ok
    return text_match(g, p)


def date_match(g, p) -> tuple[bool, bool]:
    """(exact, same_year)."""
    a, b = norm_date(g), norm_date(p)
    if a == b:
        return True, True
    if a is None or b is None:
        return False, False
    if a == "present" or b == "present":
        return False, False
    return False, a[:4] == b[:4]


def gpa_match(g, p) -> bool:
    a, b = _num(g), _num(p)
    return a is not None and b is not None and abs(a - b) < 1e-6


def _ratio(a, b) -> float:
    a, b = norm_text(a), norm_text(b)
    if not a or not b:
        return 0.0
    return fuzz.ratio(a, b) / 100.0


def _date_sim(g: dict, p: dict) -> float:
    total = 0.0
    for f in DATE_FIELDS:
        exact, year = date_match(g.get(f), p.get(f))
        total += 1.0 if exact else (0.5 if year else 0.0)
    return total / len(DATE_FIELDS)


def exp_sim(g: dict, p: dict) -> float:
    return 0.4 * _ratio(g.get("title"), p.get("title")) + 0.4 * _ratio(g.get("company"), p.get("company")) \
        + 0.2 * _date_sim(g, p)


def edu_sim(g: dict, p: dict) -> float:
    return 0.5 * _ratio(g.get("institution"), p.get("institution")) + 0.3 * _ratio(g.get("degree"), p.get("degree")) \
        + 0.2 * _date_sim(g, p)


def assign(golds: list[dict], preds: list[dict], sim) -> list[int | None]:
    """Hungarian assignment; returns for each gold index the matched pred index (or None)."""
    out: list[int | None] = [None] * len(golds)
    if not golds or not preds:
        return out
    m = np.array([[sim(g, p) for p in preds] for g in golds])
    rows, cols = linear_sum_assignment(-m)
    for r, c in zip(rows, cols):
        if m[r, c] >= MATCH_MIN_SIM:
            out[r] = int(c)
    return out


def set_match(gold: list[str], pred: list[str]) -> tuple[int, int, int, int, list[str], list[str]]:
    """One-to-one fuzzy item matching. Returns (n_gold, n_pred, tp_fuzzy, tp_exact, missed, extra)."""
    g = list(dict.fromkeys(x for x in (norm_text(v) for v in gold) if x))
    p = list(dict.fromkeys(x for x in (norm_text(v) for v in pred) if x))
    if not g or not p:
        return len(g), len(p), 0, 0, g, p
    m = np.array([[fuzz.ratio(a, b) for b in p] for a in g], dtype=float)
    ok = m >= FUZZY_THRESHOLD
    rows, cols = linear_sum_assignment(-(ok * 1000 + m))
    tp = 0
    matched_g, matched_p = set(), set()
    for r, c in zip(rows, cols):
        if ok[r, c]:
            tp += 1
            matched_g.add(r)
            matched_p.add(c)
    exact = len(set(g) & set(p))
    missed = [g[i] for i in range(len(g)) if i not in matched_g]
    extra = [p[j] for j in range(len(p)) if j not in matched_p]
    return len(g), len(p), tp, exact, missed, extra


def bullet_matches(gold_bullets: list[str], pred_bullets: list[str]) -> tuple[list[bool], list[bool]]:
    """For each gold bullet: matched (fuzzy, exact) anywhere in the predicted entry's bullets.

    A gold bullet matches if some predicted bullet has ratio >= threshold, or if it is contained
    (partial ratio >= threshold) in the concatenation of the predicted bullets, which covers
    parsers that merge or split bullets differently.
    """
    preds = [norm_text(b) for b in pred_bullets if norm_text(b)]
    concat = " ".join(preds)
    fz, ex = [], []
    for gb in gold_bullets:
        g = norm_text(gb)
        if not g or not preds:
            fz.append(False)
            ex.append(False)
            continue
        best = max(fuzz.ratio(g, p) for p in preds)
        contained = len(concat) >= len(g) and fuzz.partial_ratio(g, concat) >= FUZZY_THRESHOLD
        fz.append(best >= FUZZY_THRESHOLD or contained)
        ex.append(g in preds or g in concat)
    return fz, ex


# ------------------------------------------------------------------ aggregation helpers

def _rate(num: float, den: float) -> float | None:
    return None if den == 0 else num / den


def _f1(p: float | None, r: float | None) -> float | None:
    if p is None and r is None:
        return None
    p, r = p or 0.0, r or 0.0
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def _mean(xs) -> float | None:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


class _Acc:
    __slots__ = ("n", "fuzzy", "exact", "year")

    def __init__(self):
        self.n = self.fuzzy = self.exact = self.year = 0

    def add(self, fuzzy: bool, exact: bool, year: bool | None = None):
        self.n += 1
        self.fuzzy += fuzzy
        self.exact += exact
        if year is not None:
            self.year += year

    def out(self, dates: bool = False) -> dict:
        d = {"n": self.n, "accuracy": _rate(self.fuzzy, self.n), "exact": _rate(self.exact, self.n)}
        if dates:
            d = {"n": self.n, "accuracy": _rate(self.exact, self.n), "exact": _rate(self.exact, self.n),
                 "year_accuracy": _rate(self.year, self.n)}
        return d


# ------------------------------------------------------------------ scoring

def score(pairs: list[tuple[dict, dict]]) -> dict:
    """Score a list of (gold, prediction) records. Predictions must already be coerced."""
    scal = {f: _Acc() for f in SCALARS}
    scal_null = {f: [0, 0] for f in SCALARS}  # [gold null count, false positives]

    exp_f = {f: _Acc() for f in EXP_TEXT + DATE_FIELDS}
    exp_cnt = {"gold": 0, "pred": 0, "correct": 0, "correct_exact": 0}
    bul = {"gold": 0, "fuzzy": 0, "exact": 0, "pred": 0, "pred_matched": 0}

    edu_f = {f: _Acc() for f in EDU_TEXT + DATE_FIELDS + ["degree_level", "gpa"]}
    edu_cnt = {"gold": 0, "pred": 0, "correct": 0, "correct_exact": 0}

    sets = {f: {"gold": 0, "pred": 0, "tp": 0, "tp_exact": 0} for f in SET_FIELDS}
    summ = {"n": 0, "sim": 0.0, "exact": 0, "null_n": 0, "fp": 0}

    for gold, pred in pairs:
        # ---- scalars
        for f in SCALARS:
            gv, pv = gold.get(f), pred.get(f)
            if is_blank(gv):
                scal_null[f][0] += 1
                scal_null[f][1] += not is_blank(pv)
            else:
                scal[f].add(*scalar_match(f, gv, pv))

        # ---- experience
        g_exp, p_exp = gold["experience"], pred["experience"]
        exp_cnt["gold"] += len(g_exp)
        exp_cnt["pred"] += len(p_exp)
        match = assign(g_exp, p_exp, exp_sim)
        for gi, g in enumerate(g_exp):
            p = p_exp[match[gi]] if match[gi] is not None else {}
            res = {}
            for f in EXP_TEXT:
                if not is_blank(g.get(f)):
                    res[f] = text_match(g.get(f), p.get(f)) if p else (False, False)
                    exp_f[f].add(*res[f])
            dates_ok = True
            for f in DATE_FIELDS:
                exact, year = date_match(g.get(f), p.get(f)) if p else (False, False)
                dates_ok &= exact
                if g.get(f) is not None:
                    exp_f[f].add(exact, exact, year)
            if p:
                t, c = text_match(g.get("title"), p.get("title")), text_match(g.get("company"), p.get("company"))
                exp_cnt["correct"] += t[0] and c[0] and dates_ok
                exp_cnt["correct_exact"] += t[1] and c[1] and dates_ok
            gb = g.get("bullets") or []
            pb = p.get("bullets") or [] if p else []
            bul["gold"] += len(gb)
            if gb and pb:
                fz, ex = bullet_matches(gb, pb)
                bul["fuzzy"] += sum(fz)
                bul["exact"] += sum(ex)
            if pb:
                bul["pred"] += len(pb)
                if gb:
                    rev, _ = bullet_matches(pb, gb)
                    bul["pred_matched"] += sum(rev)
        matched_preds = {m for m in match if m is not None}
        for pi, p in enumerate(p_exp):
            if pi not in matched_preds:
                bul["pred"] += len(p.get("bullets") or [])

        # ---- education
        g_edu, p_edu = gold["education"], pred["education"]
        edu_cnt["gold"] += len(g_edu)
        edu_cnt["pred"] += len(p_edu)
        match = assign(g_edu, p_edu, edu_sim)
        for gi, g in enumerate(g_edu):
            p = p_edu[match[gi]] if match[gi] is not None else {}
            for f in EDU_TEXT:
                if not is_blank(g.get(f)):
                    edu_f[f].add(*(text_match(g.get(f), p.get(f)) if p else (False, False)))
            dates_ok = True
            for f in DATE_FIELDS:
                exact, year = date_match(g.get(f), p.get(f)) if p else (False, False)
                dates_ok &= exact
                if g.get(f) is not None:
                    edu_f[f].add(exact, exact, year)
            if g.get("degree_level") is not None:
                ok = bool(p) and norm_date(p.get("degree_level")) == norm_date(g.get("degree_level"))
                edu_f["degree_level"].add(ok, ok)
            if g.get("gpa") is not None:
                ok = bool(p) and gpa_match(g.get("gpa"), p.get("gpa"))
                edu_f["gpa"].add(ok, ok)
            if p:
                i, d = text_match(g.get("institution"), p.get("institution")), text_match(g.get("degree"), p.get("degree"))
                edu_cnt["correct"] += i[0] and d[0] and dates_ok
                edu_cnt["correct_exact"] += i[1] and d[1] and dates_ok

        # ---- sets
        for f in SET_FIELDS:
            ng, np_, tp, tpx, _, _ = set_match(gold.get(f) or [], pred.get(f) or [])
            s = sets[f]
            s["gold"] += ng
            s["pred"] += np_
            s["tp"] += tp
            s["tp_exact"] += tpx

        # ---- summary
        if is_blank(gold.get("summary")):
            summ["null_n"] += 1
            summ["fp"] += not is_blank(pred.get("summary"))
        else:
            summ["n"] += 1
            if not is_blank(pred.get("summary")):
                a, b = norm_text(gold["summary"]), norm_text(pred["summary"])
                summ["sim"] += fuzz.token_set_ratio(a, b) / 100.0
                summ["exact"] += a == b

    # ---------------- assemble
    out: dict = {"n_docs": len(pairs)}
    out["scalars"] = {}
    for f in SCALARS:
        d = scal[f].out()
        d["null_n"] = scal_null[f][0]
        d["false_positive_rate"] = _rate(scal_null[f][1], scal_null[f][0])
        out["scalars"][f] = d

    def entries(cnt):
        p = _rate(cnt["correct"], cnt["pred"])
        r = _rate(cnt["correct"], cnt["gold"])
        px = _rate(cnt["correct_exact"], cnt["pred"])
        rx = _rate(cnt["correct_exact"], cnt["gold"])
        if cnt["gold"] and not cnt["pred"]:
            p = px = 0.0
        return {**cnt, "precision": p, "recall": r, "f1": _f1(p, r) if cnt["gold"] or cnt["pred"] else None,
                "f1_exact": _f1(px, rx) if cnt["gold"] or cnt["pred"] else None}

    out["experience"] = {
        "entries": entries(exp_cnt),
        "fields": {f: exp_f[f].out(dates=f in DATE_FIELDS) for f in EXP_TEXT + DATE_FIELDS},
        "bullets": {"gold": bul["gold"], "recall": _rate(bul["fuzzy"], bul["gold"]),
                    "recall_exact": _rate(bul["exact"], bul["gold"]), "pred": bul["pred"],
                    "precision": _rate(bul["pred_matched"], bul["pred"])},
    }
    out["education"] = {
        "entries": entries(edu_cnt),
        "fields": {f: edu_f[f].out(dates=f in DATE_FIELDS)
                   for f in ["institution", "degree", "degree_level", "field", "start", "end", "gpa"]},
    }
    out["sets"] = {}
    for f in SET_FIELDS:
        s = sets[f]
        p = _rate(s["tp"], s["pred"])
        r = _rate(s["tp"], s["gold"])
        px, rx = _rate(s["tp_exact"], s["pred"]), _rate(s["tp_exact"], s["gold"])
        if s["gold"] and not s["pred"]:
            p = px = 0.0
        if s["pred"] and not s["gold"]:
            r = rx = 0.0
        out["sets"][f] = {**s, "precision": p, "recall": r, "f1": _f1(p, r), "f1_exact": _f1(px, rx)}
    out["summary"] = {"n": summ["n"], "similarity": _rate(summ["sim"], summ["n"]),
                      "exact": _rate(summ["exact"], summ["n"]), "null_n": summ["null_n"],
                      "false_positive_rate": _rate(summ["fp"], summ["null_n"])}

    out["groups"], out["groups_exact"] = _groups(out, "accuracy", "f1"), _groups(out, "exact", "f1_exact")
    out["overall"] = _mean(out["groups"].values())
    out["overall_exact"] = _mean(out["groups_exact"].values())
    return out


def _groups(o: dict, acc_key: str, f1_key: str) -> dict:
    """Field-group scores (see README "Overall score")."""
    sc = o["scalars"]
    contact = _mean(sc[f][acc_key] for f in SCALARS)
    ef = o["experience"]["fields"]
    experience = _mean([ef[f][acc_key] for f in EXP_SCORED] + [o["experience"]["entries"][f1_key]])
    bkey = "recall" if acc_key == "accuracy" else "recall_exact"
    bullets = o["experience"]["bullets"][bkey]
    df = o["education"]["fields"]
    education = _mean([df[f][acc_key] for f in EDU_SCORED] + [o["education"]["entries"][f1_key]])
    skills = o["sets"]["skills"][f1_key]
    summary = o["summary"]["similarity" if acc_key == "accuracy" else "exact"]
    other = _mean(o["sets"][f][f1_key] for f in ("certifications", "languages", "projects"))
    return {"contact": contact, "experience": experience, "bullets": bullets, "education": education,
            "skills": skills, "summary": summary, "other_sections": other}


def evaluate(entries: list[dict], preds: dict[str, dict]) -> dict:
    """Full report: all docs, PDF-only, by template and by format.

    `entries` are manifest lines; `preds` maps doc id -> (coerced) prediction record.
    """
    def pairs(sel):
        return [(e["gold"], preds.get(e["id"], EMPTY_RECORD)) for e in sel]

    report = {"all": score(pairs(entries)),
              "pdf_only": score(pairs([e for e in entries if e["format"] == "pdf"]))}
    report["by_template"] = {t: score(pairs([e for e in entries if e["template"] == t]))
                             for t in sorted({e["template"] for e in entries})}
    report["by_format"] = {f: score(pairs([e for e in entries if e["format"] == f]))
                           for f in sorted({e["format"] for e in entries})}
    return report


# ------------------------------------------------------------------ per-document diff

def doc_diff(gold: dict, pred: dict) -> str:
    """Human-readable field-by-field comparison of one document (markdown)."""
    ok = "✓"
    bad = "✗"
    lines = []
    s = score([(gold, pred)])
    lines.append(f"overall {fmt(s['overall'])}  |  " + "  ".join(f"{k} {fmt(v)}" for k, v in s["groups"].items()))
    lines.append("\n## Contact\n")
    for f in SCALARS:
        g, p = gold.get(f), pred.get(f)
        if is_blank(g) and is_blank(p):
            continue
        if is_blank(g):
            lines.append(f"- {bad} {f}: gold=null pred={p!r} (false positive)")
        else:
            m = scalar_match(f, g, p)[0]
            lines.append(f"- {ok if m else bad} {f}: gold={g!r} pred={p!r}")
    if not is_blank(gold.get("summary")) or not is_blank(pred.get("summary")):
        sim = fuzz.token_set_ratio(norm_text(gold.get("summary")), norm_text(pred.get("summary"))) / 100 \
            if not is_blank(gold.get("summary")) and not is_blank(pred.get("summary")) else 0.0
        lines.append(f"- summary similarity {sim:.2f}")
        lines.append(f"  - gold: {gold.get('summary')!r}")
        lines.append(f"  - pred: {pred.get('summary')!r}")

    for key, sim, fields, label in (("experience", exp_sim, ["title", "company", "location", "start", "end"], "Experience"),
                                    ("education", edu_sim, ["institution", "degree", "degree_level", "field", "start", "end", "gpa"], "Education")):
        lines.append(f"\n## {label}\n")
        g_list, p_list = gold[key], pred[key]
        match = assign(g_list, p_list, sim)
        for gi, g in enumerate(g_list):
            pi = match[gi]
            p = p_list[pi] if pi is not None else None
            lines.append(f"- gold[{gi}] -> " + (f"pred[{pi}]" if p is not None else "UNMATCHED"))
            for f in fields:
                gv = g.get(f)
                pv = p.get(f) if p else None
                if gv is None and pv is None:
                    continue
                if f in DATE_FIELDS:
                    m = date_match(gv, pv)[0]
                elif f == "gpa":
                    m = gpa_match(gv, pv)
                elif f == "degree_level":
                    m = norm_date(gv) == norm_date(pv)
                else:
                    m = text_match(gv, pv)[0] if gv is not None else False
                lines.append(f"  - {ok if m else bad} {f}: gold={gv!r} pred={pv!r}")
            if key == "experience" and g.get("bullets"):
                fz, _ = bullet_matches(g["bullets"], (p or {}).get("bullets") or [])
                lines.append(f"  - bullets matched {sum(fz)}/{len(fz)}")
                for b, m in zip(g["bullets"], fz):
                    if not m:
                        lines.append(f"    - {bad} missing: {b!r}")
        matched = {m for m in match if m is not None}
        for pi, p in enumerate(p_list):
            if pi not in matched:
                lines.append(f"- extra pred[{pi}]: " + json.dumps({k: v for k, v in p.items() if k != 'bullets'},
                                                                  ensure_ascii=False))
    lines.append("\n## Lists\n")
    for f in SET_FIELDS:
        ng, np_, tp, _, missed, extra = set_match(gold.get(f) or [], pred.get(f) or [])
        if ng == 0 and np_ == 0:
            continue
        lines.append(f"- {f}: {tp}/{ng} gold found, {np_} predicted")
        if missed:
            lines.append(f"  - missed: {missed}")
        if extra:
            lines.append(f"  - extra: {extra}")
    return "\n".join(lines) + "\n"


def fmt(x) -> str:
    return "  n/a" if x is None else f"{x * 100:5.1f}"


# ------------------------------------------------------------------ io

def load_manifest(corpus: Path) -> list[dict]:
    return [json.loads(line) for line in (corpus / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]


def load_predictions(path: Path) -> dict[str, dict]:
    preds = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        rec, _ = coerce_record(row.get("prediction"))
        preds[row["id"]] = rec
    return preds


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Score a predictions file against the corpus gold.")
    ap.add_argument("--corpus", type=Path, default=Path("bench/corpus"))
    ap.add_argument("--predictions", type=Path, required=True)
    args = ap.parse_args(argv)
    entries = load_manifest(args.corpus)
    rep = evaluate(entries, load_predictions(args.predictions))
    for view in ("all", "pdf_only"):
        r = rep[view]
        print(f"{view}: n={r['n_docs']} overall={fmt(r['overall'])} exact={fmt(r['overall_exact'])} " +
              " ".join(f"{k}={fmt(v)}" for k, v in r["groups"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
