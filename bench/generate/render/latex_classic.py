"""LaTeX resume modeled on the popular "Jake's Resume" template, compiled with pdflatex.

BasicTeX lacks titlesec/enumitem/fullpage/marvosym, so the section rule and
list spacing are reproduced with base LaTeX (geometry + list environments).
"""

from __future__ import annotations

import random
from pathlib import Path

from ..model import Person, Style, View, VJob
from .base import contact_items, latex_to_pdf, section_order

NAME = "latex_classic"
FORMAT = "pdf"

_SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
            "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
            "<": r"\textless{}", ">": r"\textgreater{}", "|": r"\textbar{}", "•": r"\textbullet{}",
            "·": r"\textperiodcentered{}", "⋄": r"$\diamond$"}


def tex(s: str | None) -> str:
    return "".join(_SPECIAL.get(ch, ch) for ch in (s or ""))


BULLET_MACRO = {
    "•": r"$\vcenter{\hbox{\tiny$\bullet$}}$", "▪": r"{\tiny$\blacksquare$}", "–": r"\textendash",
    "-": "-", "*": r"$\ast$", "◦": r"$\circ$", "➢": r"$\triangleright$",
}

SEP_MACRO = {"|": r" $|$ ", "·": r" $\cdot$ ", "•": r" \textbullet{} ", "⋄": r" $\diamond$ "}

FONTS = {
    "lmodern": r"\usepackage{lmodern}",
    "times": r"\renewcommand{\rmdefault}{ptm}\DeclareUnicodeCharacter{20AC}{{\fontfamily{lmr}\selectfont\texteuro}}",
    "lmsans": r"\usepackage{lmodern}\renewcommand{\familydefault}{\sfdefault}",
}


def configure(st: Style, person: Person, rng: random.Random) -> None:
    # Jake's resume conventions: two-line tabular entries, no exotic inline layouts most of the time
    st.entry_layout = rng.choice(["title_first", "title_first", "title_first", "company_first", "company_first",
                                  st.entry_layout])
    if st.bullet is None and rng.random() < 0.6:
        st.bullet = "•"
    if st.skills_mode == "grid" and rng.random() < 0.5:
        st.skills_mode = "categorized" if len(person.skills) > 1 else "comma"
    st.heading_upper = False  # small caps carry the style
    st.variant.update(
        contact_order=rng.randrange(4),
        order=rng.choice([0, 0, 2]),  # Jake's: Education, Experience, Projects, Technical Skills
        font=rng.choice(["lmodern", "lmodern", "lmodern", "times", "lmsans"]),
        size=rng.choice(["11pt", "11pt", "10pt"]),
        margin=rng.choice(["0.5in", "0.5in", "0.6in", "0.75in"]),
        underline_links=rng.random() < 0.7,
    )
    st.edu_first = st.edu_first or rng.random() < 0.6
    st.contact_labels = False


PREAMBLE = r"""\documentclass[%(paper)s,%(size)s]{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
%(font)s
\usepackage{latexsym}
\usepackage[margin=%(margin)s]{geometry}
\usepackage{xcolor}
\usepackage[hidelinks]{hyperref}
\usepackage{fancyhdr}
\usepackage[english]{babel}
\usepackage{tabularx}
\usepackage{textcomp}
\usepackage{amssymb}
\usepackage{multicol}
\input{glyphtounicode}

\pagestyle{fancy}
\fancyhf{}
\fancyfoot{}
\renewcommand{\headrulewidth}{0pt}
\renewcommand{\footrulewidth}{0pt}
\urlstyle{same}
\raggedbottom
\raggedright
\setlength{\tabcolsep}{0in}
\setlength{\parindent}{0pt}
\pdfgentounicode=1

%% Sections formatting (titlesec-free version of Jake's \titleformat:
%% {\vspace{-4pt}\scshape\raggedright\large}{}{0em}{}[\color{black}\titlerule \vspace{-5pt}])
\newcommand{\resumeSection}[1]{%%
  \par\vspace{8pt plus 2pt minus 1pt}%%
  {\large\scshape\raggedright #1}\par\vspace{-3pt}%%
  \noindent\rule{\linewidth}{0.4pt}\par\vspace{-4pt}}

%% Custom commands
\newcommand{\resumeItem}[1]{\item\small{{#1 \vspace{-2pt}}}}
\newcommand{\resumeSubheading}[4]{%%
  \vspace{-2pt}\item
    \begin{tabular*}{0.97\textwidth}[t]{l@{\extracolsep{\fill}}r}
      \textbf{#1} & #2 \\
      \textit{\small#3} & \textit{\small #4} \\
    \end{tabular*}\vspace{-7pt}}
\newcommand{\resumeInlineHeading}[3]{%%
  \vspace{-2pt}\item
    \begin{tabular*}{0.97\textwidth}[t]{l@{\extracolsep{\fill}}r}
      #1 & #2 \\
      \textit{\small#3} & \\
    \end{tabular*}\vspace{-7pt}}
\newcommand{\resumeOneLine}[2]{%%
  \vspace{-2pt}\item
    \begin{tabular*}{0.97\textwidth}[t]{l@{\extracolsep{\fill}}r}
      #1 & #2 \\
    \end{tabular*}\vspace{-7pt}}
\newcommand{\resumeSubSubheading}[2]{%%
    \item
    \begin{tabular*}{0.97\textwidth}{l@{\extracolsep{\fill}}r}
      \textit{\small#1} & \textit{\small #2} \\
    \end{tabular*}\vspace{-7pt}}
\newcommand{\resumeProjectHeading}[2]{%%
    \item
    \begin{tabular*}{0.97\textwidth}{l@{\extracolsep{\fill}}r}
      \small#1 & #2 \\
    \end{tabular*}\vspace{-7pt}}
\newcommand{\BULLET}{%(bullet)s}

%% enumitem-free list environments: only margins/labels are overridden so
%% LaTeX's default \topsep/\itemsep (which Jake's negative \vspace values assume) apply.
\newenvironment{resumeSubHeadingList}{\begin{list}{}{\setlength{\leftmargin}{0.15in}%%
  \setlength{\labelwidth}{0pt}\setlength{\labelsep}{0pt}}}{\end{list}}
\newenvironment{resumeItemList}{\begin{list}{\BULLET}{\setlength{\leftmargin}{1.7em}%%
  \setlength{\labelwidth}{1em}\setlength{\labelsep}{0.5em}}}{\end{list}\vspace{-5pt}}
\newenvironment{resumeParagraph}{\begin{list}{}{\setlength{\leftmargin}{0.15in}%%
  \setlength{\labelwidth}{0pt}\setlength{\labelsep}{0pt}}\item\small}{\end{list}\vspace{-3pt}}
"""


def _link(kind: str, text: str, underline: bool) -> str:
    if kind == "email":
        url = f"mailto:{text}"
    elif text.startswith("http"):
        url = text
    else:
        url = "https://" + text
    shown = tex(text)
    if underline:
        shown = rf"\underline{{{shown}}}"
    url = url.replace("%", r"\%").replace("#", r"\#")
    return rf"\href{{{url}}}{{{shown}}}"


def _heading(view: View) -> str:
    st = view.style
    c = view.contact
    sep_key = st.contact_sep.strip()
    sep = SEP_MACRO.get(sep_key, r" $|$ ")
    parts = []
    for kind, txt in contact_items(view, labels=False):
        if kind in ("email", "linkedin", "github", "website"):
            parts.append(_link(kind, txt, st.variant["underline_links"]))
        else:
            parts.append(tex(txt))
    lines = [r"\begin{center}", rf"    \textbf{{\Huge \scshape {tex(c.name)}}} \\ \vspace{{1pt}}"]
    if c.headline:
        lines.append(rf"    {{\normalsize {tex(c.headline)}}} \\ \vspace{{1pt}}")
    lines.append("    \\small " + sep.join(parts))
    lines.append(r"\end{center}")
    return "\n".join(lines)


def _items(texts: list[str]) -> str:
    body = "\n".join(rf"        \resumeItem{{{tex(t)}}}" for t in texts)
    return f"      \\begin{{resumeItemList}}\n{body}\n      \\end{{resumeItemList}}"


def _desc(role) -> str:
    if role.paragraph:
        return f"      \\begin{{resumeParagraph}}{tex(role.paragraph)}\\end{{resumeParagraph}}"
    return _items(role.bullets) if role.bullets else ""


def _job(job: VJob, layout: str) -> str:
    out = []
    loc = tex(job.location) if job.location else ""
    if len(job.roles) > 1:
        first = job.roles[0]
        out.append(rf"    \resumeSubheading{{{tex(job.company)}}}{{{loc}}}{{{tex(first.title)}}}{{{tex(first.dates)}}}")
        out.append(_desc(first))
        for role in job.roles[1:]:
            out.append(rf"    \resumeSubSubheading{{{tex(role.title)}}}{{{tex(role.dates)}}}")
            out.append(_desc(role))
        return "\n".join(o for o in out if o)
    role = job.roles[0]
    t, c, d = tex(role.title), tex(job.company), tex(role.dates)
    if layout == "title_first":
        out.append(rf"    \resumeSubheading{{{t}}}{{{d}}}{{{c}}}{{{loc}}}")
    elif layout == "company_first":
        if loc:
            out.append(rf"    \resumeSubheading{{{c}}}{{{loc}}}{{{t}}}{{{d}}}")
        else:
            out.append(rf"    \resumeSubheading{{{c}}}{{{d}}}{{{t}}}{{}}")
    else:
        joiner = {"inline_comma": ", ", "inline_at": " at ", "inline_dash": " — ", "inline_pipe": " | "}[layout]
        if layout == "inline_pipe":
            left = rf"\textbf{{{c}}}{tex(joiner)}{t}"
        else:
            left = rf"\textbf{{{t}}}{tex(joiner)}{c}"
        if loc:
            out.append(rf"    \resumeInlineHeading{{{left}}}{{{d}}}{{{loc}}}")
        else:
            out.append(rf"    \resumeOneLine{{{left}}}{{{d}}}")
    out.append(_desc(role))
    return "\n".join(o for o in out if o)


def _section(view: View, key: str) -> str:
    st = view.style
    head = rf"\resumeSection{{{tex(view.heading(key))}}}"
    if key == "summary":
        return head + "\n" + rf"\begin{{resumeParagraph}}{tex(view.summary)}\end{{resumeParagraph}}" + "\n\\vspace{2pt}"
    if key == "experience":
        body = "\n\n".join(_job(j, st.entry_layout) for j in view.jobs)
        return f"{head}\n  \\begin{{resumeSubHeadingList}}\n{body}\n  \\end{{resumeSubHeadingList}}"
    if key == "education":
        rows = []
        for e in view.education:
            deg = tex(e.degree_line)
            if e.gpa_text and st.gpa_inline:
                deg += ", " + tex(e.gpa_text)
            if e.location:
                rows.append(rf"    \resumeSubheading{{{tex(e.institution)}}}{{{tex(e.location)}}}{{{deg}}}{{{tex(e.dates)}}}")
            else:
                rows.append(rf"    \resumeSubheading{{{tex(e.institution)}}}{{{tex(e.dates)}}}{{{deg}}}{{}}")
            extra = ([e.gpa_text] if (e.gpa_text and not st.gpa_inline) else []) + e.details
            if extra:
                rows.append(_items(extra))
        body = "\n".join(rows)
        return f"{head}\n  \\begin{{resumeSubHeadingList}}\n{body}\n  \\end{{resumeSubHeadingList}}"
    if key == "skills":
        sk = view.skills
        if sk.mode == "categorized":
            lines = " \\\\\n".join(rf"     \textbf{{{tex(lab)}}}{{: {tex(', '.join(items))}}}" for lab, items in sk.groups)
            inner = r"    \small{\item{" + "\n" + lines + " \\\\\n    }}"
        elif sk.mode == "grid":
            cells = "\n".join(rf"      \item {tex(s)}" for s in sk.items())
            inner = ("    \\item\\small\n    \\begin{multicols}{3}\n    \\begin{resumeItemList}\n"
                     f"{cells}\n    \\end{{resumeItemList}}\n    \\end{{multicols}}\\vspace{{-8pt}}")
        else:
            inner = rf"    \small{{\item{{{tex(', '.join(sk.items()))}}}}}"
        return f"{head}\n  \\begin{{resumeSubHeadingList}}\n{inner}\n  \\end{{resumeSubHeadingList}}"
    if key == "projects":
        rows = []
        for p in view.projects:
            left = rf"\textbf{{{tex(p.name)}}}"
            if p.tech:
                left += rf" $|$ \emph{{{tex(p.tech)}}}"
            rows.append(rf"      \resumeProjectHeading{{{left}}}{{{tex(p.dates or '')}}}")
            rows.append(_items(p.bullets))
        body = "\n".join(rows)
        return f"{head}\n    \\begin{{resumeSubHeadingList}}\n{body}\n    \\end{{resumeSubHeadingList}}"
    if key == "certifications":
        items = "\n".join(rf"    \resumeItem{{{tex(c.display)}}}" for c in view.certs)
        return f"{head}\n  \\begin{{resumeItemList}}\n{items}\n  \\end{{resumeItemList}}\\vspace{{4pt}}"
    if key == "languages":
        if st.lang_inline:
            line = tex(", ".join(x.display for x in view.languages))
            return f"{head}\n  \\begin{{resumeSubHeadingList}}\n    \\small{{\\item{{{line}}}}}\n  \\end{{resumeSubHeadingList}}"
        items = "\n".join(rf"    \resumeItem{{{tex(x.display)}}}" for x in view.languages)
        return f"{head}\n  \\begin{{resumeItemList}}\n{items}\n  \\end{{resumeItemList}}\\vspace{{4pt}}"
    texts = view.awards if key == "awards" else [", ".join(view.interests)]
    items = "\n".join(rf"    \small{{\item{{{tex(t)}}}}}" for t in texts)
    return f"{head}\n  \\begin{{resumeSubHeadingList}}\n{items}\n  \\end{{resumeSubHeadingList}}"


def build_tex(view: View) -> str:
    st = view.style
    v = st.variant
    pre = PREAMBLE % {
        "paper": "letterpaper" if st.page == "letter" else "a4paper", "size": v["size"],
        "font": FONTS[v["font"]], "margin": v["margin"],
        "bullet": BULLET_MACRO.get(st.bullet or "•", BULLET_MACRO["•"]),
    }
    body = "\n\n".join(_section(view, k) for k in section_order(view))
    return f"{pre}\n\\begin{{document}}\n\n{_heading(view)}\n\n{body}\n\n\\end{{document}}\n"


def render(view: View, out: Path) -> None:
    latex_to_pdf(build_tex(view), out)
