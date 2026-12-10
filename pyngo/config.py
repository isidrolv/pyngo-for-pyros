"""Constantes globales de PYNGO for Pyros."""
import os
import sys
from pathlib import Path

TITLE = "PYNGO for Pyros"
VERSION = "1.0.0"

# --- Pantalla y tablero -----------------------------------------------------
TILE = 48
COLS, ROWS = 15, 13
FIELD_X, FIELD_Y = 28, 84
FIELD_W, FIELD_H = COLS * TILE, ROWS * TILE      # 720 x 624
SCREEN_W, SCREEN_H = 1024, 720
FPS = 60

# --- Rutas ------------------------------------------------------------------
if getattr(sys, "frozen", False):                # ejecutable PyInstaller
    BASE_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
MUSIC_DIR = BASE_DIR / "music"
USER_DIR = Path(os.environ.get("APPDATA", Path.home())) / ".pyngo_for_pyros"
CACHE_DIR = USER_DIR / "cache"
SCORES_FILE = USER_DIR / "scores.json"
SETTINGS_FILE = USER_DIR / "settings.json"

# --- Direcciones ------------------------------------------------------------
UP, DOWN, LEFT, RIGHT = (0, -1), (0, 1), (-1, 0), (1, 0)
DIRS = (UP, DOWN, LEFT, RIGHT)

# --- Dificultades -----------------------------------------------------------
# speed: multiplicador de velocidad enemiga | chase: prob. de persecución
# active: enemigos simultáneos | cores: multiplicador de núcleos ocultos
# breaker_from: nivel en el que aparecen los Rompedores
# overclock: segundos hasta el modo OVERCLOCK | core_hint: los núcleos laten
DIFFICULTIES = [
    dict(name="FÁCIL", lives=5, speed=0.80, chase=0.20, active=2, cores=0.7,
         breaker_from=8, overclock=150, stun=4.0, core_hint=True, mult=0.75),
    dict(name="NORMAL", lives=3, speed=1.00, chase=0.40, active=3, cores=1.0,
         breaker_from=4, overclock=110, stun=3.0, core_hint=False, mult=1.0),
    dict(name="DIFÍCIL", lives=3, speed=1.15, chase=0.60, active=4, cores=1.25,
         breaker_from=2, overclock=80, stun=2.5, core_hint=False, mult=1.5),
    dict(name="PIRÓMANO", lives=2, speed=1.35, chase=0.80, active=5, cores=1.5,
         breaker_from=1, overclock=60, stun=2.0, core_hint=False, mult=2.5),
]

PLAYER_SPEED = 5.2          # casillas por segundo
BLOCK_SPEED = 15.0
EXTRA_LIFE_AT = (20000, 60000, 120000, 200000)

# --- Paletas neón por estilo de laberinto ------------------------------------
PALETTES = [
    dict(main=(0, 230, 255), alt=(255, 40, 200), bg=(6, 4, 22)),
    dict(main=(255, 60, 220), alt=(255, 200, 40), bg=(18, 2, 24)),
    dict(main=(60, 255, 140), alt=(0, 180, 255), bg=(2, 16, 14)),
    dict(main=(255, 140, 30), alt=(255, 40, 90), bg=(22, 8, 4)),
    dict(main=(140, 110, 255), alt=(0, 255, 210), bg=(8, 6, 26)),
    dict(main=(255, 230, 60), alt=(255, 80, 40), bg=(18, 14, 2)),
    dict(main=(255, 70, 70), alt=(80, 160, 255), bg=(20, 4, 8)),
    dict(main=(0, 255, 255), alt=(180, 255, 40), bg=(2, 12, 20)),
]

ENEMY_COLORS = {
    "drone": (60, 255, 150),
    "hunter": (255, 50, 160),
    "breaker": (255, 210, 50),
}
