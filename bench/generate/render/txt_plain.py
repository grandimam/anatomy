"""Plain-text resume (the kind pasted into ATS text boxes or saved from an editor)."""

from __future__ import annotations

import math
import random
import textwrap
from pathlib import Path

from ..model import Person, Style, View
from .base import contact_items, group_header, group_role_row, section_order, single_rows

NAME = "txt_plain"
FORMAT = "txt"


def configure(st: Style, person: Person, rng: random.Random) -> None:
    if st.bullet in ("◦", "➢", "▪") and rng.random() < 0.6:
        st.bullet = rng.choice(["-", "*", "•"])
    st.variant.update(
        contact_order=rng.randrange(4), order=rng.choice([0, 0, 1, 2]),
        width=rng.choice([80, 80, 76, 72, 0]),  # 0 = no hard wrap
        heading_style=rng.choice(["underline_eq", "underline_dash", "caps", "colon", "dashes", "hash"]),
        entry_style=rng.choice(["right", "right", "pipe", "stacked"]),
        contact_style=rng.choice(["one_line", "lines"]),
        name_caps=rng.random() < 0.4,
        skill_sep=rng.choice([", ", ", ", " | ", " / "]),
    )
    if st.variant["heading_style"] in ("caps", "underline_eq", "dashes"):
        st.heading_upper = True


def _seg_text(segs) -> str:
    return "".join(t for t, _ in segs) if segs else ""


class _W:
    def __init__(self, width: int):
        self.width = width or 0
        self.lines: list[str] = []

    def add(self, s: str = ""):
        self.lines.append(s)

    def wrap(self, text: str, indent: str = "", first: str | None = None):
        first = indent if first is None else first
        if not self.width:
            self.lines.append(first + text)
            return
        self.lines.extend(textwrap.wrap(text, self.width, initial_indent=first, subsequent_indent=indent,
                                        break_long_words=False, break_on_hyphens=False) or [first])

    def pair(self, left: str, right: str | None):
        if not right:
            self.lines.append(left)
            return
        w = self.width or 90
        gap = w - len(left) - len(right)
        self.lines.append(left + " " * max(3, gap) + right)


def _heading(w: _W, view: View, key: str):
    st = view.style
    text = view.heading(key)
    hs = st.variant["heading_style"]
    w.add()
    if hs == "underline_eq":
        w.add(text)
        w.add("=" * len(text))
    elif hs == "underline_dash":
        w.add(text)
        w.add("-" * len(text))
    elif hs == "caps":
        w.add(text.upper())
    elif hs == "colon":
        w.add(f"{text}:")
    elif hs == "dashes":
        w.add(f"---- {text} ----")
    else:
        w.add(f"## {text}")


def _rows(w: _W, rows, style: str):
    if style == "pipe":
        parts = []
        for left, right in rows:
            parts.append(_seg_text(left))
            if right:
                parts.append(_seg_text(right))
        w.add(" | ".join(p for p in parts if p))
    elif style == "stacked":
        for left, right in rows:
            w.add(_seg_text(left) + (f" ({_seg_text(right)})" if right else ""))
    else:
        for left, right in rows:
            w.pair(_seg_text(left), _seg_text(right) if right else None)


def _desc(w: _W, role, glyph: str | None):
    if role.paragraph:
        w.wrap(role.paragraph)
        return
    g = glyph or "-"
    for b in role.bullets:
        w.wrap(b, indent=" " * (len(g) + 3), first=f"  {g} ")


def build_text(view: View) -> str:
    st = view.style
    v = st.variant
    c = view.contact
    w = _W(v["width"])
    # only caps-lock names whose case mapping is lossless (Turkish dotless i, German sharp s are not)
    caps_ok = c.name.upper().lower() == c.name.lower()
    w.add(c.name.upper() if (v["name_caps"] and caps_ok) else c.name)
    if c.headline:
        w.add(c.headline)
    items = [t for _, t in contact_items(view)]
    if v["contact_style"] == "one_line":
        w.wrap(st.contact_sep.join(items))
    else:
        for t in items:
            w.add(t)

    for key in section_order(view):
        _heading(w, view, key)
        if key == "summary":
            w.wrap(view.summary)
        elif key == "experience":
            for i, job in enumerate(view.jobs):
                if i:
                    w.add()
                if len(job.roles) == 1:
                    _rows(w, single_rows(job, job.roles[0], st.entry_layout), v["entry_style"])
                    _desc(w, job.roles[0], st.bullet)
                else:
                    _rows(w, [group_header(job)], v["entry_style"])
                    for role in job.roles:
                        _rows(w, [group_role_row(role)], v["entry_style"])
                        _desc(w, role, st.bullet)
        elif key == "education":
            for i, e in enumerate(view.education):
                if i:
                    w.add()
                deg = e.degree_line + (f", {e.gpa_text}" if e.gpa_text and st.gpa_inline else "")
                inst = e.institution + (f", {e.location}" if e.location else "")
                if v["entry_style"] == "pipe":
                    w.add(" | ".join(x for x in (deg, inst, e.dates) if x))
                else:
                    w.pair(inst, e.dates)
                    w.add(deg)
                if e.gpa_text and not st.gpa_inline:
                    w.add(e.gpa_text)
                for d in e.details:
                    w.wrap(d)
        elif key == "skills":
            sk = view.skills
            if sk.mode == "categorized":
                for lab, its in sk.groups:
                    w.wrap(f"{lab}: {v['skill_sep'].join(its)}", indent="  ")
            elif sk.mode == "grid":
                its = sk.items()
                colw = max(len(s) for s in its) + 6
                ncol = max(1, min(3, (v["width"] or 90) // colw))
                g = st.bullet or "-"
                for r in range(math.ceil(len(its) / ncol)):
                    row = its[r * ncol:(r + 1) * ncol]
                    w.add("".join(f"{g} {s}".ljust(colw) for s in row).rstrip())
            else:
                w.wrap(v["skill_sep"].join(sk.items()))
        elif key == "projects":
            for p in view.projects:
                head = p.name + (f" | {p.tech}" if p.tech else "")
                w.pair(head, p.dates)
                for b in p.bullets:
                    w.wrap(b, indent="    ", first=f"  {st.bullet or '-'} ")
        elif key == "certifications":
            for x in view.certs:
                w.wrap(x.display, indent="    ", first=f"  {st.bullet or '-'} ")
        elif key == "languages":
            if st.lang_inline:
                w.wrap(", ".join(x.display for x in view.languages))
            else:
                for x in view.languages:
                    w.add(f"  {st.bullet or '-'} {x.display}")
        elif key == "awards":
            for a in view.awards:
                w.add(f"  {st.bullet or '-'} {a}")
        else:
            w.wrap(", ".join(view.interests))
    return "\n".join(line.rstrip() for line in w.lines) + "\n"


def render(view: View, out: Path) -> None:
    out.write_text(build_text(view), encoding="utf-8")


def estimate_pages(view: View) -> int:
    n = build_text(view).count("\n")
    return max(1, math.ceil(n / 60))
