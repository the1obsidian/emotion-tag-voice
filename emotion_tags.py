"""Emotion-tag layer for clone-H (Chatterbox). $0, no model load.

Christopher writes ElevenLabs-style tags in scripts; this module translates
them to what our local engines actually understand and routes each segment:

- Reaction tags ([laugh], [sigh], ...) are NATIVE to Chatterbox Turbo
  (ResembleAI/chatterbox-turbo, MIT). Route those segments to Turbo with the
  same clone-H reference slice.
- Delivery tags ([excited], [warmly], ...) have NO documented equivalent.
  Turbo's tokenizer contains 10 extra style tokens ([happy], [angry],
  [whispering], ...) but Resemble only documents the 9 reactions, so the
  style tokens are EXPERIMENTAL until our A/B test proves they do something.
  Default: delivery-only segments stay on standard clone-H (the known voice)
  with per-segment exaggeration/cfg/temperature settings.
- Unknown tags are STRIPPED and reported, never passed through: both engines
  would otherwise read them aloud as words.

Usage:
    python3 emotion_tags.py "[excited] We did it. [laughs] Told you."
    python3 emotion_tags.py --experimental-delivery "[whispers] Listen."
"""
import argparse
import json
import re
import sys

# Documented native to Chatterbox Turbo (demo buttons / NVIDIA model card).
NATIVE_REACTIONS = {
    "clear throat", "sigh", "shush", "cough", "groan",
    "sniff", "gasp", "chuckle", "laugh",
}

# In Turbo's tokenizer (50276 = 50257 GPT-2 + 19), not documented by
# Resemble as working controls. A/B test before trusting.
EXPERIMENTAL_DELIVERY = {
    "angry", "fear", "surprised", "whispering", "advertisement",
    "dramatic", "narration", "crying", "happy", "sarcastic",
}

# ElevenLabs spelling -> Turbo native spelling.
ALIASES = {
    "laughs": "laugh", "laughing": "laugh",
    "chuckles": "chuckle", "chuckling": "chuckle", "giggles": "chuckle",
    "sighs": "sigh", "sighing": "sigh", "exhales": "sigh",
    "gasps": "gasp", "coughs": "cough", "groans": "groan",
    "sniffs": "sniff", "shushes": "shush",
    "clears throat": "clear throat", "clearing throat": "clear throat",
    "whispers": "whispering", "whisper": "whispering", "whispered": "whispering",
}

# Delivery tags with no native token -> standard clone-H segment settings.
# Baseline clone-H defaults: temperature 0.8, cfg_weight 0.5, exaggeration 0.5
# (approved recipe for serious narration: exaggeration 0.30). Lower cfg =
# more expressive/less reference-locked; higher exaggeration = more emotive.
# These are starting points for the A/B test, not proven values.
DELIVERY_FALLBACK = {
    "excited":    dict(exaggeration=0.75, cfg_weight=0.35, temperature=0.85),
    "happy":      dict(exaggeration=0.65, cfg_weight=0.40, temperature=0.80),
    "warmly":     dict(exaggeration=0.55, cfg_weight=0.45, temperature=0.75),
    "curious":    dict(exaggeration=0.55, cfg_weight=0.45, temperature=0.80),
    "thoughtful": dict(exaggeration=0.35, cfg_weight=0.50, temperature=0.70),
    "serious":    dict(exaggeration=0.30, cfg_weight=0.50, temperature=0.75),
    "sad":        dict(exaggeration=0.40, cfg_weight=0.45, temperature=0.70),
    "angry":      dict(exaggeration=0.80, cfg_weight=0.30, temperature=0.85),
    "sarcastic":  dict(exaggeration=0.65, cfg_weight=0.35, temperature=0.85),
    "surprised":  dict(exaggeration=0.70, cfg_weight=0.35, temperature=0.85),
    "dramatic":   dict(exaggeration=0.75, cfg_weight=0.35, temperature=0.80),
    "whispering": dict(exaggeration=0.30, cfg_weight=0.60, temperature=0.65),
    "narration":  dict(exaggeration=0.30, cfg_weight=0.50, temperature=0.80),
}

TAG_RE = re.compile(r"\[([^\[\]]{1,40})\]")


def _norm(tag: str) -> str:
    return " ".join(tag.strip().lower().split())


def translate(text: str, experimental_delivery: bool = False) -> dict:
    """Return {segments: [...], stripped: [...]} for one script chunk.

    Each segment: {engine: 'turbo'|'standard', text, tags, settings?}
    Reaction tags stay inline in Turbo text (exact lowercase spelling).
    Delivery tags are removed from text and become segment settings
    (or stay inline as experimental Turbo tokens if requested).
    A delivery tag starts a new segment that runs until the next
    delivery tag or end of text.
    """
    stripped = []
    # Split into (delivery_tag_or_None, raw_text) pieces.
    pieces = []
    current_delivery = None
    pos = 0
    buf = []

    def flush():
        if buf:
            pieces.append((current_delivery, "".join(buf)))
            buf.clear()

    for m in TAG_RE.finditer(text):
        tag = _norm(m.group(1))
        tag = ALIASES.get(tag, tag)
        if tag in NATIVE_REACTIONS:
            buf.append(text[pos:m.start()])
            buf.append(f"[{tag}]")
        elif tag in EXPERIMENTAL_DELIVERY or tag in DELIVERY_FALLBACK:
            buf.append(text[pos:m.start()])
            flush()
            current_delivery = tag
        else:
            buf.append(text[pos:m.start()])
            stripped.append(m.group(1))
        pos = m.end()
    buf.append(text[pos:])
    flush()

    segments = []
    for delivery, raw in pieces:
        clean = " ".join(raw.split()).strip()
        if not clean:
            continue
        reactions = [t for t in TAG_RE.findall(clean) if _norm(t) in NATIVE_REACTIONS]
        if reactions:
            seg_text = clean
            if experimental_delivery and delivery in EXPERIMENTAL_DELIVERY:
                seg_text = f"[{delivery}] {clean}"
            segments.append({
                "engine": "turbo", "text": seg_text,
                "reaction_tags": reactions, "delivery_tag": delivery,
            })
        elif experimental_delivery and delivery in EXPERIMENTAL_DELIVERY:
            segments.append({
                "engine": "turbo", "text": f"[{delivery}] {clean}",
                "reaction_tags": [], "delivery_tag": delivery,
                "experimental": True,
            })
        else:
            seg = {
                "engine": "standard", "text": clean,
                "reaction_tags": [], "delivery_tag": delivery,
            }
            if delivery in DELIVERY_FALLBACK:
                seg["settings"] = DELIVERY_FALLBACK[delivery]
            segments.append(seg)
    return {"segments": segments, "stripped_unknown_tags": stripped}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("text")
    ap.add_argument("--experimental-delivery", action="store_true",
                    help="keep delivery tags as Turbo style tokens (unproven)")
    args = ap.parse_args()
    print(json.dumps(translate(args.text, args.experimental_delivery), indent=2))
