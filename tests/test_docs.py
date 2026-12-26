"""Links in the pages a reader starts from lead somewhere."""
from __future__ import annotations

import re

import pytest

from pipeline.config import DOCS, ROOT

PAGES = [ROOT / "README.md", *sorted(DOCS.rglob("*.md")), ROOT / "dashboards" / "powerbi" / "build_guide.md"]


def anchors(text: str) -> set[str]:
    """The ids GitHub gives headings: lower case, punctuation dropped, spaces to hyphens."""
    found = set()
    for heading in re.findall(r"^#{1,6} +(.+?) *$", text, flags=re.M):
        found.add(re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-"))
    return found


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_every_relative_link_resolves(page):
    text = re.sub(r"```.*?```", "", page.read_text(), flags=re.S)
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"(https?|mailto):", target):
            continue
        path, _, anchor = target.partition("#")
        destination = (page.parent / path).resolve() if path else page
        assert destination.exists(), f"{target} does not exist"
        if anchor and destination.suffix == ".md":
            assert anchor in anchors(destination.read_text()), f"{target}: no such heading"
