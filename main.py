"""PYNGO for Pyros - punto de entrada.

En Windows el juego presenta cada fotograma con Direct3D 11 (vía el
renderizador de SDL2): escalado acelerado por GPU, V-Sync y pantalla
completa a la resolución nativa del monitor.
"""
import os
import sys

# --- Selección del backend gráfico ANTES de importar pygame ------------------
if sys.platform == "win32":
    os.environ.setdefault("SDL_RENDER_DRIVER", "direct3d11")   # DirectX 11
    os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
os.environ.setdefault("SDL_HINT_RENDER_SCALE_QUALITY", "1")    # filtrado lineal
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from pyngo.config import SCREEN_W, SCREEN_H, TITLE, USER_DIR, SETTINGS_FILE  # noqa: E402


def main():
    pygame.mixer.pre_init(44100, -16, 2, 512)
    pygame.init()
    try:
        pygame.mixer.init(44100, -16, 2, 512)
    except pygame.error:
        print("Aviso: no hay dispositivo de audio; se juega sin sonido.")
    pygame.display.set_caption(TITLE)

    fullscreen = False
    try:
        import json
        fullscreen = json.loads(SETTINGS_FILE.read_text()).get("fullscreen", False)
    except Exception:
        pass
    flags = pygame.SCALED | (pygame.FULLSCREEN if fullscreen else 0)
    try:
        screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags, vsync=1)
    except pygame.error:
        screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
    USER_DIR.mkdir(parents=True, exist_ok=True)

    from pyngo.game import Game
    Game(screen).run()


if __name__ == "__main__":
    main()
