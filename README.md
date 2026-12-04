# 🎛️ LarpMx

**Dashboard TUI 2×2 para larpear en Linux.**

Un solo terminal, cuatro paneles: reproductor de música, visualizador de audio tipo cava, reloj gigante y monitor de sistema estilo btop. Hecho con [Textual](https://textual.textualize.io/).

```
┌──────────────────────┬──────────────────────┐
│ ♫ Reproductor        │ ∿ Visualizador Cava  │
│   lista · progreso   │   barras FFT 60 fps  │
├──────────────────────┼──────────────────────┤
│ ◷ Reloj              │ ⚙ Sistema            │
│   HH:MM:SS gigante   │   CPU · RAM · disco  │
└──────────────────────┴──────────────────────┘
```

## 🖼️ Captura

![LarpMx en acción](assets/screenshot-real.png)

*Captura real: Burn My Dread sonando, con el visualizador lleno de barras.*

## 🎬 Demo

![Demo animada de LarpMx](assets/demo.gif)

*La app corriendo: el visualizador baila con el audio, el reloj avanza y se ven los indicadores de volumen y shuffle.*

## ✨ Qué hace

- **♫ Reproductor de música** — Reproduce `.mp3`, `.flac` y `.ogg` con VLC. Lista de pistas, barra de progreso, tiempo actual/total, volumen con `+`/`-`, modo aleatorio con `s` y avance automático a la siguiente canción.
- **∿ Visualizador Cava** — Espectro de frecuencias en tiempo real estilo cava: `ffmpeg` decodifica el audio y `numpy` calcula la FFT en 64 bandas con escala logarítmica, a 60 fps y con colores degradados.
- **◷ Reloj** — Hora en dígitos ASCII gigantes, con fecha completa en español.
- **⚙ Sistema** — Monitor minimalista estilo btop: CPU total y por núcleo, RAM, swap, disco, carga del sistema y temperaturas.

Todo con la paleta [Catppuccin Mocha](https://github.com/catppuccin/catppuccin).

## 📦 Instalación

### Dependencias del sistema

```bash
# Debian / Ubuntu
sudo apt install vlc ffmpeg

# Arch Linux
sudo pacman -S vlc ffmpeg

# Void Linux
sudo xbps-install -S vlc ffmpeg
```

Se necesita **VLC** (libvlc, para reproducir) y **ffmpeg** (para el visualizador).

### Python

```bash
git clone https://github.com/WLDluv-stack/larpmx.git
cd larpmx
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 🚀 Uso

```bash
python main.py
```

Por defecto busca tu música en `~/Música`, `~/Music`, `~/musica` o `~/music`. Para usar otra carpeta:

```bash
python main.py --music-dir ~/Música/city-pop
# o con variable de entorno
MUSIC_DIR=~/Música python main.py
```

## ⌨️ Atajos

| Tecla | Acción |
|-------|--------|
| `q` | Salir |
| `Espacio` | Play / pausa |
| `↑` / `↓` o `j` / `k` | Moverse por la lista |
| `Enter` | Reproducir la pista seleccionada |
| `n` / `→` | Siguiente pista |
| `b` / `←` | Pista anterior |
| `+` / `-` | Subir / bajar volumen (de 5 en 5) |
| `s` | Aleatorio (shuffle) sí / no |

También puedes hacer clic en los botones ⏮ ⏯ ⏭.

## 🧱 Estructura

```
larpmx/
├── main.py              # Punto de entrada
├── requirements.txt     # textual, python-vlc, numpy, psutil
└── larpmx/
    ├── app.py           # LarpMxApp: layout 2x2 y argumentos CLI
    ├── audio.py         # AudioEngine (VLC) + SpectrumAnalyzer (FFT)
    ├── panels.py        # Los 4 paneles: reproductor, visualizador, reloj, sistema
    └── styles.tcss      # Estilos Textual (Catppuccin Mocha)
```

## 📄 Licencia

GPL-3.0 — ver [LICENSE](LICENSE).
