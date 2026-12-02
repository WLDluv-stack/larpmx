from __future__ import annotations

import random
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable

import numpy as np
import vlc

SUPPORTED_EXTENSIONS = {".mp3", ".flac", ".ogg"}
SAMPLE_RATE = 22050
FFT_SIZE = 1024


def resolve_music_dir(configured_dir: str | Path | None = None) -> Path:
    if configured_dir is not None:
        return Path(configured_dir).expanduser().resolve()

    candidates = [
        Path(p).expanduser()
        for p in ("~/musica", "~/Música", "~/Music", "~/music")
    ]
    existing = [p for p in candidates if p.is_dir()]

    for path in existing:
        if any(
            f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
            for f in path.rglob("*")
        ):
            return path.resolve()

    if existing:
        return existing[0].resolve()
    return candidates[0].resolve()


class SpectrumAnalyzer:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._samples = np.zeros(0, dtype=np.float32)
        self._stop_event = threading.Event()
        self._decode_thread: threading.Thread | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self._prev_bars = np.zeros(64, dtype=np.float32)
        self._window = np.hanning(FFT_SIZE).astype(np.float32)
        self._freqs = np.fft.rfftfreq(FFT_SIZE, d=1.0 / SAMPLE_RATE)
        self._cached_num_bars = 0
        self._band_indices: list[np.ndarray] = []
        self._ffmpeg_bin = shutil.which("ffmpeg")

    def load_track(self, path: Path) -> None:
        self.stop()
        if not self._ffmpeg_bin or not path.is_file():
            return

        self._stop_event.clear()
        with self._lock:
            self._samples = np.zeros(0, dtype=np.float32)

        self._decode_thread = threading.Thread(
            target=self._decode_worker,
            args=(path,),
            daemon=True,
        )
        self._decode_thread.start()

    def _decode_worker(self, path: Path) -> None:
        cmd = [
            self._ffmpeg_bin or "ffmpeg",
            "-v",
            "quiet",
            "-i",
            str(path),
            "-f",
            "s16le",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-vn",
            "-",
        ]
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return

        self._proc = proc
        chunks: list[np.ndarray] = []
        chunk_bytes = SAMPLE_RATE * 2

        try:
            assert proc.stdout is not None
            while not self._stop_event.is_set():
                raw = proc.stdout.read(chunk_bytes)
                if not raw:
                    break
                usable = len(raw) - (len(raw) % 2)
                if usable <= 0:
                    continue
                arr = np.frombuffer(raw[:usable], dtype=np.int16).astype(np.float32) / 32768.0
                chunks.append(arr)
                if len(chunks) == 1 or len(chunks) % 3 == 0:
                    merged = np.concatenate(chunks)
                    with self._lock:
                        self._samples = merged
            if chunks and not self._stop_event.is_set():
                merged = np.concatenate(chunks)
                with self._lock:
                    self._samples = merged
        finally:
            if proc.poll() is None:
                proc.terminate()
            self._proc = None

    def stop(self) -> None:
        self._stop_event.set()
        proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
        if self._decode_thread is not None and self._decode_thread.is_alive():
            self._decode_thread.join(timeout=0.3)
        self._decode_thread = None

    def _ensure_bands(self, num_bars: int) -> None:
        if self._cached_num_bars == num_bars:
            return
        band_edges = np.geomspace(60.0, 10000.0, num_bars + 1)
        indices: list[np.ndarray] = []
        for i in range(num_bars):
            mask = (self._freqs >= band_edges[i]) & (self._freqs < band_edges[i + 1])
            idx = np.flatnonzero(mask)
            if len(idx) == 0:
                nearest = min(int(np.searchsorted(self._freqs, band_edges[i])), len(self._freqs) - 1)
                idx = np.array([nearest], dtype=np.intp)
            indices.append(idx)
        self._band_indices = indices
        self._cached_num_bars = num_bars

    def get_bars(self, num_bars: int, time_ms: int, is_playing: bool) -> np.ndarray:
        if len(self._prev_bars) != num_bars:
            self._prev_bars = np.zeros(num_bars, dtype=np.float32)

        if not is_playing or time_ms < 0:
            self._prev_bars *= 0.86
            return self._prev_bars.copy()

        start_idx = int((time_ms / 1000.0) * SAMPLE_RATE)
        with self._lock:
            samples = self._samples

        if len(samples) < start_idx + FFT_SIZE:
            self._prev_bars *= 0.88
            return self._prev_bars.copy()

        self._ensure_bands(num_bars)
        segment = samples[start_idx : start_idx + FFT_SIZE] * self._window
        spectrum = np.abs(np.fft.rfft(segment))

        bars = np.fromiter(
            (min(1.0, max(0.0, float(np.log1p(np.mean(spectrum[idx]) * 0.45) / 3.8))) for idx in self._band_indices),
            dtype=np.float32,
            count=num_bars,
        )

        smoothed = np.where(
            bars > self._prev_bars,
            self._prev_bars * 0.40 + bars * 0.60,
            self._prev_bars * 0.84 + bars * 0.16,
        )
        self._prev_bars = smoothed
        return smoothed.copy()


class AudioEngine:
    def __init__(self, music_dir: str | Path | None = None) -> None:
        self.music_dir = resolve_music_dir(music_dir)
        self.tracks: list[Path] = []
        self.current_index: int = -1
        self.volume: int = 80
        self.shuffle: bool = False
        self._lock = threading.RLock()
        self._on_track_change: Callable[[], None] | None = None

        self._instance = vlc.Instance("--no-video", "--quiet")
        self._player = self._instance.media_player_new()
        self._player.audio_set_volume(self.volume)
        self.spectrum = SpectrumAnalyzer()
        self.scan_tracks()

    def set_on_track_change(self, callback: Callable[[], None]) -> None:
        self._on_track_change = callback

    def scan_tracks(self) -> list[Path]:
        if not self.music_dir.is_dir():
            self.tracks = []
            return self.tracks
        found = [
            p
            for p in self.music_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        ]
        self.tracks = sorted(found, key=lambda p: p.name.lower())
        return self.tracks

    @property
    def current_track(self) -> Path | None:
        if 0 <= self.current_index < len(self.tracks):
            return self.tracks[self.current_index]
        return None

    def play_index(self, index: int) -> None:
        if not (0 <= index < len(self.tracks)):
            return
        track = self.tracks[index]
        with self._lock:
            self.current_index = index
            media = self._instance.media_new(str(track))
            self._player.set_media(media)
            self._player.play()
            self._player.audio_set_volume(self.volume)
        self.spectrum.load_track(track)
        if self._on_track_change:
            self._on_track_change()

    def toggle_play(self) -> None:
        if not self.tracks:
            return
        if self.current_index == -1:
            self.play_index(0)
            return
        with self._lock:
            state = self._player.get_state()
            if state == vlc.State.Ended:
                self.play_index(self.current_index)
            else:
                self._player.pause()

    def toggle_shuffle(self) -> bool:
        self.shuffle = not self.shuffle
        return self.shuffle

    def next_track(self) -> None:
        if not self.tracks:
            return
        if self.shuffle and len(self.tracks) > 1:
            choices = [i for i in range(len(self.tracks)) if i != self.current_index]
            nxt = random.choice(choices)
        else:
            nxt = (self.current_index + 1) % len(self.tracks)
        self.play_index(nxt)

    def prev_track(self) -> None:
        if not self.tracks:
            return
        prv = (self.current_index - 1) % len(self.tracks)
        self.play_index(prv)

    def set_volume(self, value: int) -> int:
        self.volume = max(0, min(100, value))
        with self._lock:
            self._player.audio_set_volume(self.volume)
        return self.volume

    def volume_up(self, step: int = 5) -> int:
        return self.set_volume(self.volume + step)

    def volume_down(self, step: int = 5) -> int:
        return self.set_volume(self.volume - step)

    def is_playing(self) -> bool:
        return self._player.get_state() == vlc.State.Playing

    def is_ended(self) -> bool:
        return self._player.get_state() == vlc.State.Ended

    def get_time_ms(self) -> int:
        t = self._player.get_time()
        return max(0, int(t)) if t is not None else 0

    def get_length_ms(self) -> int:
        length = self._player.get_length()
        return max(0, int(length)) if length is not None else 0

    def shutdown(self) -> None:
        self.spectrum.stop()
        with self._lock:
            self._player.stop()
            self._player.release()
            self._instance.release()
