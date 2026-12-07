"""Command line: index / make / posted."""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

from . import ai, curate
from .bank import Bank
from .beats import plan_cuts
from .render import render


def cmd_index(args) -> None:
    bank = Bank(args.bank)
    new, removed = bank.scan()
    print(f"{len(bank.items)} shots in bank ({len(new)} new/changed, {removed} removed)")
    if args.tags:
        n = bank.import_tags(args.tags, overwrite=args.retag)
        print(f"Imported tags for {n} shots from {args.tags}")
    if args.ai:
        todo = [it for it in bank.items.values() if args.retag or not it.tags]
        print(f"Tagging {len(todo)} shots with Claude ({ai.TAG_MODEL})...")
        for k, it in enumerate(todo, 1):
            try:
                ai.tag(it, bank)
                print(f"  [{k}/{len(todo)}] {it.path}: {', '.join(it.tags)}")
            except Exception as e:
                print(f"  [{k}/{len(todo)}] {it.path}: failed ({e})")
            if k % 10 == 0:
                bank.save()  # don't lose progress on long runs
    bank.save()
    print(f"Index saved to {bank.index_file}")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:30] or "reel"


def cmd_make(args) -> None:
    bank = Bank(args.bank)
    if not bank.items:
        sys.exit("Empty index. Run `python -m autoreels index <bank>` first.")
    use_ai = args.ai
    if use_ai and not ai.available():
        sys.exit("--ai needs ANTHROPIC_API_KEY.")

    plan = plan_cuts(args.music, args.start, args.duration, args.shot, args.beats_per_shot)
    n = len(plan.cuts)
    bpm = f"{plan.tempo:.0f} BPM, cut every {plan.beats_per_shot} beat(s)" if plan.tempo else "no clear beat"
    print(f"Music: {bpm} -> {n} shots, {plan.duration:.1f}s")

    out_root = Path(args.out)
    taken: set[str] = set()
    for v in range(args.variants):
        seed = (args.seed if args.seed is not None else int(time.time())) + v
        rng = random.Random(seed)
        captions, why = [], ""
        if use_ai:
            pool = curate.candidates(bank, args.vibe, args.allow_reuse, taken, limit=max(80, 4 * n), rng=rng)
            if len(pool) < n:
                sys.exit(f"Only {len(pool)} shots available for {n} cuts.")
            shots, captions, why = ai.curate(pool, args.vibe, n, args.captions)
            if len(shots) < n:  # model returned too few: top up locally
                extra = [it for it in pool if it not in shots][: n - len(shots)]
                shots += extra
        else:
            shots = curate.select(bank, n, args.vibe, args.order, args.allow_reuse, taken, rng)
            if args.captions:
                print("  (captions need --ai; skipping)")
        taken |= {s.path for s in shots}

        out_dir = out_root / f"{time.strftime('%Y%m%d-%H%M%S')}_{_slug(args.vibe)}_v{v + 1}"
        print(f"Rendering variant {v + 1}/{args.variants} -> {out_dir}")
        render(bank, shots, plan.cuts, args.music, args.start, out_dir, captions, args.fps, seed)
        meta = {
            "music": str(Path(args.music).resolve()),
            "music_start_s": args.start,
            "tempo_bpm": round(plan.tempo, 1),
            "vibe": args.vibe,
            "curator": "claude" if use_ai else f"local/{args.order}",
            "why": why,
            "captions": captions,
            "shots": [{"path": s.path, "start": round(a, 3), "end": round(b, 3), "tags": s.tags}
                      for s, (a, b) in zip(shots, plan.cuts)],
            "bank": str(bank.root),
        }
        (out_dir / "plan.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
        if why:
            print(f"  curator: {why}")
        for c in captions:
            print(f"  caption: {c}")
    print("\nDone. Pick a draft, post reel_silent.mp4 with the same song in the Instagram app "
          f"(starting at {args.start:.0f}s), then run `python -m autoreels posted <draft folder>`.")


def cmd_posted(args) -> None:
    meta = json.loads((Path(args.draft) / "plan.json").read_text(encoding="utf-8"))
    bank = Bank(meta["bank"])
    paths = [s["path"] for s in meta["shots"]]
    bank.mark_used(paths)
    bank.save()
    print(f"Marked {len(paths)} shots as used; they won't be picked again unless --allow-reuse.")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="autoreels", description="AI-assisted Instagram reels from a photo bank.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("index", help="scan the photo bank (and optionally tag it with Claude)")
    pi.add_argument("bank", help="folder with your photos and videos")
    pi.add_argument("--ai", action="store_true", help="describe/tag each shot with Claude")
    pi.add_argument("--tags", help="JSON file with ready-made tags keyed by path inside the bank "
                                   "(e.g. data/tags.json, made by Claude in chat)")
    pi.add_argument("--retag", action="store_true", help="re-tag shots that already have tags")
    pi.set_defaults(func=cmd_index)

    pm = sub.add_parser("make", help="build reel drafts cut to the beat of a song")
    pm.add_argument("bank")
    pm.add_argument("--music", required=True, help="audio file (mp3/wav/m4a)")
    pm.add_argument("--start", type=float, default=0.0, help="where in the song the reel starts (s)")
    pm.add_argument("--duration", type=float, default=15.0, help="reel length (s)")
    pm.add_argument("--shot", type=float, default=0.8, help="target seconds per shot")
    pm.add_argument("--beats-per-shot", type=int, default=None, help="force N beats per shot")
    pm.add_argument("--vibe", default="", help='e.g. "fim de tarde melancólico", "caos urbano"')
    pm.add_argument("--order", choices=["flow", "contrast", "random"], default="flow",
                    help="shot ordering without --ai")
    pm.add_argument("--ai", action="store_true", help="let Claude pick and order the shots")
    pm.add_argument("--captions", type=int, default=0, help="N on-screen text lines (needs --ai)")
    pm.add_argument("--variants", type=int, default=1, help="how many different drafts to make")
    pm.add_argument("--allow-reuse", action="store_true", help="allow shots already posted")
    pm.add_argument("--seed", type=int, default=None)
    pm.add_argument("--fps", type=int, default=30)
    pm.add_argument("--out", default="drafts")
    pm.set_defaults(func=cmd_make)

    pp = sub.add_parser("posted", help="mark a draft's shots as used after you post it")
    pp.add_argument("draft", help="draft folder (contains plan.json)")
    pp.set_defaults(func=cmd_posted)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
