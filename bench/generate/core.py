"""Corpus generation pipeline: plan -> sample -> style -> resolve -> render -> manifest."""

from __future__ import annotations

import importlib
import random
import threading
from pathlib import Path

from .model import View
from .resolve import resolve
from .render.base import pdf_pages
from .sampler import sample_person
from .style import sample_style

TEMPLATES = [
    "latex_classic", "html_single", "html_sidebar", "html_modern",
    "linkedin_like", "docx_classic", "docx_table", "txt_plain",
]

MAX_PAGES = 2

# Sampling uses cached Faker instances; serialize it so parallel renders stay deterministic.
_SAMPLE_LOCK = threading.Lock()


def renderer(template: str):
    return importlib.import_module(f"bench.generate.render.{template}")


def plan(n: int, seed: int, templates: list[str] | None = None) -> list[tuple[str, str, int]]:
    """Assign templates round-robin (shuffled) so the corpus is evenly spread."""
    templates = templates or TEMPLATES
    rng = random.Random(seed)
    tpl = [templates[i % len(templates)] for i in range(n)]
    rng.shuffle(tpl)
    return [(f"r{i + 1:04d}", tpl[i], rng.getrandbits(32)) for i in range(n)]


def build_view(template: str, doc_seed: int, trim: int = 0) -> View:
    with _SAMPLE_LOCK:
        return _build_view(template, doc_seed, trim)


def _build_view(template: str, doc_seed: int, trim: int) -> View:
    rng = random.Random(doc_seed)
    person = sample_person(rng)
    mod = renderer(template)
    st = sample_style(rng, person, template)
    mod.configure(st, person, rng)
    if trim:
        st.max_bullets = max(2, st.max_bullets - trim)
    if trim >= 2:
        st.show_awards = st.show_interests = False
    if trim >= 3:
        st.show_projects = False
        person.jobs = person.jobs[: max(2, len(person.jobs) - (trim - 2))]
    return resolve(person, st, doc_seed ^ 0x5BD1E995)


def render_doc(doc_id: str, template: str, doc_seed: int, docs_dir: Path) -> dict:
    mod = renderer(template)
    path = docs_dir / f"{doc_id}.{mod.FORMAT}"
    pages = None
    for trim in range(0, 6):
        view = build_view(template, doc_seed, trim)
        mod.render(view, path)
        if mod.FORMAT == "pdf":
            pages = pdf_pages(path)
        else:
            pages = mod.estimate_pages(view)
        if pages <= MAX_PAGES:
            break
    tags = view.tags() + [f"pages:{pages}"]
    return {
        "id": doc_id,
        "file": f"docs/{path.name}",
        "format": mod.FORMAT,
        "template": template,
        "tags": tags,
        "gold": view.gold(),
    }
