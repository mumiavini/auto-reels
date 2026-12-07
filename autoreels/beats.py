"""Beat detection and cut planning."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class CutPlan:
    tempo: float  # BPM (0 if no beat found)
    beats_per_shot: int
    cuts: list[tuple[float, float]]  # (start, end) in seconds, relative to song start offset

    @property
    def duration(self) -> float:
        return self.cuts[-1][1] if self.cuts else 0.0


def plan_cuts(music: str, start: float = 0.0, duration: float = 15.0, target_shot: float = 0.8,
              beats_per_shot: int | None = None) -> CutPlan:
    """Cut on the beat so each shot lasts roughly ``target_shot`` seconds.

    Every cut lands on a detected beat. The reel ends on the last beat that fits
    in ``duration``.
    """
    import librosa

    y, sr = librosa.load(music, sr=22050, mono=True, offset=start, duration=duration + 2)
    tempo, frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    tempo = float(np.atleast_1d(tempo)[0])
    beats = librosa.frames_to_time(frames, sr=sr)
    beats = [b for b in beats if b <= duration + 0.05]

    if len(beats) < 4 or tempo <= 0:  # ambient / no clear pulse: fixed cuts
        step = max(target_shot, 1.5)
        edges = list(np.arange(0, duration + 1e-6, step))
        return CutPlan(0.0, 0, [(a, b) for a, b in zip(edges, edges[1:])])

    if beats_per_shot is None:
        beats_per_shot = max(1, round(target_shot / (60.0 / tempo)))
    # include t=0 so the first shot starts with the video even if the first beat is late
    edges = [0.0] + [float(b) for b in beats[::beats_per_shot] if b > 0.15]
    cuts = [(a, b) for a, b in zip(edges, edges[1:]) if b - a > 0.2]
    return CutPlan(tempo, beats_per_shot, cuts)
