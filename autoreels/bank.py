"""Photo bank: scanning, local visual features and the persistent index.

The index lives in ``<bank>/.autoreels/index.json`` so it travels with the
photos. Each entry is keyed by the file's path relative to the bank.
"""

from __future__ import annotations

import colorsys
import json
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
VIDEO_EXT = {".mp4", ".mov", ".m4v"}

try:  # iPhone photos
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover - optional
    IMAGE_EXT -= {".heic", ".heif"}

RAW_EXT = {".nef", ".cr2", ".cr3", ".arw", ".dng", ".raf", ".orf", ".rw2"}
try:  # camera RAW files (pip install rawpy)
    import rawpy

    IMAGE_EXT |= RAW_EXT
except ImportError:  # pragma: no cover - optional
    rawpy = None


@dataclass
class Item:
    path: str  # relative to bank root
    kind: str  # "image" | "video"
    mtime: float
    width: int
    height: int
    duration: float = 0.0  # videos only
    brightness: float = 0.0  # 0..1
    saturation: float = 0.0  # 0..1
    hue: float = 0.0  # 0..1, dominant hue
    # filled by the AI tagger (optional)
    description: str = ""
    tags: list[str] = field(default_factory=list)
    energy: float | None = None  # 0 calm .. 1 chaotic
    rotate: int = 0  # degrees counter-clockwise to stand the photo up (sideways scans)

    @property
    def orientation(self) -> str:
        w, h = (self.height, self.width) if self.rotate % 180 else (self.width, self.height)
        if h > w * 1.1:
            return "portrait"
        if w > h * 1.1:
            return "landscape"
        return "square"


class Bank:
    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise SystemExit(f"Photo bank not found: {self.root}")
        self.meta_dir = self.root / ".autoreels"
        self.meta_dir.mkdir(exist_ok=True)
        self.index_file = self.meta_dir / "index.json"
        self.used_file = self.meta_dir / "used.json"
        self.items: dict[str, Item] = {}
        self.used: dict[str, list[str]] = {}  # path -> list of ISO dates used
        self._load()

    # ---------- persistence ----------
    def _load(self) -> None:
        if self.index_file.exists():
            raw = json.loads(self.index_file.read_text(encoding="utf-8"))
            self.items = {k: Item(**v) for k, v in raw.items()}
        if self.used_file.exists():
            self.used = json.loads(self.used_file.read_text(encoding="utf-8"))

    def save(self) -> None:
        data = {k: asdict(v) for k, v in sorted(self.items.items())}
        self.index_file.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        self.used_file.write_text(json.dumps(self.used, indent=1), encoding="utf-8")

    def mark_used(self, paths: list[str]) -> None:
        today = time.strftime("%Y-%m-%d")
        for p in paths:
            self.used.setdefault(p, []).append(today)

    def import_tags(self, tags_file: str | Path, overwrite: bool = False) -> int:
        """Copy description/tags/energy from a tags file (see data/tags.json) onto indexed items.

        Keys are paths relative to the bank root. Matching ignores Unicode normalisation
        (macOS stores accents decomposed, Drive composed). Returns how many items got tags.
        """
        raw = json.loads(Path(tags_file).expanduser().read_text(encoding="utf-8"))
        by_key = {_norm(k): v for k, v in raw.items() if isinstance(v, dict) and v.get("tags")}
        n = 0
        for rel, item in self.items.items():
            src = by_key.get(_norm(rel))
            if src is None or (item.tags and not overwrite):
                continue
            item.description = str(src.get("description", ""))
            item.tags = [str(t) for t in src["tags"]][:12]
            e = src.get("energy")
            item.energy = float(e) if isinstance(e, (int, float)) else None
            item.rotate = int(src.get("rotate", 0)) % 360
            n += 1
        return n

    def abspath(self, item: Item) -> Path:
        return self.root / item.path

    # ---------- scanning ----------
    def files(self) -> list[Path]:
        out = []
        for p in self.root.rglob("*"):
            if ".autoreels" in p.parts or not p.is_file():
                continue
            if p.suffix.lower() in IMAGE_EXT | VIDEO_EXT:
                out.append(p)
        return sorted(out)

    def scan(self) -> tuple[list[Item], int]:
        """Index new/changed files and drop deleted ones. Returns (new items, removed count)."""
        seen, new = set(), []
        for f in self.files():
            rel = f.relative_to(self.root).as_posix()
            seen.add(rel)
            mtime = f.stat().st_mtime
            old = self.items.get(rel)
            if old and abs(old.mtime - mtime) < 1:
                continue
            try:
                item = analyse(f, rel, mtime)
            except Exception as e:  # corrupt file, unsupported codec...
                print(f"  skip {rel}: {e}")
                continue
            self.items[rel] = item
            new.append(item)
        removed = [k for k in self.items if k not in seen]
        for k in removed:
            del self.items[k]
        return new, len(removed)


def _norm(rel: str) -> str:
    return unicodedata.normalize("NFC", rel).replace("\\", "/")


# ---------- media helpers ----------
def load_image(path: Path, rotate: int = 0) -> Image.Image:
    if path.suffix.lower() in RAW_EXT:
        with rawpy.imread(str(path)) as raw:  # applies the camera's own orientation
            img = Image.fromarray(raw.postprocess(use_camera_wb=True))
    else:
        img = ImageOps.exif_transpose(Image.open(path))  # respect phone rotation
    if rotate % 360:
        img = img.rotate(rotate, expand=True)  # counter-clockwise, e.g. film scanned sideways
    return img.convert("RGB")


def video_frame(path: Path, t: float | None = None) -> tuple[Image.Image, float]:
    from moviepy import VideoFileClip

    with VideoFileClip(str(path), audio=False) as clip:
        dur = float(clip.duration or 0)
        frame = clip.get_frame(dur / 2 if t is None else min(t, dur - 0.05))
    return Image.fromarray(frame), dur


def preview(item: Item, bank: Bank, size: int = 512) -> Image.Image:
    """Small RGB preview of an image or of a video's middle frame."""
    p = bank.abspath(item)
    img = load_image(p, item.rotate) if item.kind == "image" else video_frame(p)[0]
    img.thumbnail((size, size))
    return img


def colour_features(img: Image.Image) -> tuple[float, float, float]:
    small = np.asarray(img.resize((64, 64))).astype(np.float32) / 255.0
    brightness = float(small.mean())
    hsv = np.array([colorsys.rgb_to_hsv(*px) for px in small.reshape(-1, 3)])
    sat = float(hsv[:, 1].mean())
    # dominant hue among reasonably saturated pixels (circular mean)
    vivid = hsv[hsv[:, 1] > 0.2]
    if len(vivid):
        ang = vivid[:, 0] * 2 * np.pi
        hue = float((np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) / (2 * np.pi)) % 1.0)
    else:
        hue = 0.0
    return brightness, sat, hue


def analyse(path: Path, rel: str, mtime: float) -> Item:
    if path.suffix.lower() in VIDEO_EXT:
        frame, dur = video_frame(path)
        kind, img = "video", frame
    else:
        kind, img, dur = "image", load_image(path), 0.0
    b, s, h = colour_features(img)
    return Item(path=rel, kind=kind, mtime=mtime, width=img.width, height=img.height,
                duration=dur, brightness=b, saturation=s, hue=h)
