"""Unit tests for emotion_tags.translate — no model, no audio."""
from emotion_tags import translate


def test_eleven_reaction_alias_routes_to_turbo():
    r = translate("We actually did it. [laughs] I told you it would work.")
    assert r["stripped_unknown_tags"] == []
    assert len(r["segments"]) == 1
    seg = r["segments"][0]
    assert seg["engine"] == "turbo"
    assert "[laugh]" in seg["text"] and "[laughs]" not in seg["text"]


def test_delivery_tag_becomes_standard_settings():
    r = translate("[excited] This changes everything for the channel.")
    seg = r["segments"][0]
    assert seg["engine"] == "standard"
    assert seg["delivery_tag"] == "excited"
    assert seg["settings"]["exaggeration"] > 0.5
    assert "[excited]" not in seg["text"]


def test_unknown_tag_stripped_never_spoken():
    r = translate("[warmly] Welcome back. [teleports] Anyway, the news.")
    assert r["stripped_unknown_tags"] == ["teleports"]
    assert all("teleports" not in s["text"] for s in r["segments"])


def test_delivery_switch_splits_segments():
    r = translate("[serious] Here is the fact. [excited] And here is why it matters!")
    assert [s["delivery_tag"] for s in r["segments"]] == ["serious", "excited"]
    assert r["segments"][0]["settings"]["exaggeration"] == 0.30


def test_whispers_alias_and_experimental_mode():
    r = translate("[whispers] I should not be telling you this.")
    assert r["segments"][0]["engine"] == "standard"  # safe default
    r2 = translate("[whispers] I should not be telling you this.",
                   experimental_delivery=True)
    assert r2["segments"][0]["engine"] == "turbo"
    assert r2["segments"][0]["text"].startswith("[whispering]")


def test_plain_text_untouched_standard():
    r = translate("Plain narration, no tags at all.")
    assert r["segments"] == [{
        "engine": "standard", "text": "Plain narration, no tags at all.",
        "reaction_tags": [], "delivery_tag": None,
    }]


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("ALL PASS")
