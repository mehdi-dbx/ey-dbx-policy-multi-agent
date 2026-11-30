"""The canvas cannot drift from the code: card ids, code locations and node names are tied."""

import re
from pathlib import Path

from agent.events import NODES

ROOT = Path(__file__).parent.parent
CARDS_JS = (ROOT / "ui" / "cards.js").read_text()


def _cards() -> list[dict]:
    cards = []
    for block in re.findall(r"\{ id: \"[^}]+\}", CARDS_JS, flags=re.S):
        if "band:" not in block:
            continue  # a band definition, not a card
        card = {"id": re.search(r'id: "([^"]+)"', block).group(1)}
        code = re.search(r'code: "([^"]+)"', block)
        card["code"] = code.group(1) if code else None
        card["built"] = "built: true" in block
        cards.append(card)
    return cards


def test_built_card_ids_equal_event_nodes():
    built = {card["id"] for card in _cards() if card["built"]}
    assert built == set(NODES)


def test_cards_not_built_have_no_code_location():
    off = [card for card in _cards() if not card["built"]]
    assert {card["id"] for card in off} == {
        "approval_assistant", "approval_workflows", "exception_repo", "ingestion"}
    assert all(card["code"] is None for card in off)


def test_card_code_locations_exist():
    for card in _cards():
        if not card["built"]:
            continue
        path, _, function = card["code"].partition(" · ")
        source = (ROOT / path).read_text()
        pattern = rf"(def|function)\s+{re.escape(function)}\s*\("
        assert re.search(pattern, source), f"{card['id']}: {function} not found in {path}"


def test_every_edge_joins_two_built_cards():
    built = {card["id"] for card in _cards() if card["built"]}
    edges = re.findall(r'\["([a-z_]+)", "([a-z_]+)"\]', CARDS_JS)
    assert edges
    for src, dst in edges:
        assert src in built and dst in built


def test_page_loads_canvas_assets_and_has_example_chips():
    page = (ROOT / "ui" / "index.html").read_text()
    for asset in ("canvas.css", "cards.js", "canvas.js", "app.js"):
        assert asset in page
    assert page.index("cards.js") < page.index("canvas.js") < page.index("app.js")
    assert page.count("data-prompt=") == 5
    assert 'id="zella-button"' in page and 'id="canvas"' in page
