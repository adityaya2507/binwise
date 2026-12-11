"""Camera-first home screen: one prominent 'Scan an item' action, with Search, Barcode and Voice as alternatives."""

import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
LANGS = ("en", "es", "zh", "hi", "mr", "bn", "ar", "fr", "ko", "ru", "ht")


def _scan_panel() -> str:
    html = (FRONTEND / "index.html").read_text()
    start = html.index('<section id="tab-scan"')
    return html[start:html.index("</section>", start)]


def test_scan_an_item_is_the_main_action_and_alternatives_follow():
    panel = _scan_panel()
    cta = re.search(r'<button id="cameraBtn"[^>]*class="([^"]+)"[^>]*>.*?data-i18n="(\w+)"', panel, re.S)
    assert cta and "primary" in cta.group(1) and "scan-cta" in cta.group(1) and cta.group(2) == "scan_item"
    alt = panel[panel.index('class="alt-row"'):]
    ids = re.findall(r'<button id="(\w+)"', alt[:alt.index("</div>")])
    assert ids == ["searchAltBtn", "barcodeBtn", "voiceBtn"]
    assert panel.index('id="cameraBtn"') < panel.index('class="alt-row"') < panel.index('id="scanForm"')
    assert "📸" not in panel  # vector icons, not emoji


def test_search_alternative_opens_the_guide():
    main = (FRONTEND / "js" / "main.js").read_text()
    block = main[main.index('$("searchAltBtn")'):][:400]
    assert 'selectTab($("t-guide"))' in block and 'focus()' in block


def test_new_home_strings_exist_in_every_language():
    i18n = (FRONTEND / "js" / "i18n.js").read_text()
    for lang in LANGS:
        start = i18n.index(f"\n  {lang}: {{\n")
        block = i18n[start:i18n.index("\n  },", start)]
        for key in ("scan_item", "alt_search", "alt_ways"):
            assert f"{key}:" in block, (lang, key)
