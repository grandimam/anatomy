"""Generate vendor/horilla_resume.py: Horilla's resume parser, extracted verbatim by name.

    python extract.py <horilla checkout> <out.py> <commit>

Horilla has no standalone parser module. Its resume parsing lives in
recruitment/views/views.py, next to about 200 Django views. This script parses that file
with `ast`/`symtable` and copies out only the parser:

* the entry point `extract_info(pdf)` (called by the `resume_completion` and
  `matching_resume_completion` views), plus `extract_text_with_font_info` and `rank_text`;
* every module-level name those functions reference, followed transitively. At the pinned
  commit that adds `dob_matching`, `_resume_nlp = spacy.load("en_core_web_sm")` and the
  import statements that bind `io`, `re`, `pymupdf`, `spacy`, `phonenumbers`, `pycountry`
  and `dateutil_parser`.

Each statement is copied with `ast.get_source_segment`, so the code is upstream's,
byte for byte, including its comments. Statements keep their upstream order. If a
needed name is bound more than once at module level, the last binding wins, as it does
at import time. An import statement that binds several names is cut down to the needed
ones (this does not happen at the pinned commit). A referenced name that is neither a
builtin nor bound at module level is an error. So if a future upstream version makes the
parser depend on Django or Horilla objects, generation fails loudly instead of silently
picking up a stub.
"""

from __future__ import annotations

import ast
import builtins
import copy
import hashlib
import symtable
import sys
from pathlib import Path

SOURCE = "recruitment/views/views.py"
ENTRY_POINTS = ["extract_info", "extract_text_with_font_info", "rank_text"]


def _bound_names(node: ast.stmt) -> list[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return [(a.asname or a.name.split(".")[0]) for a in node.names]
    if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return [n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)]
    return []


def _function_globals(table: symtable.SymbolTable) -> set[str]:
    """Names a function (and anything nested in it) looks up in module scope."""
    names = {s.get_name() for s in table.get_symbols() if s.is_global() and s.is_referenced()}
    for child in table.get_children():
        names |= _function_globals(child)
    return names


def _expr_globals(node: ast.stmt) -> set[str]:
    """Names read by a module-level statement that is not a def (e.g. an assignment)."""
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def extract(src: str) -> tuple[str, list[tuple[str, int]]]:
    tree = ast.parse(src)
    top = symtable.symtable(src, SOURCE, "exec")
    func_tables = {}
    for child in top.get_children():
        func_tables[child.get_name()] = child  # later definitions overwrite earlier ones

    binding: dict[str, ast.stmt] = {}
    for stmt in tree.body:
        for name in _bound_names(stmt):
            binding[name] = stmt  # last binding wins, as at import time

    needed_stmts: dict[int, ast.stmt] = {}
    needed_aliases: dict[int, set[str]] = {}
    todo, seen = list(ENTRY_POINTS), set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        stmt = binding.get(name)
        if stmt is None:
            if hasattr(builtins, name):
                continue
            raise SystemExit(f"error: {name!r} is referenced but not defined at module level")
        needed_stmts[id(stmt)] = stmt
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            needed_aliases.setdefault(id(stmt), set()).add(name)
            continue
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.decorator_list:
                raise SystemExit(f"error: {name!r} has decorators; refusing to extract it")
            refs = _function_globals(func_tables[name])
            refs |= {n.id for d in stmt.args.defaults + stmt.args.kw_defaults if d
                     for n in ast.walk(d) if isinstance(n, ast.Name)}  # fmt: skip
        else:
            refs = _expr_globals(stmt)
        todo.extend(sorted(refs - seen))

    out, manifest = [], []
    for stmt in sorted(needed_stmts.values(), key=lambda s: s.lineno):
        if isinstance(stmt, (ast.Import, ast.ImportFrom)) and len(stmt.names) > 1:
            keep = needed_aliases[id(stmt)]
            reduced = copy.deepcopy(stmt)
            reduced.names = [a for a in stmt.names if (a.asname or a.name.split(".")[0]) in keep]
            code = ast.unparse(reduced) + f"  # reduced from upstream line {stmt.lineno}"
        else:
            code = ast.get_source_segment(src, stmt, padded=False)
            # Keep a trailing comment on the statement's last line (e.g. "# type: ignore").
            last_line = src.splitlines()[stmt.end_lineno - 1]
            tail = last_line[stmt.end_col_offset :]
            if tail.strip().startswith("#"):
                code += tail
        out.append(code)
        for name in _bound_names(stmt):
            if name in seen:
                manifest.append((name, stmt.lineno))
    return out, manifest


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write(__doc__.split("\n\n")[1] + "\n")
        return 2
    checkout, out_path, commit = Path(argv[0]), Path(argv[1]), argv[2]
    raw = (checkout / SOURCE).read_bytes()
    src = raw.decode("utf-8")
    chunks, manifest = extract(src)
    imports = [c for c in chunks if c.startswith(("import ", "from "))]
    body = [c for c in chunks if not c.startswith(("import ", "from "))]
    header = [
        "# GENERATED by bench/baselines/horilla/extract.py -- do not edit.",
        f"# Source: https://github.com/horilla-opensource/horilla/blob/{commit}/{SOURCE}",
        f"# sha256({SOURCE}) = {hashlib.sha256(raw).hexdigest()}",
        "# Extracted verbatim (ast.get_source_segment), in upstream order:",
        *[f"#   {name}  (upstream line {line})" for name, line in manifest],
        "# No Django/Horilla stubs: none of these statements references Django or Horilla code.",
        "",
    ]
    text = "\n".join(header) + "\n" + "\n".join(imports) + "\n\n\n" + "\n\n\n".join(body) + "\n"
    compile(text, str(out_path), "exec")  # syntax check
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    print(f"wrote {out_path} ({', '.join(n for n, _ in manifest)})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
