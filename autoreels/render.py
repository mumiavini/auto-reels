"""Turning a list of shots + cut plan into a 9:16 reel."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .bank import Bank, Item, load_image

W, H = 1080, 1920
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    """Scale and centre-crop so the image fully covers w x h."""
    s = max(w / img.width, h / img.height)
    img = img.resize((max(w, round(img.width * s)), max(h, round(img.height * s))), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def ken_burns(path: Path, duration: float, fps: int, zoom: float = 0.08, zoom_in: bool = True,
              pan: tuple[float, float] = (0.0, 0.0), rotate: int = 0):
    """Slow zoom (and slight pan) on a still photo."""
    from moviepy import VideoClip

    big = np.asarray(_cover(load_image(path, rotate), round(W * (1 + zoom)), round(H * (1 + zoom))))
    bh, bw = big.shape[:2]

    def frame(t):
        p = min(1.0, t / max(duration, 1e-6))
        p = p * p * (3 - 2 * p)  # ease in-out
        z = 1 + zoom * (p if zoom_in else 1 - p)
        cw, ch = bw / z, bh / z
        cx = bw / 2 + pan[0] * (bw - cw) / 2 * (2 * p - 1)
        cy = bh / 2 + pan[1] * (bh - ch) / 2 * (2 * p - 1)
        box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        return np.asarray(Image.fromarray(big).resize((W, H), Image.BILINEAR, box=box))

    return VideoClip(frame, duration=duration).with_fps(fps)


def video_shot(path: Path, duration: float, fps: int):
    from moviepy import VideoFileClip, vfx

    clip = VideoFileClip(str(path), audio=False)
    dur = float(clip.duration or 0)
    if dur > duration:  # take the middle part
        s = (dur - duration) / 2
        clip = clip.subclipped(s, s + duration)
    else:
        clip = clip.with_effects([vfx.Loop(duration=duration)])
    s = max(W / clip.w, H / clip.h)
    clip = clip.resized(s).cropped(x_center=clip.w * s / 2, y_center=clip.h * s / 2, width=W, height=H)
    return clip.with_duration(duration).with_fps(fps)


def caption_image(text: str, size: int = 64) -> np.ndarray:
    font = None
    for f in FONT_CANDIDATES:
        if Path(f).exists():
            font = ImageFont.truetype(f, size)
            break
    font = font or ImageFont.load_default(size)
    # naive wrap to ~22 chars per line
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        if len(cur) + len(w_) + 1 > 22 and cur:
            lines.append(cur)
            cur = w_
        else:
            cur = f"{cur} {w_}".strip()
    lines.append(cur)
    body = "\n".join(lines)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bbox = d.multiline_textbbox((0, 0), body, font=font, align="center", spacing=12)
    x = (W - (bbox[2] - bbox[0])) / 2
    y = H * 0.70 - (bbox[3] - bbox[1]) / 2
    d.multiline_text((x, y), body, font=font, fill="white", align="center", spacing=12,
                     stroke_width=4, stroke_fill="black")
    return np.asarray(img)


def render(bank: Bank, shots: list[Item], cuts: list[tuple[float, float]], music: str, start: float,
           out_dir: Path, captions: list[str] | None = None, fps: int = 30, seed: int = 0) -> Path:
    from moviepy import AudioFileClip, CompositeVideoClip, ImageClip, afx, concatenate_videoclips

    rng = np.random.default_rng(seed)
    clips = []
    for i, (item, (a, b)) in enumerate(zip(shots, cuts)):
        d = b - a
        p = bank.abspath(item)
        if item.kind == "video":
            clips.append(video_shot(p, d, fps))
        else:
            pan = tuple(rng.uniform(-0.6, 0.6, 2))
            clips.append(ken_burns(p, d, fps, zoom_in=bool(i % 2 == 0), pan=pan, rotate=item.rotate))
    base = concatenate_videoclips(clips, method="chain")
    total = base.duration

    layers = [base]
    if captions:
        # spread captions evenly over the reel, each on screen for its slice
        slot = total / len(captions)
        for k, text in enumerate(captions):
            layers.append(ImageClip(caption_image(text), transparent=True)
                          .with_start(k * slot + 0.2).with_duration(slot - 0.4))
    video = CompositeVideoClip(layers, size=(W, H)) if len(layers) > 1 else base

    audio = AudioFileClip(music).subclipped(start, start + total).with_effects([afx.AudioFadeOut(0.6)])
    video = video.with_audio(audio)

    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "reel.mp4"
    video.write_videofile(str(out), fps=fps, codec="libx264", audio_codec="aac", preset="veryfast",
                          ffmpeg_params=["-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"],
                          logger=None)
    # silent copy for posting with Instagram's own licensed music
    from imageio_ffmpeg import get_ffmpeg_exe  # bundled with moviepy, no system ffmpeg needed

    subprocess.run([get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(out), "-an", "-c:v", "copy",
                    str(out_dir / "reel_silent.mp4")], check=True)
    # cover frame
    Image.fromarray(video.get_frame(min(0.5, total / 2))).save(out_dir / "cover.jpg", quality=90)
    video.close()
    return out
