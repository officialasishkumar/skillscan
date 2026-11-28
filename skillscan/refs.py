"""Find references from a SKILL.md body to files bundled with the skill.

The detector is deliberately conservative, like a linter that must not cry wolf: it
only extracts a reference when the text clearly points at a file inside the
skill folder, and it accepts a reference whenever any reasonable reading of
it matches a file that is there.

A reference is extracted when it is

* ``link``: the target of a Markdown link or image outside code blocks
  (Markdown resolves such targets relative to the file that contains them),
  with a file extension or a trailing slash;
* ``skilldir``: a path after an explicit skill-folder variable such as
  ``${CLAUDE_SKILL_DIR}/`` or ``{baseDir}/``;
* ``conventional``: a path that starts with one of the folder names the
  specification recommends for bundled files (``scripts/``, ``references/``,
  ``assets/``) and ends in a file name with an extension.

A reference is resolved against the recursive listing of the skill folder.
It is *missing* only if it matches no entry exactly, case-insensitively, or
as the tail of an entry (``extract.py`` matches ``scripts/extract.py``).
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass

SKILL_DIR_VARS = (
    r"\$\{CLAUDE_SKILL_DIR\}",
    r"\$CLAUDE_SKILL_DIR",
    r"\$\{CLAUDE_PLUGIN_ROOT\}/skills/[\w.-]+",
    r"\{baseDir\}",
    r"\$\{baseDir\}",
    r"\{\{\s*baseDir\s*\}\}",
    r"\$\{SKILL_DIR\}",
    r"\$SKILL_DIR",
    r"\{\{\s*SKILL_DIR\s*\}\}",
    r"<skill[_-]dir>",
    r"\{skill[_-]dir\}",
)
CONVENTIONAL_DIRS = ("scripts", "references", "assets")

_PATH_CHARS = r"[A-Za-z0-9_.@+\-/]"
_EXT = r"\.[A-Za-z0-9]{1,8}"

_SKILLDIR_RE = re.compile(
    r"(?:" + "|".join(SKILL_DIR_VARS) + r")/(" + _PATH_CHARS + r"+)"
)
_CONVENTIONAL_RE = re.compile(
    r"(?<![A-Za-z0-9_.@+\-/$}])(?:\./)?((?:"
    + "|".join(CONVENTIONAL_DIRS)
    + r")/"
    + _PATH_CHARS
    + r"+)"
)
# [text](target) or ![alt](target "title"); target may be wrapped in <...>
_LINK_RE = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+[\"'(][^)]*)?\)")
_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_TREE_RE = re.compile(r"[├└│┌┐┘┬┴┼]|^\s*[|`]--")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_PLACEHOLDER_RE = re.compile(
    r"[<>{}*?$\[\]]|\.\.\.|path/to|/to/|your[-_]|my[-_]|xxx|foo|bar\.|example[-_.]|<name>",
    re.IGNORECASE,
)
# Lines that tell the agent to create or write the file are not references to
# an existing file.
_WRITE_RE = re.compile(
    r"\b(creat\w*|writ\w*|sav\w*|generat\w*|output\w*|produc\w*|emit\w*|export\w*|"
    r"add (?:a|an|the|new)|mkdir|touch|scaffold\w*|initiali[sz]\w*|new file|will be)\b|>\s*\S|\s-o\s|--out",
    re.IGNORECASE,
)


# The path is run or opened by a command on the same line.
_INVOKERS = (r"python3?|py|bash|sh|zsh|node|bun|deno|ruby|perl|pwsh|powershell|source|tsx|ts-node|"
             r"uv run|npx tsx|Rscript|php|go run|cat|less|head|open|chmod \+x|\.")
# The line says the path belongs to the project, not to the skill.
_PROJECT_RE = re.compile(
    r"\b(project root|repo root|repository root|root of the (?:repo|project|repository)|"
    r"your (?:project|repo|repository|codebase)|the project's|in the repo)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Ref:
    line: int  # 1-based line in the body
    kind: str  # link | skilldir | conventional
    raw: str  # the text as written
    target: str  # normalised path relative to the skill folder
    in_code: bool = False  # inside a fenced code block
    invoked: bool = False  # a command on the line runs or opens the path
    project_hint: bool = False  # the line says the path is in the project


def _invoked(line: str, path: str) -> bool:
    return bool(re.search(r"(?:^|[\s;&|`($])(?:" + _INVOKERS + r")\s+(?:-\S+\s+)*(?:\./)?"
                          + re.escape(path), line)) or bool(re.search(r"(?:^|[\s;&|`(])\./" + re.escape(path), line))


def _clean_target(t: str) -> str | None:
    t = t.strip().strip("<>").strip("'\"`")
    for sep in ("#", "?"):
        if sep in t:
            t = t.split(sep, 1)[0]
    t = t.rstrip(".,;:)")
    if not t or _SCHEME_RE.match(t) or t.startswith(("/", "~", "\\")):
        return None
    t = t.replace("%20", " ")
    if " " in t:
        return None
    return t


def _normalise(t: str) -> str | None:
    """Normalise a skill-relative path; None if it leaves the skill folder."""
    trailing = t.endswith("/")
    n = posixpath.normpath(t)
    if n == "." or n.startswith("../") or n == "..":
        return None
    return n + ("/" if trailing and not n.endswith("/") else "")


def _has_ext(t: str) -> bool:
    last = t.rstrip("/").rsplit("/", 1)[-1]
    return bool(re.search(_EXT + r"$", last)) and not last.startswith(".")


def extract(body: str) -> list[Ref]:
    refs: list[Ref] = []
    seen: set[str] = set()
    in_fence = False
    fence = ""

    def add(line_no: int, kind: str, raw: str, target: str | None, line: str = "", code: bool = False) -> None:
        if target is None:
            return
        norm = _normalise(target)
        if norm is None:
            return
        key = norm
        if key in seen:
            return
        seen.add(key)
        refs.append(Ref(line_no, kind, raw, norm, code, _invoked(line, target) if line else False,
                        bool(_PROJECT_RE.search(line)) if line else False))

    for idx, line in enumerate(body.split("\n"), start=1):
        m = _FENCE_RE.match(line)
        if m:
            marker = m.group(1)
            if not in_fence:
                in_fence, fence = True, marker[0] * 3
            elif marker.startswith(fence):
                in_fence = False
            continue
        if "/" not in line and "](" not in line:
            continue  # every reference needs a slash or a Markdown link
        if _TREE_RE.search(line):
            continue  # directory-tree drawings describe layouts, often hypothetical
        writes = bool(_WRITE_RE.search(line))

        if not in_fence:
            # Inline code spans are not links.
            no_code = re.sub(r"`[^`]*`", "", line)
            for lm in _LINK_RE.finditer(no_code):
                t = _clean_target(lm.group(1))
                if t is None or _PLACEHOLDER_RE.search(t):
                    continue
                if not (_has_ext(t) or t.endswith("/")):
                    continue
                add(idx, "link", lm.group(0), t, line, False)

        if writes:
            continue
        for sm in _SKILLDIR_RE.finditer(line):
            t = sm.group(1).rstrip(".,;:)")
            if _PLACEHOLDER_RE.search(t) or not (_has_ext(t) or t.endswith("/")):
                continue
            add(idx, "skilldir", sm.group(0), t, line, in_fence)
        for cm in _CONVENTIONAL_RE.finditer(line):
            start = cm.start()
            # Skip if this path is the tail of a skill-dir variable match.
            if start > 0 and line[start - 1] == "/":
                continue
            t = cm.group(1).rstrip(".,;:)")
            if _PLACEHOLDER_RE.search(t) or not _has_ext(t):
                continue
            add(idx, "conventional", cm.group(0), t, line, in_fence)
    return refs


def resolve(target: str, files: set[str], dirs: set[str]) -> str:
    """Classify one reference against a folder listing.

    Returns ``exact``, ``case``, ``tail`` (all count as present) or
    ``missing``.
    """
    is_dir = target.endswith("/")
    t = target.rstrip("/")
    pool = dirs if is_dir else files
    if t in pool or t in files or t in dirs:
        return "exact"
    low = t.lower()
    if any(p.lower() == low for p in pool):
        return "case"
    suffix = "/" + t
    lsuffix = suffix.lower()
    for p in (files | dirs):
        if p.endswith(suffix) or p.lower().endswith(lsuffix):
            return "tail"
    # A bare file name that matches the basename of any bundled file.
    if "/" not in t:
        for p in files:
            if p.rsplit("/", 1)[-1].lower() == low:
                return "tail"
    return "missing"
