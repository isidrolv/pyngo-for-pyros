"""Generadores procedurales de laberintos.

Cada nivel usa un estilo distinto y una semilla fija, así que el nivel N
siempre es el mismo (puedes aprenderlo), pero cada estilo produce formas
muy diferentes.
"""
import random
from collections import deque

from .config import COLS, ROWS, DIRS

EMPTY, BLOCK, GEM = 0, 1, 2


def new_grid(fill=EMPTY):
    return [[fill] * COLS for _ in range(ROWS)]


def inb(x, y):
    return 0 <= x < COLS and 0 <= y < ROWS


# --------------------------------------------------------------------------
# Estilos
# --------------------------------------------------------------------------
def _backtracker(rng, g, xs, ys):
    """Laberinto perfecto tallando entre nodos de coordenadas pares."""
    start = (rng.choice(xs), rng.choice(ys))
    stack, seen = [start], {start}
    g[start[1]][start[0]] = EMPTY
    while stack:
        x, y = stack[-1]
        opts = []
        for dx, dy in DIRS:
            nx, ny = x + dx * 2, y + dy * 2
            if nx in xs and ny in ys and (nx, ny) not in seen:
                opts.append((nx, ny, dx, dy))
        if not opts:
            stack.pop()
            continue
        nx, ny, dx, dy = rng.choice(opts)
        g[y + dy][x + dx] = EMPTY
        g[ny][nx] = EMPTY
        seen.add((nx, ny))
        stack.append((nx, ny))


def gen_classic(rng):
    g = new_grid(BLOCK)
    _backtracker(rng, g, list(range(0, COLS, 2)), list(range(0, ROWS, 2)))
    for y in range(ROWS):                       # algunos atajos
        for x in range(COLS):
            if g[y][x] == BLOCK and rng.random() < 0.07:
                g[y][x] = EMPTY
    return g


def gen_spiral(rng):
    g = new_grid()
    for k in (1, 3, 5):
        x0, y0, x1, y1 = k, k, COLS - 1 - k, ROWS - 1 - k
        ring = []
        for x in range(x0, x1 + 1):
            ring += [(x, y0), (x, y1)]
        for y in range(y0 + 1, y1):
            ring += [(x0, y), (x1, y)]
        for x, y in ring:
            g[y][x] = BLOCK
        sides = [[(x, y0) for x in range(x0 + 1, x1)],
                 [(x, y1) for x in range(x0 + 1, x1)],
                 [(x0, y) for y in range(y0 + 1, y1)],
                 [(x1, y) for y in range(y0 + 1, y1)]]
        for side in rng.sample(sides, 2):
            if side:
                gx, gy = rng.choice(side)
                g[gy][gx] = EMPTY
    for _ in range(12):                          # bloques sueltos en pasillos
        x, y = rng.randrange(COLS), rng.randrange(ROWS)
        if (x + y) % 2 == 0:
            g[y][x] = BLOCK
    return g


def gen_mirror(rng):
    g = gen_classic(rng)
    quad = rng.random() < 0.5
    for y in range(ROWS):
        for x in range(COLS // 2):
            g[y][COLS - 1 - x] = g[y][x]
    if quad:
        for y in range(ROWS // 2):
            g[ROWS - 1 - y] = list(g[y])
    return g


def gen_caves(rng):
    g = [[BLOCK if rng.random() < 0.47 else EMPTY for _ in range(COLS)]
         for _ in range(ROWS)]
    for _ in range(4):
        n = new_grid()
        for y in range(ROWS):
            for x in range(COLS):
                c = 0
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dx or dy:
                            nx, ny = x + dx, y + dy
                            c += 1 if not inb(nx, ny) or g[ny][nx] == BLOCK else 0
                n[y][x] = BLOCK if c >= 5 or (g[y][x] == BLOCK and c >= 4) else EMPTY
        g = n
    # las cuevas tienden a ser macizas en los bordes: abrimos huecos
    for y in range(ROWS):
        for x in range(COLS):
            if g[y][x] == BLOCK and rng.random() < 0.18:
                g[y][x] = EMPTY
    return g


def gen_pillars(rng):
    g = new_grid()
    for y in range(ROWS):
        for x in range(COLS):
            if x % 2 == 1 and y % 2 == 1:
                g[y][x] = BLOCK
            elif rng.random() < 0.22:
                g[y][x] = BLOCK
    return g


def gen_diamond(rng):
    g = new_grid()
    cx, cy = COLS // 2, ROWS // 2
    step = rng.choice((3, 4))
    for y in range(ROWS):
        for x in range(COLS):
            d = abs(x - cx) + abs(y - cy)
            if d % step == 0 and d > 0 and rng.random() > 0.22:
                g[y][x] = BLOCK
            elif rng.random() < 0.06:
                g[y][x] = BLOCK
    return g


def gen_binary(rng):
    """Ruido binario con 'columnas de datos' que caen."""
    g = new_grid()
    for x in range(COLS):
        if rng.random() < 0.55:
            y0 = rng.randrange(ROWS)
            for y in range(y0, min(ROWS, y0 + rng.randint(2, 6))):
                g[y][x] = BLOCK
    for y in range(ROWS):
        for x in range(COLS):
            if rng.random() < 0.16:
                g[y][x] = BLOCK
    return g


ART = [
    # Llama "Pyro"
    """
    ...............
    .......#.......
    ......###......
    .....##.##.....
    ....##...##....
    ...##..#..##...
    ..##..###..##..
    ..#..##.##..#..
    ..#..#...#..#..
    ..##..#.#..##..
    ...##.....##...
    ....#######....
    ...............
    """,
    # Chip / circuito
    """
    #.#.#.#.#.#.#.#
    ...............
    #.###########.#
    ..#.........#..
    #.#.#######.#.#
    ..#.#.....#.#..
    #.#.#.....#.#.#
    ..#.#.....#.#..
    #.#.###.###.#.#
    ..#.........#..
    #.#####.#####.#
    ...............
    #.#.#.#.#.#.#.#
    """,
    # Calavera rave
    """
    ...............
    ....#######....
    ...#.......#...
    ..#.........#..
    ..#.##...##.#..
    ..#.##...##.#..
    ..#....#....#..
    ...#.......#...
    ....#.#.#.#....
    ....#.#.#.#....
    .....#####.....
    ...............
    .#.#.#.#.#.#.#.
    """,
    # Corazón de bits
    """
    ...............
    ...###...###...
    ..#...#.#...#..
    .#.....#.....#.
    .#...........#.
    .#...........#.
    ..#.........#..
    ...#.......#...
    ....#.....#....
    .....#...#.....
    ......#.#......
    .......#.......
    ...............
    """,
    # Ecualizador
    """
    ...............
    .#.............
    .#...#.........
    .#...#...#.....
    .#...#...#...#.
    .#.#.#...#...#.
    .#.#.#.#.#.#.#.
    .#.#.#.#.#.#.#.
    .#.#.#.#.#.#.#.
    .#.#.#.#.#.#.#.
    ...............
    ###.#######.###
    ...............
    """,
]


def gen_art(rng):
    art = rng.choice(ART)
    rows = [r.strip() for r in art.strip().splitlines()]
    g = new_grid()
    for y in range(ROWS):
        row = (rows[y] if y < len(rows) else "").ljust(COLS, ".")
        for x in range(COLS):
            g[y][x] = BLOCK if row[x] == "#" else EMPTY
    # relleno aleatorio fuera del dibujo para tener munición
    for y in range(ROWS):
        for x in range(COLS):
            if g[y][x] == EMPTY and rng.random() < 0.13:
                g[y][x] = BLOCK
    return g


STYLES = [
    ("LABERINTO CLÁSICO", gen_classic),
    ("ESPIRAL NÚCLEO", gen_spiral),
    ("CIRCUITO ESPEJO", gen_mirror),
    ("CAVERNAS DE DATOS", gen_caves),
    ("BOSQUE DE PILARES", gen_pillars),
    ("ANILLOS DIAMANTE", gen_diamond),
    ("PIXEL ART", gen_art),
    ("TORMENTA BINARIA", gen_binary),
]


# --------------------------------------------------------------------------
# Post-proceso común
# --------------------------------------------------------------------------
def bfs(g, start, passable=lambda v: v == EMPTY):
    dist = {start: 0}
    q = deque([start])
    while q:
        x, y = q.popleft()
        for dx, dy in DIRS:
            nx, ny = x + dx, y + dy
            if inb(nx, ny) and (nx, ny) not in dist and passable(g[ny][nx]):
                dist[(nx, ny)] = dist[(x, y)] + 1
                q.append((nx, ny))
    return dist


def _connect(g, start):
    """Talla pasillos para que todo hueco vacío sea alcanzable."""
    for _ in range(200):
        reach = bfs(g, start)
        lost = [(x, y) for y in range(ROWS) for x in range(COLS)
                if g[y][x] == EMPTY and (x, y) not in reach]
        if not lost:
            return
        src = lost[0]
        prev = {src: None}
        q = deque([src])
        hit = None
        while q and hit is None:
            c = q.popleft()
            for dx, dy in DIRS:
                n = (c[0] + dx, c[1] + dy)
                if inb(*n) and n not in prev:
                    prev[n] = c
                    if n in reach:
                        hit = n
                        break
                    q.append(n)
        while hit is not None:
            g[hit[1]][hit[0]] = EMPTY
            hit = prev[hit]


class Level:
    def __init__(self, number, diff):
        self.number = number
        idx = (number - 1) % len(STYLES)
        self.style_name, gen = STYLES[idx]
        self.palette = idx
        rng = random.Random(number * 7919 + 17)
        self.rng = rng
        g = gen(rng)

        # inicio del jugador: hueco más cercano al centro
        cx, cy = COLS // 2, ROWS // 2 + 1
        g[cy][cx] = EMPTY
        if all(not inb(cx + dx, cy + dy) or g[cy + dy][cx + dx] != EMPTY
               for dx, dy in DIRS):
            g[cy][cx + 1] = EMPTY
        self.start = (cx, cy)
        _connect(g, self.start)

        # garantizamos material suficiente para jugar
        blocks = [(x, y) for y in range(ROWS) for x in range(COLS) if g[y][x] == BLOCK]
        while len(blocks) < 45:
            x, y = rng.randrange(COLS), rng.randrange(ROWS)
            if g[y][x] == EMPTY and abs(x - cx) + abs(y - cy) > 1:
                g[y][x] = BLOCK
                blocks.append((x, y))
        _connect(g, self.start)
        blocks = [(x, y) for y in range(ROWS) for x in range(COLS) if g[y][x] == BLOCK]

        # tres Cristales de Poder
        gems = []
        cands = [b for b in blocks if 1 <= b[0] <= COLS - 2 and 1 <= b[1] <= ROWS - 2]
        rng.shuffle(cands)
        for b in cands:
            if all(abs(b[0] - o[0]) + abs(b[1] - o[1]) > 3 for o in gems):
                gems.append(b)
            if len(gems) == 3:
                break
        for x, y in gems:
            g[y][x] = GEM

        # núcleos (huevos de Glitcher) escondidos en bloques
        n_cores = int(round(min(12, 3 + number // 2) * diff["cores"]))
        pool = [b for b in blocks if b not in gems]
        rng.shuffle(pool)
        self.cores = set(pool[:n_cores])

        # puntos de aparición, lejos del jugador
        dist = bfs(g, self.start)
        far = [c for c, d in dist.items() if d >= 6] or [c for c in dist if c != self.start]
        rng.shuffle(far)
        self.spawns = []
        for c in far:
            if all(abs(c[0] - s[0]) + abs(c[1] - s[1]) >= 3 for s in self.spawns):
                self.spawns.append(c)
            if len(self.spawns) >= 6:
                break
        self.grid = g
