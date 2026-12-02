from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Iterable

import psutil
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.events import Key
from textual.widgets import Button, Label, ListItem, ListView, ProgressBar, Static

from larpmx.audio import AudioEngine

BLOCKS = " ▁▂▃▄▅▆▇█"

ASCII_DIGITS: dict[str, tuple[str, ...]] = {
    "0": (
        " ██████ ",
        "██   ███",
        "██  █ ██",
        "███   ██",
        " ██████ ",
    ),
    "1": (
        "   ███  ",
        "  ████  ",
        "    ██  ",
        "    ██  ",
        " ██████ ",
    ),
    "2": (
        " ██████ ",
        "     ██ ",
        " ██████ ",
        "██      ",
        "███████ ",
    ),
    "3": (
        " ██████ ",
        "     ██ ",
        "  █████ ",
        "     ██ ",
        " ██████ ",
    ),
    "4": (
        "██   ██ ",
        "██   ██ ",
        "███████ ",
        "     ██ ",
        "     ██ ",
    ),
    "5": (
        "███████ ",
        "██      ",
        "██████  ",
        "     ██ ",
        "██████  ",
    ),
    "6": (
        " ██████ ",
        "██      ",
        "██████  ",
        "██   ██ ",
        " ██████ ",
    ),
    "7": (
        "███████ ",
        "     ██ ",
        "    ██  ",
        "   ██   ",
        "   ██   ",
    ),
    "8": (
        " ██████ ",
        "██   ██ ",
        " ██████ ",
        "██   ██ ",
        " ██████ ",
    ),
    "9": (
        " ██████ ",
        "██   ██ ",
        " ██████ ",
        "     ██ ",
        " ██████ ",
    ),
    ":": (
        "    ",
        " ██ ",
        "    ",
        " ██ ",
        "    ",
    ),
}

DAYS_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTHS_ES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def _format_ms(ms: int) -> str:
    total_sec = max(0, ms // 1000)
    minutes, seconds = divmod(total_sec, 60)
    return f"{minutes:02d}:{seconds:02d}"


def _usage_color(percent: float) -> str:
    if percent < 50.0:
        return "#a6e3a1"
    if percent < 75.0:
        return "#f9e2af"
    if percent < 90.0:
        return "#fab387"
    return "#f38ba8"


def _make_bar(percent: float, width: int = 18) -> Text:
    clamped = max(0.0, min(100.0, percent))
    filled = int(round((clamped / 100.0) * width))
    empty = max(0, width - filled)
    color = _usage_color(clamped)
    bar = Text()
    bar.append("█" * filled, style=color)
    bar.append("░" * empty, style="#313244")
    return bar


class MusicPlayerPanel(Vertical):
    can_focus = True

    def __init__(self, audio: AudioEngine, **kwargs: object) -> None:
        super().__init__(classes="panel", **kwargs)
        self.audio = audio
        self.border_title = "♫ Reproductor de Música"

    def compose(self) -> ComposeResult:
        count = len(self.audio.tracks)
        yield Label(
            f"Carpeta: {self.audio.music_dir} ({count} pistas)",
            id="player-header",
        )
        items = [ListItem(Label(t.name)) for t in self.audio.tracks]
        if not items:
            items = [ListItem(Label("No se encontraron archivos .mp3, .flac u .ogg"))]
        list_view = ListView(*items, id="track-list")
        list_view.can_focus = False
        yield list_view

        yield Label("Detenido — Selecciona una canción", id="now-playing")
        with Horizontal(id="progress-row"):
            yield ProgressBar(total=100, show_eta=False, show_percentage=False, id="progress-bar")
            yield Label("00:00 / 00:00", id="time-label")

        with Horizontal(id="controls-row"):
            for btn_id, label in (
                ("btn-prev", "⏮"),
                ("btn-play", "⏯"),
                ("btn-next", "⏭"),
            ):
                btn = Button(label, id=btn_id)
                btn.can_focus = False
                yield btn
            yield Label("🔊 80%", id="volume-label")
            yield Label("🔀 OFF", id="shuffle-label")

    def on_mount(self) -> None:
        self.audio.set_on_track_change(self._refresh_now_playing)
        self._refresh_indicators()
        self.set_interval(0.4, self._sync_progress)

    def _refresh_indicators(self) -> None:
        volume_label = self.query_one("#volume-label", Label)
        volume_label.update(f"🔊 {self.audio.volume}%")
        shuffle_label = self.query_one("#shuffle-label", Label)
        shuffle_label.update(f"🔀 {'ON' if self.audio.shuffle else 'OFF'}")
        shuffle_label.set_class(self.audio.shuffle, "--on")

    def _refresh_now_playing(self) -> None:
        track = self.audio.current_track
        now_label = self.query_one("#now-playing", Label)
        list_view = self.query_one("#track-list", ListView)
        if track is not None:
            icon = "▶" if self.audio.is_playing() else "⏸"
            now_label.update(f"{icon} {track.stem}")
            if 0 <= self.audio.current_index < len(self.audio.tracks):
                list_view.index = self.audio.current_index
        else:
            now_label.update("Detenido — Selecciona una canción")

    def _sync_progress(self) -> None:
        if self.audio.is_ended() and self.audio.tracks:
            self.audio.next_track()
            return

        current_ms = self.audio.get_time_ms()
        total_ms = self.audio.get_length_ms()
        progress = self.query_one("#progress-bar", ProgressBar)
        time_label = self.query_one("#time-label", Label)

        if total_ms > 0:
            pct = min(100.0, (current_ms / total_ms) * 100.0)
            progress.update(progress=pct)
            time_label.update(f"{_format_ms(current_ms)} / {_format_ms(total_ms)}")
        else:
            progress.update(progress=0)
            time_label.update("00:00 / 00:00")

        if self.audio.current_track is not None:
            now_label = self.query_one("#now-playing", Label)
            icon = "▶" if self.audio.is_playing() else "⏸"
            now_label.update(f"{icon} {self.audio.current_track.stem}")

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if self.audio.tracks and event.list_view.index is not None:
            self.audio.play_index(event.list_view.index)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "btn-prev":
            self.audio.prev_track()
        elif btn_id == "btn-play":
            self.audio.toggle_play()
            self._refresh_now_playing()
        elif btn_id == "btn-next":
            self.audio.next_track()

    def on_key(self, event: Key) -> None:
        list_view = self.query_one("#track-list", ListView)
        if event.key in ("down", "j"):
            list_view.action_cursor_down()
            event.stop()
        elif event.key in ("up", "k"):
            list_view.action_cursor_up()
            event.stop()
        elif event.key == "enter":
            if self.audio.tracks and list_view.index is not None:
                self.audio.play_index(list_view.index)
            event.stop()
        elif event.key == "space":
            self.audio.toggle_play()
            self._refresh_now_playing()
            event.stop()
        elif event.key in ("n", "right"):
            self.audio.next_track()
            event.stop()
        elif event.key in ("b", "left"):
            self.audio.prev_track()
            event.stop()
        elif event.key in ("plus", "equals_sign"):
            self.audio.volume_up()
            self._refresh_indicators()
            event.stop()
        elif event.key == "minus":
            self.audio.volume_down()
            self._refresh_indicators()
            event.stop()
        elif event.key == "s":
            self.audio.toggle_shuffle()
            self._refresh_indicators()
            event.stop()


class VisualizerPanel(Static):
    can_focus = True

    def __init__(self, audio: AudioEngine, **kwargs: object) -> None:
        super().__init__(classes="panel", **kwargs)
        self.audio = audio
        self.border_title = "∿ Visualizador Cava"

    def on_mount(self) -> None:
        self.set_interval(1.0 / 60.0, self._render_spectrum)

    @staticmethod
    def _row_color(row_from_bottom: int, total_rows: int) -> str:
        ratio = row_from_bottom / max(1, total_rows - 1)
        if ratio < 0.25:
            return "#94e2d5"
        if ratio < 0.50:
            return "#89b4fa"
        if ratio < 0.75:
            return "#cba6f7"
        if ratio < 0.90:
            return "#f5c2e7"
        return "#f38ba8"

    def _render_spectrum(self) -> None:
        width = max(10, self.content_size.width)
        height = max(4, self.content_size.height)
        num_bars = max(6, width // 2)

        levels = self.audio.spectrum.get_bars(
            num_bars=num_bars,
            time_ms=self.audio.get_time_ms(),
            is_playing=self.audio.is_playing(),
        )
        scaled_levels = levels * height

        text = Text()
        for row in range(height - 1, -1, -1):
            color = self._row_color(row, height)
            row_chars = []
            for lvl in scaled_levels:
                diff = float(lvl) - row
                if diff >= 1.0:
                    row_chars.append("█")
                elif diff <= 0.0:
                    row_chars.append(" ")
                else:
                    row_chars.append(BLOCKS[min(8, max(0, int(diff * 8)))])
            line = " ".join(row_chars)
            if row > 0:
                line += "\n"
            text.append(line, style=color)

        self.update(text)


class ClockPanel(Static):
    can_focus = True

    def __init__(self, **kwargs: object) -> None:
        super().__init__(classes="panel", **kwargs)
        self.border_title = "◷ Reloj"

    def on_mount(self) -> None:
        self._update_clock()
        self.set_interval(1.0, self._update_clock)

    def _update_clock(self) -> None:
        now = datetime.now()
        time_str = now.strftime("%H:%M:%S")
        output = Text()

        for r in range(5):
            for ch in time_str:
                glyph = ASCII_DIGITS.get(ch, ASCII_DIGITS["0"])
                style = "bold #cba6f7" if ch == ":" else "bold #89dceb"
                output.append(glyph[r] + " ", style=style)
            output.append("\n")

        day_name = DAYS_ES[now.weekday()]
        month_name = MONTHS_ES[now.month - 1]
        date_str = f"{day_name}, {now.day:02d} de {month_name} de {now.year}"
        output.append(f"\n{date_str}", style="bold #a6adc8")
        self.update(output)


class SystemMonitorPanel(Static):
    can_focus = True

    def __init__(self, **kwargs: object) -> None:
        super().__init__(classes="panel", **kwargs)
        self.border_title = "⚙ Sistema"

    def on_mount(self) -> None:
        psutil.cpu_percent(interval=None, percpu=True)
        self.set_interval(1.5, self._update_stats)

    def _read_temperatures(self) -> list[tuple[str, float]]:
        temps: list[tuple[str, float]] = []
        try:
            sensors = psutil.sensors_temperatures()
        except (AttributeError, OSError):
            return temps
        if not sensors:
            return temps
        for chip, entries in sensors.items():
            for entry in entries:
                label = entry.label or chip
                temps.append((label[:14], float(entry.current)))
                if len(temps) >= 4:
                    return temps
        return temps

    def _collect_stats(
        self,
    ) -> tuple[list[float], object, object, object, tuple[float, float, float], list[tuple[str, float]]]:
        per_core = psutil.cpu_percent(interval=None, percpu=True)
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()
        disk = psutil.disk_usage("/")
        load = psutil.getloadavg()
        temps = self._read_temperatures()
        return per_core, mem, swap, disk, load, temps

    def _append_metric_row(
        self, out: Text, title: str, pct: float, detail: str, bar_width: int = 18
    ) -> None:
        out.append(f"{title:<6} ", style="bold #89b4fa")
        out.append_text(_make_bar(pct, width=bar_width))
        out.append(f" {pct:5.1f}% ", style=f"bold {_usage_color(pct)}")
        out.append(f"{detail}\n", style="#a6adc8")

    async def _update_stats(self) -> None:
        per_core, mem, swap, disk, (load1, load5, load15), temps = await asyncio.to_thread(
            self._collect_stats
        )
        cpu_total = sum(per_core) / max(1, len(per_core))

        gib = 1024**3
        width = max(36, self.content_size.width)
        bar_w = max(10, min(22, width - 34))

        out = Text()
        self._append_metric_row(
            out,
            "CPU",
            cpu_total,
            f"Load {load1:.2f} {load5:.2f} {load15:.2f}",
            bar_width=bar_w,
        )
        self._append_metric_row(
            out,
            "RAM",
            mem.percent,
            f"{mem.used / gib:.1f}/{mem.total / gib:.1f} GiB",
            bar_width=bar_w,
        )
        self._append_metric_row(
            out,
            "SWAP",
            swap.percent,
            f"{swap.used / gib:.1f}/{swap.total / gib:.1f} GiB",
            bar_width=bar_w,
        )
        self._append_metric_row(
            out,
            "DISCO",
            disk.percent,
            f"{disk.used / gib:.1f}/{disk.total / gib:.1f} GiB",
            bar_width=bar_w,
        )

        out.append("\nNúcleos:\n", style="bold #cba6f7")
        cols = 2 if width >= 44 else 1
        for i in range(0, len(per_core), cols):
            row_cores: Iterable[tuple[int, float]] = [
                (i + c, per_core[i + c]) for c in range(cols) if i + c < len(per_core)
            ]
            for core_idx, val in row_cores:
                out.append(f"C{core_idx:<2} ", style="#a6adc8")
                out.append_text(_make_bar(val, width=8))
                out.append(f" {val:4.0f}%  ", style=_usage_color(val))
            out.append("\n")

        out.append("\nTemperaturas: ", style="bold #f9e2af")
        if temps:
            for label, deg in temps:
                color = "#f38ba8" if deg >= 80 else "#f9e2af" if deg >= 65 else "#a6e3a1"
                out.append(f"{label} ", style="#a6adc8")
                out.append(f"{deg:.0f}°C  ", style=f"bold {color}")
        else:
            out.append("No disponibles", style="#6c7086")

        self.update(out)
