# PYNGO for Pyros

Arcade de laberintos de bloques para PC hecho en Python, con estética **techno/synthwave neón** y banda sonora techno que suena sin parar.
Pertenece al género de los clásicos de "empujar bloques de hielo" de principios de los 80, pero los personajes, el arte, los laberintos y la música son originales.

![Título](docs/titulo.png)
![Juego](docs/juego.png)

## Cómo se juega

Eres **Pyro**, un robotito de fuego atrapado en un servidor infectado por **Glitchers**.

| Acción | Teclas |
|---|---|
| Mover | Flechas / WASD / mando |
| Empujar o romper un bloque | Espacio / Ctrl / Z / botón A |
| Descarga eléctrica (contra el muro exterior) | Espacio pegado al borde |
| Pausa | P / Esc |
| Música on/off · siguiente tema | M · N |
| Pantalla completa | F11 o Alt+Enter |

- **Empuja** un bloque: se desliza hasta chocar y **aplasta** a los Glitchers que pille (500 / 1500 / 4000 / 8000… por combo).
- Si el bloque no tiene hueco detrás, **se rompe**. Algunos bloques esconden **núcleos**: parpadean al empezar el nivel. Si rompes uno, eliminas un Glitcher antes de que nazca (+500).
- **Descarga del muro**: pulsa acción contra el borde y aturdes a los Glitchers que lo tocan. Si pasas por encima de uno aturdido, lo eliminas (+100).
- **Cristales de Poder**: alinea los 3 en fila o columna y ganas +10 000 (+5 000 si tocan el borde), además de aturdir a todos los enemigos.
- **Bonus de tiempo** por limpiar rápido. Si tardas demasiado entra el modo **OVERCLOCK**: los enemigos aceleran y persiguen con más saña.
- Vidas extra a los 20 000, 60 000, 120 000 y 200 000 puntos.

### Enemigos
- **Drone** (verde): deambula por el laberinto.
- **Hunter** (rosa): te persigue calculando la ruta más corta (BFS).
- **Breaker** (amarillo): **perfora bloques** para abrirse paso hacia ti.
- El último Glitcher vivo se pone nervioso y acelera un 30 %.

### Laberintos (8 estilos que rotan, con semilla fija por nivel)
1. **Laberinto Clásico**: laberinto perfecto (backtracking) con atajos.
2. **Espiral Núcleo**: anillos concéntricos con compuertas.
3. **Circuito Espejo**: simetría horizontal o en 4 cuadrantes.
4. **Cavernas de Datos**: autómata celular orgánico.
5. **Bosque de Pilares**: rejilla de pilares y bloques sueltos.
6. **Anillos Diamante**: rombos concéntricos según la distancia Manhattan.
7. **Pixel Art**: dibujos a mano (llama, chip, calavera rave, corazón, ecualizador).
8. **Tormenta Binaria**: columnas de datos que "caen".

Todos pasan por un post-proceso que **garantiza que cada hueco sea alcanzable**, coloca los cristales lejos entre sí y hace aparecer a los enemigos lejos de ti.

### Dificultades
| Modo | Vidas | Velocidad | Persecución | Enemigos simultáneos | Breakers desde | Overclock |
|---|---|---|---|---|---|---|
| FÁCIL | 5 | ×0.80 | 20 % | 2 | nivel 8 | 150 s |
| NORMAL | 3 | ×1.00 | 40 % | 3 | nivel 4 | 110 s |
| DIFÍCIL | 3 | ×1.15 | 60 % | 4 | nivel 2 | 80 s |
| PIRÓMANO | 2 | ×1.35 | 80 % | 5 | nivel 1 | 60 s |

En FÁCIL los núcleos ocultos laten de vez en cuando. En los modos más altos, la puntuación se multiplica (hasta ×2.5). Además, la velocidad, el número de núcleos y la proporción de Hunters aumentan con cada nivel.

## Música

El juego **sintetiza** (numpy) dos temas techno-dance **originales** que rinden homenaje, por estilo y sonido, a *Popcorn* y *Tubular Bells*, y los alterna en bucle continuo. Las melodías son 100 % propias, así que no infringen derechos de autor:
- **Palomitas Eléctricas** (140 BPM): lead analógico ultra-staccato que "rebota" a saltos de octava sobre un bajo saltarín. Tiene estructura dance completa: intro, build con redoble y riser, drop, break, segundo drop y outro, con sidechain al bombo.
- **Campanas del Servidor** (128 BPM): un patrón hipnótico de piano en ciclo de 15 pasos sobre compases de 16. Va sumando capas (bajo, órgano, campanas tubulares graves) hasta un drop dance con las campanas al frente.

La primera ejecución tarda unos segundos en generarlos; después quedan en caché (`%APPDATA%\.pyngo_for_pyros\cache`). Los fondos laten al ritmo del BPM.

**¿Quieres Popcorn y Tubular Bells en versión techno?** Son obras con derechos de autor, así que no vienen incluidas. Pon tus propias versiones (compradas o con licencia) en la carpeta `music/`, por ejemplo `01_popcorn_techno.mp3` y `02_tubular_bells_techno.mp3`. El juego las alternará sin parar en lugar de los temas sintetizados.

## Gráficos y DirectX

En Windows, `main.py` fuerza el renderizador **Direct3D 11** de SDL2 (`SDL_RENDER_DRIVER=direct3d11`). La presentación de cada fotograma, el escalado a pantalla completa con filtrado lineal y el V-Sync los hace la GPU mediante DirectX. Los efectos (bloom aditivo, aberración cromática, partículas, scanlines, viñeta y temblor de cámara) se componen en una superficie de 1024×720 que Direct3D escala a la resolución nativa del monitor.

## Instalación y ejecución

```bash
pip install -r requirements.txt
python main.py
```
En Windows también puedes hacer doble clic en `run.bat`.

### Crear un .exe
Ejecuta `build_exe.bat`. El resultado queda en `dist\PYNGO\PYNGO.exe`.

Requisitos: Python 3.9+ · `pygame-ce` · `numpy`.

## Estructura
```
main.py            arranque, selección de Direct3D 11
pyngo/config.py    constantes, dificultades, paletas
pyngo/levels.py    8 generadores de laberintos + post-proceso
pyngo/game.py      lógica, IA, estados, HUD
pyngo/fx.py        bloom, tiles neón, personajes, partículas, fondo
pyngo/audio.py     sintetizador techno, jukebox y efectos de sonido
music/             tus pistas opcionales
```

Licencia MIT.
