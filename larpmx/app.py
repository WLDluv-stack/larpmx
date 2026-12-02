from __future__ import annotations

import argparse
import os
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding

from larpmx.audio import AudioEngine
from larpmx.panels import (
    ClockPanel,
    MusicPlayerPanel,
    SystemMonitorPanel,
    VisualizerPanel,
)


class LarpMxApp(App):
    CSS_PATH = "styles.tcss"
    TITLE = "LarpMx"

    BINDINGS = [
        Binding("q", "quit", "Salir"),
    ]

    def __init__(self, music_dir: str | Path | None = None) -> None:
        super().__init__()
        self.audio = AudioEngine(music_dir=music_dir)

    def compose(self) -> ComposeResult:
        yield MusicPlayerPanel(self.audio, id="panel-player")
        yield VisualizerPanel(self.audio, id="panel-visualizer")
        yield ClockPanel(id="panel-clock")
        yield SystemMonitorPanel(id="panel-btop")

    def on_mount(self) -> None:
        self.query_one("#panel-player", MusicPlayerPanel).focus()

    def on_unmount(self) -> None:
        self.audio.shutdown()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="LarpMx - Dashboard TUI 2x2 con Textual")
    parser.add_argument(
        "--music-dir",
        default=os.environ.get("MUSIC_DIR"),
        help="Carpeta con archivos de música (.mp3, .flac, .ogg)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    app = LarpMxApp(music_dir=args.music_dir)
    app.run()


if __name__ == "__main__":
    main()
