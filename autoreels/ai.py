"""Optional Claude-powered steps: tagging photos and curating a reel.

Needs ``ANTHROPIC_API_KEY``. Everything else in the project works without it.
Models can be overridden with AUTOREELS_TAG_MODEL / AUTOREELS_CURATE_MODEL.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re

from .bank import Bank, Item, preview

TAG_MODEL = os.getenv("AUTOREELS_TAG_MODEL", "claude-haiku-5-5")
CURATE_MODEL = os.getenv("AUTOREELS_CURATE_MODEL", "claude-sonnet-5-5")


def available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def _client():
    try:
        import anthropic
    except ImportError as e:  # pragma: no cover
        raise SystemExit("pip install anthropic") from e
    if not available():
        raise SystemExit("Set ANTHROPIC_API_KEY to use the AI steps (or run without --ai).")
    return anthropic.Anthropic()


def _text(msg) -> str:
    """Text of a reply. Current models think first, so content[0] may be a thinking block."""
    return "".join(b.text for b in msg.content if b.type == "text")


def _json(text: str):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"no JSON in model reply: {text[:200]}")
    return json.loads(m.group(0))


TAG_PROMPT = """You are cataloguing a personal photo bank used for aesthetic Instagram edits.
Describe this {kind} for a video editor who will pick shots by feeling, not by subject.

Reply with JSON only:
{{"description": "<one short sentence, concrete>",
  "tags": ["<6-10 lowercase tags: subject, setting, mood/feeling, light, colour, composition>"],
  "energy": <0.0 calm/still .. 1.0 chaotic/busy>}}"""


def tag(item: Item, bank: Bank) -> None:
    """Fill description/tags/energy on ``item`` in place."""
    img = preview(item, bank, 768)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    msg = _client().messages.create(
        model=TAG_MODEL,
        max_tokens=2000,  # room for the model's thinking before the JSON
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.b64encode(buf.getvalue()).decode()}},
                {"type": "text", "text": TAG_PROMPT.format(
                    kind="video (middle frame shown)" if item.kind == "video" else "photo")},
            ],
        }],
    )
    data = _json(_text(msg))
    item.description = str(data.get("description", "")).strip()
    item.tags = [str(t).lower().strip() for t in data.get("tags", [])][:12]
    e = data.get("energy")
    item.energy = float(e) if isinstance(e, (int, float)) else None


CURATE_PROMPT = """You are the editor of a personal Instagram account whose style is
"muito nada a ver": random, unrelated everyday shots that, put together with a song,
create a mood. Contrast and odd juxtapositions are welcome; repetitive shots are not.

Vibe for this reel: {vibe}
Shots needed: {n}
{captions_rule}
Catalogue (id | kind | tags | description):
{catalogue}

Pick exactly {n} distinct ids and put them in the order they should appear, building
some arc (e.g. calm -> busy -> quiet ending). Reply with JSON only:
{{"order": [<ids>], "why": "<one sentence>"{captions_field}}}"""


def curate(candidates: list[Item], vibe: str, n: int, captions: int = 0) -> tuple[list[Item], list[str], str]:
    """Ask Claude to pick and order ``n`` shots. Returns (items, captions, reasoning)."""
    lines = [f"{i} | {it.kind} | {', '.join(it.tags) or '-'} | {it.description or it.path}"
             for i, it in enumerate(candidates)]
    cap_rule = (f"Also write {captions} very short on-screen lines (max 8 words each, in Brazilian "
                "Portuguese, lowercase, dry/absurd humour or melancholic, exurb1a-like) that read as one "
                "tiny thought across the reel.\n") if captions else ""
    cap_field = ', "captions": [<strings>]' if captions else ""
    msg = _client().messages.create(
        model=CURATE_MODEL,
        max_tokens=8000,  # room for the model's thinking before the JSON
        messages=[{"role": "user", "content": CURATE_PROMPT.format(
            vibe=vibe or "surprise me", n=n, catalogue="\n".join(lines),
            captions_rule=cap_rule, captions_field=cap_field)}],
    )
    data = _json(_text(msg))
    picked, seen = [], set()
    for i in data.get("order", []):
        if isinstance(i, int) and 0 <= i < len(candidates) and i not in seen:
            seen.add(i)
            picked.append(candidates[i])
    return picked[:n], [str(c) for c in data.get("captions", [])][:captions], str(data.get("why", ""))
