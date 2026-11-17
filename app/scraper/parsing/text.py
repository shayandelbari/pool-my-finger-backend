"""The parts of the page a person has to read: alerts and free-text sections."""

from bs4 import BeautifulSoup, NavigableString, Tag

from app.scraper.parsing.model import ParsedAlert

# Section ids on montreal.ca place pages -> the name we give them.
SECTIONS = {"description": "description", "tarifs": "fees", "regles": "rules"}
_BLOCKS = {"p", "div", "li", "ul", "ol", "br", "h3", "h4", "h5", "tr", "table"}


def parse_alerts(soup: BeautifulSoup) -> list[ParsedAlert]:
    alerts = []
    for box in soup.select("div.alert.alert-warning, div.alert.alert-info"):
        if box.find_parent("form") or box.find_parent(class_="feedback-form-container"):
            continue  # the page's own feedback widget
        heading = box.select_one(".alert-heading")
        heading_text = _inline(heading) if heading else ""
        body = _inline(box)
        if heading_text and body.startswith(heading_text):
            body = body[len(heading_text) :].strip()
        if heading_text or body:
            alerts.append(
                ParsedAlert(heading=heading_text or body, text=body if heading_text else "")
            )
    return alerts


def parse_free_text(soup: BeautifulSoup) -> dict[str, str]:
    """Free-text sections by name, in page order. Empty sections are left out."""
    found: dict[str, str] = {}
    # A note written above a timetable ("Le bain libre pour les 9 ans et moins...").
    for section in soup.select("section.template-section"):
        if section.select_one("div.wrapper-complex") is None:
            continue
        heading = section.find("h2")
        name = _inline(heading) if heading else "schedule"
        note = _readable(section, skip_classes={"wrapper-complex"}, skip_tags={"h2"})
        if note:
            found[f"note above {name!r} schedule"] = note
    for section_id, name in SECTIONS.items():
        section = soup.find("section", id=section_id)
        if section is not None and (text := _readable(section, skip_tags={"h2"})):
            found[name] = text
    return found


def _readable(
    root: Tag, skip_classes: set[str] | None = None, skip_tags: set[str] | None = None
) -> str:
    """Text with one line per block element, and external link targets kept in brackets."""
    pieces: list[str] = []

    def walk(node: Tag) -> None:
        for child in node.children:
            if isinstance(child, NavigableString):
                pieces.append(str(child))
            elif isinstance(child, Tag):
                if child.name in ("script", "style", "svg", "button") or child.name in (
                    skip_tags or ()
                ):
                    continue
                if skip_classes and skip_classes & set(child.get("class") or []):
                    continue
                block = child.name in _BLOCKS
                if block:
                    pieces.append("\n")
                walk(child)
                href = child.get("href", "") if child.name == "a" else ""
                if href.startswith("http") and "montreal.ca" not in href:
                    pieces.append(f" ({href})")  # e.g. a schedule published on another site
                if block:
                    pieces.append("\n")

    walk(root)
    lines = (" ".join(line.split()) for line in "".join(pieces).splitlines())
    return "\n".join(line for line in lines if line)


def _inline(tag: Tag) -> str:
    return " ".join(tag.get_text(" ", strip=True).split())
