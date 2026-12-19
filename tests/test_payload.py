"""Unit tests for the shared payload builder (B2 lang, B3 presets, C1 image)."""
from __future__ import annotations

from custom_components.peek_it_ha.payload import (
    _legacy_simple_elements,
    build_notify_payload,
    build_save_template_payload,
    build_tts_payload,
    sanitize_element,
)


def test_simple_mode_unchanged_without_presets() -> None:
    """No preset field → byte-for-byte the legacy box/message/title elements."""
    payload = build_notify_payload({}, "1.2.3.4", message="Hello", title="Hi")
    assert payload["elements"] == _legacy_simple_elements("Hello", "Hi")
    assert [e["type"] for e in payload["elements"]] == ["box", "message", "title"]


def test_tts_payload_default_lang() -> None:
    assert build_tts_payload({"text": "hi"}, default_lang="fr")["lang"] == "fr"
    assert (
        build_tts_payload({"text": "hi", "lang": "de"}, default_lang="fr")["lang"]
        == "de"
    )


def test_notify_tts_default_lang_injected() -> None:
    """ttsLang defaults to the HA language only when tts is present and unset."""
    p = build_notify_payload(
        {"tts": "bonjour"}, "1.2.3.4", message="x", default_tts_lang="fr"
    )
    assert p["ttsLang"] == "fr"

    p2 = build_notify_payload(
        {"tts": "bonjour", "ttsLang": "de"}, "1.2.3.4", message="x",
        default_tts_lang="fr",
    )
    assert p2["ttsLang"] == "de"

    p3 = build_notify_payload({}, "1.2.3.4", message="x", default_tts_lang="fr")
    assert "ttsLang" not in p3


def test_presets_level_adds_icon_and_accent() -> None:
    payload = build_notify_payload({"level": "warning"}, "1.2.3.4", message="Careful")
    icon = next(e for e in payload["elements"] if e["type"] == "text")
    assert icon["content"] == "mdi:alert"
    assert icon["style"]["color"] == "#FFB300"


def test_presets_position_moves_box() -> None:
    payload = build_notify_payload({"position": "top"}, "1.2.3.4", message="Top")
    box = next(e for e in payload["elements"] if e["type"] == "box")
    assert box["style"]["top"] == 18.0


def test_color_overrides_level_accent() -> None:
    payload = build_notify_payload(
        {"level": "info", "color": "#ABCDEF"}, "1.2.3.4", message="x", title="T"
    )
    title = next(e for e in payload["elements"] if e["type"] == "title")
    assert title["style"]["color"] == "#ABCDEF"


def test_image_url_adds_image_element() -> None:
    payload = build_notify_payload(
        {"image_url": "http://x/y.jpg", "image_fit": "cover"},
        "1.2.3.4", message="Visitor",
    )
    img = next(e for e in payload["elements"] if e["type"] == "image")
    assert img["content"] == "http://x/y.jpg"
    assert img["style"]["fit"] == "cover"


def test_image_only_without_message() -> None:
    """image_url alone (no message) still produces an image, no message box."""
    payload = build_notify_payload(
        {"image_url": "http://x/y.jpg"}, "1.2.3.4", message=None
    )
    types = [e["type"] for e in payload["elements"]]
    assert "image" in types
    assert "message" not in types and "box" not in types


def test_sanitize_preserves_image_fit() -> None:
    """The entity path (sanitize=True) keeps style.fit on image elements."""
    payload = build_notify_payload(
        {"image_url": "http://x/y.jpg", "image_fit": "cover"},
        "1.2.3.4", message="x", sanitize=True,
    )
    img = next(e for e in payload["elements"] if e["type"] == "image")
    assert img["style"]["fit"] == "cover"


def test_save_template_payload_sanitizes_and_defaults() -> None:
    """id/name/overwrite passthrough + each element forced through sanitize."""
    payload = build_save_template_payload({
        "template_id": "doorbell",
        "name": "Doorbell",
        "elements": [{"type": "rect", "style": {"left": "5"}}],
    })
    assert payload["id"] == "doorbell"
    assert payload["name"] == "Doorbell"
    assert payload["overwrite"] is True
    assert payload["source"] == "HA"
    # sanitize_element forces Java types (left coerced to float).
    assert payload["elements"][0]["type"] == "rect"
    assert payload["elements"][0]["style"]["left"] == 5.0


def test_save_template_payload_omits_name_and_honours_overwrite() -> None:
    """No name → key absent ; overwrite=False passed through."""
    payload = build_save_template_payload(
        {"template_id": "t1", "overwrite": False}
    )
    assert "name" not in payload
    assert payload["overwrite"] is False
    assert payload["elements"] == []


def test_sanitize_does_not_invent_size_nor_bgcolor() -> None:
    """Absent stays absent: the app then picks a default fitting the widget.

    A gauge sizes its number from its diameter and a bar gets a grey track,
    but only when the payload carries no ``size`` / ``bgColor`` at all.
    """
    style = sanitize_element({"type": "gauge", "content": "72"})["style"]
    assert "size" not in style
    assert "bgColor" not in style

    # Explicit values still win, types still forced.
    style = sanitize_element({
        "type": "gauge", "style": {"size": "34", "bgColor": "#00000000"},
    })["style"]
    assert style["size"] == 34
    assert style["bgColor"] == "#00000000"


def test_save_template_keeps_everything_the_designer_exports() -> None:
    """Nothing the Designer puts in its JSON may be lost on the way to the TV."""
    button = {
        "type": "button", "content": "Lights", "icon": "mdi:lightbulb",
        "action": "lights", "focusable": True, "directFocus": True,
        "service": "light.toggle", "entity_id": "light.salon",
        "service_data": {"brightness": 128},
        "style": {
            "gradientColors": ["#0F62FE", "#8A3FFC"], "gradientType": "linear",
            "gradientAngle": 90, "radiusTL": 12, "radiusTR": 0,
            "radiusBR": 12, "radiusBL": -1, "scaleX": 1.2, "scaleY": 0.8,
            "animation": "pulse", "animationEasing": "ease_in",
            "animationLoop": False, "angle": 45,
        },
    }
    gauge = {
        "type": "gauge", "content": "{{battery}}",
        "style": {"gaugeShape": "arc", "gaugeShowValue": False},
    }
    bar = {"type": "bar", "content": "64", "style": {"barOrientation": "vertical"}}
    hidden = {"type": "text", "content": "Draft", "disabled": True, "style": {}}
    confetti = {"type": "confetti", "preset": "parade", "colors": ["#FCE18A"]}
    sources = [button, gauge, bar, hidden, confetti]

    saved = build_save_template_payload(
        {"template_id": "t1", "elements": sources}
    )["elements"]

    for source, element in zip(sources, saved, strict=True):
        for key, value in source.items():
            if key != "style":
                assert element[key] == value, key
        for key, value in source.get("style", {}).items():
            assert element["style"][key] == value, key


def test_sanitize_treats_null_as_absent() -> None:
    """A YAML key left empty falls back to the default, not to ``"None"``."""
    element = sanitize_element({
        "type": "gauge", "content": None, "icon": None,
        "style": {"size": None, "color": None, "gaugeShape": None},
    })
    assert element["content"] == ""
    assert "icon" not in element
    assert element["style"]["color"] == "#FFFFFF"
    assert "size" not in element["style"]
    assert "gaugeShape" not in element["style"]

    assert sanitize_element({"type": "box", "style": None})["style"]["width"] == 10.0
