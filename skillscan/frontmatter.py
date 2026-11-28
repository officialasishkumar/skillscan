"""Split a SKILL.md into front matter and body, and check the metadata rules.

The rules come from two published specifications (checked 28 Nov 2026):

* agentskills.io/specification: ``name`` 1-64 characters of ``a-z``, ``0-9``
  and ``-``, no leading, trailing or doubled hyphen, equal to the parent
  directory name; ``description`` 1-1024 characters; metadata about 100
  tokens; body under 5,000 tokens; file under 500 lines.
* Anthropic's Agent Skills overview (platform.claude.com): the same name and
  description limits, plus no XML tags and no reserved words ``anthropic``
  or ``claude`` in ``name``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import yaml

NAME_MAX = 64
DESCRIPTION_MAX = 1024
BODY_TOKENS_RECOMMENDED = 5000
FILE_LINES_RECOMMENDED = 500
METADATA_TOKENS_NOMINAL = 100
# Claude Code truncates description + when_to_use in its skill listing.
CLAUDE_CODE_LISTING_ENTRY_CAP = 1536

_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_XML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9_.:-]*(\s[^<>]*)?/?>")
_RESERVED = ("anthropic", "claude")
_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


@dataclass
class SplitResult:
    has_frontmatter: bool
    frontmatter: str
    body: str
    body_start_line: int  # 1-based line number of the first body line


def split(content: str) -> SplitResult:
    """Separate a leading ``---`` YAML block from the Markdown body.

    A front matter block must start on the first non-blank line (a UTF-8 BOM
    is ignored) and end with a line that is exactly ``---`` or ``...``.
    """
    text = content.lstrip("﻿")
    lines = text.split("\n")
    i = 0
    while i < len(lines) and lines[i].strip() == "":
        i += 1
    if i >= len(lines) or lines[i].rstrip("\r").rstrip() != "---":
        return SplitResult(False, "", text, 1)
    for j in range(i + 1, len(lines)):
        if lines[j].rstrip("\r").rstrip() in ("---", "..."):
            fm = "\n".join(lines[i + 1 : j])
            body = "\n".join(lines[j + 1 :])
            return SplitResult(True, fm, body, j + 2)
    return SplitResult(False, "", text, 1)


@dataclass
class Metadata:
    parsed: bool
    name: str | None = None
    description: str | None = None
    keys: list[str] = field(default_factory=list)
    error: str | None = None


def parse(frontmatter: str) -> Metadata:
    """Parse the front matter with a YAML safe loader."""
    try:
        data = yaml.load(frontmatter, Loader=_Loader) if frontmatter.strip() else None
    except yaml.YAMLError as exc:
        return Metadata(False, error=type(exc).__name__)
    if not isinstance(data, dict):
        return Metadata(False, error="not-a-mapping")

    def as_text(v):
        if v is None:
            return None
        if isinstance(v, (str, int, float, bool)):
            return str(v)
        return None  # lists or maps are not valid values for these fields

    return Metadata(
        True,
        name=as_text(data.get("name")),
        description=as_text(data.get("description")),
        keys=[str(k) for k in data.keys()],
    )


def name_problems(name: str | None, parent_dir: str | None) -> list[str]:
    """Return the rule ids a ``name`` value breaks (empty list: valid)."""
    if name is None or name == "":
        return ["name-missing"]
    out = []
    if len(name) > NAME_MAX:
        out.append("name-too-long")
    if not _NAME_RE.match(name):
        out.append("name-charset")
    if any(w in name.lower() for w in _RESERVED):
        out.append("name-reserved-word")
    if _XML_TAG_RE.search(name):
        out.append("name-xml-tag")
    if parent_dir is not None and name != parent_dir:
        out.append("name-dir-mismatch")
    return out


def description_problems(description: str | None) -> list[str]:
    if description is None or description.strip() == "":
        return ["description-missing"]
    out = []
    if len(description) > DESCRIPTION_MAX:
        out.append("description-too-long")
    if _XML_TAG_RE.search(description):
        out.append("description-xml-tag")
    return out


def parent_dir(path: str) -> str | None:
    parts = path.split("/")
    return parts[-2] if len(parts) >= 2 else None
