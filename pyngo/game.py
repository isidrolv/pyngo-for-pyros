"""Lógica principal de PYNGO for Pyros."""
import json
import math
import random
import sys

import pygame

from . import fx
from .audio import Jukebox, build_sfx
from .config import (VERSION, TILE, COLS, ROWS, FIELD_X, FIELD_Y, FIELD_W, FIELD_H,
                     SCREEN_W, SCREEN_H, FPS, DIRS, UP, DOWN, LEFT, RIGHT, DIFFICULTIES,
                     PLAYER_SPEED, BLOCK_SPEED, EXTRA_LIFE_AT, PALETTES, ENEMY_COLORS,
                     USER_DIR, SCORES_FILE, SETTINGS_FILE)
from .levels import Level, EMPTY, BLOCK, GEM, bfs, inb

CRUSH_POINTS = [500, 1500, 4000, 8000, 12000, 20000]


def px(x, y):
    """Coordenadas de casilla (float) -> píxel del centro."""
    return FIELD_X + x * TILE + TILE / 2, FIELD_Y + y * TILE + TILE / 2


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    try:
        USER_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception:
        pass


# ------------------------------------------------------------------ entidades
class Mover:
    def __init__(self, cell):
        self.cx, self.cy = cell
        self.tx, self.ty = cell
        self.x, self.y = float(cell[0]), float(cell[1])
        self.dir = DOWN

    @property
    def moving(self):
        return (self.tx, self.ty) != (self.cx, self.cy)

    def start(self, d):
        self.dir = d
        self.tx, self.ty = self.cx + d[0], self.cy + d[1]

    def advance(self, speed, dt):
        """Avanza hacia el destino. Devuelve True al llegar."""
        if not self.moving:
            return False
        dx, dy = self.tx - self.x, self.ty - self.y
        d = abs(dx) + abs(dy)
        mv = speed * dt
        if mv >= d:
            self.x, self.y = float(self.tx), float(self.ty)
            self.cx, self.cy = self.tx, self.ty
            return True
        self.x += math.copysign(mv, dx) if dx else 0
        self.y += math.copysign(mv, dy) if dy else 0
        return False

    def dist(self, o):
        return math.hypot(self.x - o.x, self.y - o.y)


class Player(Mover):
    def __init__(self, cell):
        super().__init__(cell)
        self.push_t = 0.0
        self.invuln = 0.0
        self.action_buf = 0.0
        self.dead_t = 0.0


class Enemy(Mover):
    _seed = 0

    def __init__(self, cell, kind, state="walk"):
        super().__init__(cell)
        self.kind = kind
        self.state = state
        self.timer = 1.0 if state == "hatch" else 0.0
        self.wait = 0.0
        self.drill = None
        Enemy._seed += 1
        self.seed = Enemy._seed * 1.37


class Slider:
    def __init__(self, cell, d, kind, core):
        self.cx, self.cy = cell
        self.d = d
        self.p = 0.0
        self.kind = kind
        self.core = core
        self.carried = []

    @property
    def x(self):
        return self.cx + self.d[0] * self.p

    @property
    def y(self):
        return self.cy + self.d[1] * self.p

    def cells(self):
        return {(self.cx, self.cy), (self.cx + self.d[0], self.cy + self.d[1])}


# ---------------------------------------------------------------------- juego
class Game:
    def __init__(self, screen):
        self.screen = screen
        self.clock = pygame.time.Clock()
        self.t = 0.0
        self.settings = load_json(SETTINGS_FILE, {"difficulty": 1, "music": True,
                                                   "fullscreen": False, "start_level": 1})
        self.scores = load_json(SCORES_FILE, [])
        self.diff_idx = self.settings.get("difficulty", 1)
        self.jukebox = Jukebox()
        if not self.settings.get("music", True):
            self.jukebox.enabled = False
        self.sfx = build_sfx()
        self.bloom = fx.Bloom()
        self.bg = fx.Background()
        self.parts = fx.Particles()
        self.texts = fx.FloatTexts()
        self.tiles = {}
        self.menu_idx = 0
        self.state = "title"
        self.state_t = 0.0
        self.shake = 0.0
        self.flash = 0.0
        self.shock_side, self.shock_t = None, 0.0
        self.entry_name = ""
        self.joy = None
        self._init_joystick()
        self.level = None
        self.palette = PALETTES[0]
        self.demo_level = Level(random.randint(1, 8), DIFFICULTIES[1])

    # ------------------------------------------------------------ utilidades
    def _init_joystick(self):
        try:
            pygame.joystick.init()
            if pygame.joystick.get_count():
                self.joy = pygame.joystick.Joystick(0)
        except pygame.error:
            self.joy = None

    @property
    def diff(self):
        return DIFFICULTIES[self.diff_idx]

    def play(self, name):
        s = self.sfx.get(name)
        if s:
            s.play()

    def tile(self, pal_idx):
        if pal_idx not in self.tiles:
            p = PALETTES[pal_idx]
            self.tiles[pal_idx] = (fx.make_block(p["main"], p["alt"]), fx.make_block_glow(p["main"]),
                                   fx.make_block(p["alt"], p["main"]))
        return self.tiles[pal_idx]

    def save_settings(self):
        self.settings["difficulty"] = self.diff_idx
        self.settings["music"] = self.jukebox.enabled
        save_json(SETTINGS_FILE, self.settings)

    def set_fullscreen(self, on):
        """Elige pantalla completa o ventana: recrea el display con los mismos
        flags que el arranque (SCALED + vsync) y persiste la elección."""
        on = bool(on)
        flags = pygame.SCALED | (pygame.FULLSCREEN if on else 0)
        try:
            try:
                self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags, vsync=1)
            except pygame.error:
                self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
        except pygame.error:
            return                                    # conserva el modo actual
        self.settings["fullscreen"] = on
        self.save_settings()

    # ------------------------------------------------------------- partida
    def new_game(self):
        self.score = 0
        self.lives = self.diff["lives"]
        self.next_life = 0
        self.level_no = self.settings.get("start_level", 1)
        self.load_level()

    def load_level(self):
        self.level = lv = Level(self.level_no, self.diff)
        self.grid = lv.grid
        self.cores = set(lv.cores)
        self.palette = PALETTES[lv.palette]
        self.player = Player(lv.start)
        self.sliders = []
        self.enemies = []
        self.parts.items.clear()
        self.texts.items.clear()
        self.level_time = 0.0
        self.gem_bonus_done = False
        self.overclock = False
        self.hatch_delay = 0.0
        self.distmap = {}
        self.distmap_t = 0.0
        self.active_target = self.diff["active"] + (1 if self.level_no >= 10 else 0)
        for c in lv.spawns[: self.active_target]:
            self.enemies.append(Enemy(c, self.pick_kind()))
        self.total_enemies = len(self.enemies) + len(self.cores)
        self.set_state("intro")

    def pick_kind(self):
        r = random.random()
        n = self.level_no
        if n >= self.diff["breaker_from"] and r < 0.25:
            return "breaker"
        if r < min(0.65, 0.1 + 0.06 * n + self.diff["chase"] * 0.3):
            return "hunter"
        return "drone"

    def set_state(self, s):
        self.state = s
        self.state_t = 0.0

    def add_score(self, pts, x=None, y=None, color=(255, 255, 255)):
        pts = int(pts * self.diff["mult"] / 10) * 10
        self.score += pts
        if x is not None:
            self.texts.add(*px(x, y), str(pts), color)
        thresholds = list(EXTRA_LIFE_AT)
        while self.next_life < len(thresholds) and self.score >= thresholds[self.next_life]:
            self.next_life += 1
            self.lives += 1
            self.play("life")
            self.texts.add(FIELD_X + FIELD_W / 2, FIELD_Y + 40, "¡VIDA EXTRA!", (120, 255, 120), 44)

    # -------------------------------------------------------- consultas mapa
    def slider_cells(self):
        s = set()
        for sl in self.sliders:
            s |= sl.cells()
        return s

    def walkable(self, x, y, occ=None):
        if not inb(x, y) or self.grid[y][x] != EMPTY:
            return False
        return (x, y) not in (occ if occ is not None else self.slider_cells())

    def free_for_block(self, x, y, me=None):
        if not inb(x, y) or self.grid[y][x] != EMPTY:
            return False
        p = self.player
        if (x, y) in ((p.cx, p.cy), (p.tx, p.ty)):
            return False
        for sl in self.sliders:
            if sl is not me and (x, y) in sl.cells():
                return False
        return True

    # ------------------------------------------------------------ acciones
    def player_action(self):
        p = self.player
        d = p.dir
        fx_, fy_ = p.cx + d[0], p.cy + d[1]
        p.push_t = 0.25
        if not inb(fx_, fy_):
            self.wall_shock(d)
            return
        v = self.grid[fy_][fx_]
        if v not in (BLOCK, GEM):
            return
        if any((fx_, fy_) in sl.cells() for sl in self.sliders):
            return
        bx, by = fx_ + d[0], fy_ + d[1]
        if self.free_for_block(bx, by):
            core = (fx_, fy_) in self.cores
            self.cores.discard((fx_, fy_))
            self.grid[fy_][fx_] = EMPTY
            self.sliders.append(Slider((fx_, fy_), d, v, core))
            self.play("push")
        elif v == BLOCK:
            self.break_block(fx_, fy_, by_player=True)
        else:
            self.play("clink")

    def break_block(self, x, y, by_player):
        self.grid[y][x] = EMPTY
        cx, cy = px(x, y)
        col = self.palette["main"]
        if (x, y) in self.cores:
            self.cores.discard((x, y))
            self.parts.burst(cx, cy, (255, 60, 160), 30, 300)
            if by_player:
                self.add_score(500, x, y, (255, 120, 200))
                self.play("core")
            self.total_enemies -= 1
        else:
            if by_player:
                self.add_score(30)
        self.parts.burst(cx, cy, col, 18, 240, 0.6, 5)
        self.parts.burst(cx, cy, (255, 255, 255), 6, 160, 0.4, 3)
        self.play("break")

    def wall_shock(self, d):
        side = {LEFT: "L", RIGHT: "R", UP: "U", DOWN: "D"}[d]
        self.shock_side, self.shock_t = side, 0.5
        self.shake = max(self.shake, 6)
        self.play("shock")
        for e in self.enemies:
            if e.state not in ("walk", "drill", "stunned"):
                continue
            ex, ey = round(e.x), round(e.y)
            hit = ((side == "L" and ex == 0) or (side == "R" and ex == COLS - 1) or
                   (side == "U" and ey == 0) or (side == "D" and ey == ROWS - 1))
            if hit:
                self.stun(e, self.diff["stun"])

    def stun(self, e, dur):
        if e.state == "drill":
            e.drill = None
        e.state = "stunned"
        e.timer = dur

    # ----------------------------------------------------------- actualizar
    def update_play(self, dt, inp):
        self.level_time += dt
        if not self.overclock and self.level_time > self.diff["overclock"]:
            self.overclock = True
            self.texts.add(FIELD_X + FIELD_W / 2, FIELD_Y + FIELD_H / 2, "¡OVERCLOCK!", (255, 80, 80), 64)
            self.play("shock")
        self.update_player(dt, inp)
        self.update_sliders(dt)
        self.update_enemies(dt)
        self.update_hatching(dt)
        if self.state == "play" and not self.enemies and not self.cores:
            self.level_clear()

    def update_player(self, dt, inp):
        p = self.player
        p.push_t = max(0.0, p.push_t - dt)
        p.invuln = max(0.0, p.invuln - dt)
        p.action_buf = max(0.0, p.action_buf - dt)
        if inp["action"]:
            p.action_buf = 0.18
        if p.moving:
            if not self.walkable(p.tx, p.ty) and (p.tx, p.ty) != (p.cx, p.cy):
                # algo bloqueó el destino: volver
                p.tx, p.ty = p.cx, p.cy
            p.advance(PLAYER_SPEED, dt)
            if p.moving:
                return
        if p.action_buf > 0:
            if inp["dir"]:
                p.dir = inp["dir"]
            p.action_buf = 0
            self.player_action()
            return
        d = inp["dir"]
        if d:
            p.dir = d
            if self.walkable(p.cx + d[0], p.cy + d[1]):
                p.start(d)
                p.advance(PLAYER_SPEED, dt)

    def update_sliders(self, dt):
        for sl in list(self.sliders):
            mv = BLOCK_SPEED * dt
            stopped = False
            while mv > 0:
                step = min(mv, 1.0 - sl.p)
                sl.p += step
                mv -= step
                if sl.p >= 1.0 - 1e-9:
                    sl.cx += sl.d[0]
                    sl.cy += sl.d[1]
                    sl.p = 0.0
                    nx, ny = sl.cx + sl.d[0], sl.cy + sl.d[1]
                    if not self.free_for_block(nx, ny, me=sl):
                        stopped = True
                        break
            self.carry(sl)
            if stopped:
                self.stop_slider(sl)

    def carry(self, sl):
        dx, dy = sl.d
        for e in self.enemies:
            if e.state not in ("walk", "stunned", "drill", "hatch") or e in sl.carried:
                continue
            along = (e.x - sl.x) * dx + (e.y - sl.y) * dy
            perp = abs(e.y - sl.y) if dx else abs(e.x - sl.x)
            if -0.2 <= along <= 0.85 and perp < 0.55:
                e.state = "carried"
                sl.carried.append(e)
        for e in sl.carried:
            e.x, e.y = sl.x + dx * 0.45, sl.y + dy * 0.45

    def stop_slider(self, sl):
        self.sliders.remove(sl)
        x, y = sl.cx, sl.cy
        self.grid[y][x] = sl.kind
        if sl.core:
            self.cores.add((x, y))
        victims = list(sl.carried)
        for e in self.enemies:
            if e not in victims and e.state in ("walk", "stunned", "drill") and \
                    (round(e.x), round(e.y)) == (x, y):
                victims.append(e)
        if victims:
            pts = sum(CRUSH_POINTS[min(i, len(CRUSH_POINTS) - 1)] for i in range(len(victims)))
            for e in victims:
                self.kill_enemy(e)
            self.add_score(pts, x, y, (255, 240, 80))
            self.shake = max(self.shake, 6 + 4 * len(victims))
            self.play("crush")
        else:
            self.shake = max(self.shake, 2)
        cx, cy = px(x, y)
        self.parts.burst(cx - sl.d[0] * 20, cy - sl.d[1] * 20, (255, 255, 255), 8, 120, 0.3, 2, 0)
        if sl.kind == GEM:
            self.check_gems()

    def kill_enemy(self, e):
        if e in self.enemies:
            self.enemies.remove(e)
            self.total_enemies -= 1
        cx, cy = px(e.x, e.y)
        self.parts.burst(cx, cy, ENEMY_COLORS[e.kind], 34, 320, 0.9, 5)
        self.parts.burst(cx, cy, (255, 255, 255), 10, 200, 0.5, 3)
        self.hatch_delay = max(self.hatch_delay, 1.0)

    def check_gems(self):
        if self.gem_bonus_done:
            return
        gems = [(x, y) for y in range(ROWS) for x in range(COLS) if self.grid[y][x] == GEM]
        if len(gems) != 3:
            return
        xs = sorted(g[0] for g in gems)
        ys = sorted(g[1] for g in gems)
        row = len(set(ys)) == 1 and xs[2] - xs[0] == 2
        col = len(set(xs)) == 1 and ys[2] - ys[0] == 2
        if not (row or col):
            return
        self.gem_bonus_done = True
        edge = any(g[0] in (0, COLS - 1) or g[1] in (0, ROWS - 1) for g in gems)
        bonus = 5000 if edge else 10000
        self.add_score(bonus)
        self.texts.add(FIELD_X + FIELD_W / 2, FIELD_Y + FIELD_H / 2,
                       f"¡CRISTALES ALINEADOS! +{int(bonus * self.diff['mult'])}", (255, 120, 255), 46)
        self.flash = 0.6
        self.play("gem")
        for e in self.enemies:
            if e.state in ("walk", "drill"):
                self.stun(e, 6.0)
        for g in gems:
            self.parts.burst(*px(*g), (255, 100, 255), 40, 380, 1.2, 5)

    def enemy_speed(self, e):
        base = min(4.6, 2.5 + 0.13 * self.level_no) * self.diff["speed"]
        base *= {"drone": 1.0, "hunter": 0.95, "breaker": 0.85}[e.kind]
        if len(self.enemies) == 1 and not self.cores:
            base *= 1.3
        if self.overclock:
            base *= 1.25
        return min(base, 6.2)

    def update_enemies(self, dt):
        self.distmap_t -= dt
        p = self.player
        if self.distmap_t <= 0:
            self.distmap_t = 0.25
            self.distmap = bfs(self.grid, (p.cx, p.cy))
        occ = self.slider_cells()
        for e in list(self.enemies):
            if e.state == "carried":
                continue
            if e.state == "stunned":
                e.timer -= dt
                if e.timer <= 0:
                    e.state = "walk"
            elif e.state == "drill":
                e.timer -= dt
                if e.timer <= 0:
                    x, y = e.drill
                    e.drill = None
                    e.state = "walk"
                    if inb(x, y) and self.grid[y][x] == BLOCK and (x, y) not in occ:
                        self.break_block(x, y, by_player=False)
            elif e.state == "walk":
                if e.wait > 0:
                    e.wait -= dt
                else:
                    if e.moving and not self.walkable(e.tx, e.ty, occ):
                        e.tx, e.ty = e.cx, e.cy           # destino tapado: retrocede
                        e.cx, e.cy = round(e.x), round(e.y)
                        if (e.cx, e.cy) == (e.tx, e.ty):
                            e.x, e.y = float(e.cx), float(e.cy)
                    if e.moving:
                        e.advance(self.enemy_speed(e), dt)
                    if not e.moving:
                        self.enemy_think(e, occ)
            # colisión con el jugador
            if self.state == "play" and e.state in ("walk", "drill", "stunned"):
                if e.dist(p) < 0.62:
                    if e.state == "stunned":
                        self.kill_enemy(e)
                        self.add_score(100, e.x, e.y, (180, 255, 255))
                        self.play("stomp")
                    elif p.invuln <= 0:
                        self.player_die()
                        return

    def enemy_think(self, e, occ):
        rng = random.random
        p = self.player
        if e.kind == "breaker" and rng() < 0.3:
            ddx, ddy = p.cx - e.cx, p.cy - e.cy
            d = (int(math.copysign(1, ddx)), 0) if abs(ddx) >= abs(ddy) and ddx else \
                (0, int(math.copysign(1, ddy))) if ddy else None
            if d:
                bx, by = e.cx + d[0], e.cy + d[1]
                if inb(bx, by) and self.grid[by][bx] == BLOCK and (bx, by) not in self.cores \
                        and (bx, by) not in occ:
                    e.state, e.timer, e.drill, e.dir = "drill", 0.9, (bx, by), d
                    return
        opts = [d for d in DIRS if self.walkable(e.cx + d[0], e.cy + d[1], occ)]
        if not opts:
            e.wait = 0.25
            return
        rev = (-e.dir[0], -e.dir[1])
        if len(opts) > 1 and rev in opts:
            opts.remove(rev)
        chase_p = 0.85 if e.kind == "hunter" else self.diff["chase"] * min(1.0, 0.5 + self.level_no * 0.05)
        if self.overclock:
            chase_p = min(1.0, chase_p + 0.2)
        if self.distmap and rng() < chase_p:
            random.shuffle(opts)
            d = min(opts, key=lambda d: self.distmap.get((e.cx + d[0], e.cy + d[1]), 999))
        elif e.dir in opts and rng() < 0.6:
            d = e.dir
        else:
            d = random.choice(opts)
        e.start(d)

    def update_hatching(self, dt):
        for e in self.enemies:
            if e.state == "hatch":
                e.timer -= dt
                if e.timer <= 0:
                    e.state = "walk"
        self.hatch_delay = max(0.0, self.hatch_delay - dt)
        live = len(self.enemies)
        if live < self.active_target and self.cores and self.hatch_delay <= 0:
            occ = self.slider_cells()
            cands = [c for c in self.cores if c not in occ]
            if not cands:
                return
            # eclosiona el núcleo más alejado del jugador
            p = self.player
            c = max(cands, key=lambda c: abs(c[0] - p.cx) + abs(c[1] - p.cy) + random.random() * 4)
            self.cores.discard(c)
            self.grid[c[1]][c[0]] = EMPTY
            self.enemies.append(Enemy(c, self.pick_kind(), state="hatch"))
            self.hatch_delay = 0.8
            self.play("hatch")

    def player_die(self):
        self.lives -= 1
        self.play("death")
        self.shake = 14
        cx, cy = px(self.player.x, self.player.y)
        self.parts.burst(cx, cy, (255, 140, 30), 60, 360, 1.3, 6)
        self.parts.burst(cx, cy, (255, 240, 120), 30, 200, 1.0, 4)
        self.set_state("dying")

    def respawn(self):
        lv = self.level
        start = lv.start
        if self.grid[start[1]][start[0]] != EMPTY:
            dist = bfs(self.grid, start, passable=lambda v: True)
            empties = [c for c in dist if self.grid[c[1]][c[0]] == EMPTY]
            start = min(empties, key=lambda c: dist[c])
        self.player = Player(start)
        self.player.invuln = 2.5
        # alejar a los enemigos del punto de reaparición
        dist = bfs(self.grid, start)
        far = sorted(dist, key=lambda c: -dist[c])[:12]
        for e in self.enemies:
            if e.state == "carried":
                continue
            if abs(e.x - start[0]) + abs(e.y - start[1]) < 5 and far:
                c = random.choice(far)
                e.cx, e.cy = e.tx, e.ty = c
                e.x, e.y = float(c[0]), float(c[1])
            if e.state != "hatch":
                e.state = "walk"
        self.set_state("play")

    def level_clear(self):
        t = self.level_time
        self.time_bonus = (5000 if t < 20 else 2000 if t < 30 else 1000 if t < 45 else
                           500 if t < 60 else 200 if t < 90 else 0)
        self.play("clear")
        self.set_state("clear")
        self.bonus_given = False

    # ------------------------------------------------------------ entrada
    def read_input(self, events):
        keys = pygame.key.get_pressed()
        d = None
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            d = LEFT
        elif keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            d = RIGHT
        elif keys[pygame.K_UP] or keys[pygame.K_w]:
            d = UP
        elif keys[pygame.K_DOWN] or keys[pygame.K_s]:
            d = DOWN
        action = any(ev.type == pygame.KEYDOWN and ev.key in
                     (pygame.K_SPACE, pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_z, pygame.K_x)
                     for ev in events)
        if self.joy:
            try:
                ax, ay = self.joy.get_axis(0), self.joy.get_axis(1)
                hx, hy = self.joy.get_hat(0) if self.joy.get_numhats() else (0, 0)
                if hx or hy:
                    ax, ay = hx, -hy
                if abs(ax) > 0.5 and abs(ax) >= abs(ay):
                    d = RIGHT if ax > 0 else LEFT
                elif abs(ay) > 0.5:
                    d = DOWN if ay > 0 else UP
            except pygame.error:
                pass
            action = action or any(ev.type == pygame.JOYBUTTONDOWN and ev.button in (0, 1, 2)
                                   for ev in events)
        return {"dir": d, "action": action}

    # ------------------------------------------------------------- bucle
    def run(self):
        while True:
            dt = min(self.clock.tick(FPS) / 1000.0, 1 / 30)
            self.frame(dt, pygame.event.get())

    def frame(self, dt, events):
        self.t += dt
        self.state_t += dt
        for ev in events:
            if ev.type == pygame.QUIT:
                self.quit()
            self.jukebox.handle_event(ev)
            if ev.type == pygame.KEYDOWN:
                self.on_key(ev)
            if ev.type == pygame.JOYDEVICEADDED and not self.joy:
                self._init_joystick()
        self.jukebox.update()
        inp = self.read_input(events)
        st = self.state
        if st == "intro":
            if self.state_t > 2.6 or (inp["action"] and self.state_t > 0.6):
                self.set_state("play")
        elif st == "play":
            self.update_play(dt, inp)
        elif st == "dying":
            self.player.dead_t = min(1.0, self.state_t / 0.8)
            self.update_sliders(dt)
            if self.state_t > 2.0:
                if self.lives > 0:
                    self.respawn()
                else:
                    self.game_over()
        elif st == "clear":
            if self.state_t > 1.2 and not self.bonus_given:
                self.bonus_given = True
                if self.time_bonus:
                    self.add_score(self.time_bonus)
            if self.state_t > 4.0 or (inp["action"] and self.state_t > 1.5):
                if not self.bonus_given:
                    self.bonus_given = True
                    self.add_score(self.time_bonus)
                self.level_no += 1
                self.load_level()
        self.parts.update(dt)
        self.texts.update(dt)
        self.shake = max(0.0, self.shake - dt * 30)
        self.flash = max(0.0, self.flash - dt)
        self.shock_t = max(0.0, self.shock_t - dt)
        self.draw()

    def game_over(self):
        self.set_state("gameover")
        top = sorted(self.scores, key=lambda s: -s["score"])[:8]
        self.qualifies = self.score > 0 and (len(top) < 8 or self.score > top[-1]["score"])
        self.entry_name = ""

    def quit(self):
        self.save_settings()
        pygame.quit()
        sys.exit(0)

    def on_key(self, ev):
        k = ev.key
        if k == pygame.K_F11 or (k == pygame.K_RETURN and ev.mod & pygame.KMOD_ALT):
            self.set_fullscreen(not self.settings.get("fullscreen", False))
            return
        if k == pygame.K_m:
            self.jukebox.toggle()
            self.save_settings()
            return
        if k == pygame.K_n and self.jukebox.enabled:
            self.jukebox.next()
            return
        st = self.state
        if st == "title":
            self.menu_key(k)
        elif st in ("play", "intro") and k in (pygame.K_ESCAPE, pygame.K_p):
            self.set_state("pause")
        elif st == "pause":
            if k in (pygame.K_ESCAPE, pygame.K_p, pygame.K_RETURN):
                self.set_state("play")
            elif k == pygame.K_q:
                self.set_state("title")
        elif st == "gameover" and self.state_t > 1.0:
            if self.qualifies:
                if k == pygame.K_RETURN:
                    self.scores.append({"name": self.entry_name or "PYR", "score": self.score,
                                        "level": self.level_no, "diff": self.diff["name"]})
                    self.scores = sorted(self.scores, key=lambda s: -s["score"])[:8]
                    save_json(SCORES_FILE, self.scores)
                    self.set_state("title")
                elif k == pygame.K_BACKSPACE:
                    self.entry_name = self.entry_name[:-1]
                elif ev.unicode and ev.unicode.isalnum() and len(self.entry_name) < 6:
                    self.entry_name += ev.unicode.upper()
            elif k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
                self.set_state("title")

    MENU = ["JUGAR", "DIFICULTAD", "NIVEL INICIAL", "MÚSICA", "PANTALLA COMPLETA", "SALIR"]

    def menu_key(self, k):
        n = len(self.MENU)
        item = self.MENU[self.menu_idx]
        delta = 0
        if k in (pygame.K_UP, pygame.K_w):
            self.menu_idx = (self.menu_idx - 1) % n
            self.play("menu")
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.menu_idx = (self.menu_idx + 1) % n
            self.play("menu")
        elif k in (pygame.K_LEFT, pygame.K_a):
            delta = -1
        elif k in (pygame.K_RIGHT, pygame.K_d):
            delta = 1
        elif k in (pygame.K_RETURN, pygame.K_SPACE):
            if item == "JUGAR":
                self.save_settings()
                self.new_game()
            elif item == "SALIR":
                self.quit()
            else:
                delta = 1
        elif k == pygame.K_ESCAPE:
            self.quit()
        if delta:
            self.play("menu")
            if item == "DIFICULTAD":
                self.diff_idx = (self.diff_idx + delta) % len(DIFFICULTIES)
            elif item == "NIVEL INICIAL":
                lv = self.settings.get("start_level", 1) + delta
                self.settings["start_level"] = max(1, min(16, lv))
            elif item == "MÚSICA":
                self.jukebox.toggle()
            elif item == "PANTALLA COMPLETA":
                self.set_fullscreen(not self.settings.get("fullscreen", False))
            self.save_settings()

    # ------------------------------------------------------------- dibujo
    def draw(self):
        scr = self.screen
        glow = self.bloom.surf
        self.bloom.clear()
        beat = self.jukebox.beat_phase() if self.jukebox.current else (self.t * 2.1) % 1.0
        if self.state == "title":
            self.draw_title(scr, glow, beat)
        else:
            self.draw_world(scr, glow, beat)
            self.draw_hud(scr, glow)
            self.draw_overlays(scr, glow)
        self.bloom.apply(scr, 2)
        if self.flash > 0:
            f = pygame.Surface((SCREEN_W, SCREEN_H))
            f.fill((255, 255, 255))
            f.set_alpha(int(180 * self.flash / 0.6))
            scr.blit(f, (0, 0))
        self.bg.overlay(scr)
        pygame.display.flip()

    def draw_grid_blocks(self, scr, glow, grid, cores, pal_idx, ox, oy, hint):
        block, block_glow, core_tile = self.tile(pal_idx)
        for y in range(ROWS):
            row = grid[y]
            for x in range(COLS):
                v = row[x]
                if v == EMPTY:
                    continue
                X, Y = FIELD_X + x * TILE + ox, FIELD_Y + y * TILE + oy
                if v == BLOCK:
                    if (x, y) in cores and hint(x, y):
                        scr.blit(core_tile, (X, Y))
                    else:
                        scr.blit(block, (X, Y))
                    glow.blit(block_glow, (X, Y), special_flags=pygame.BLEND_ADD)
                else:
                    fx.draw_gem(scr, glow, X + TILE / 2, Y + TILE / 2, self.t + x)

    def draw_world(self, scr, glow, beat):
        pal = self.palette
        ox = random.uniform(-self.shake, self.shake) if self.shake else 0
        oy = random.uniform(-self.shake, self.shake) if self.shake else 0
        self.bg.draw(scr, self.t, beat, pal)
        self.bg.draw_field(scr, glow, pal, beat, ox, oy, self.shock_side, self.shock_t)
        intro = self.state == "intro"

        def hint(x, y):
            if intro:
                return int(self.state_t * 8) % 2 == 0
            if self.diff["core_hint"]:
                return (self.t + (x * 7 + y * 3) % 5) % 5 < 0.25
            return False

        self.draw_grid_blocks(scr, glow, self.grid, self.cores, self.level.palette, ox, oy, hint)
        block = self.tile(self.level.palette)[0]
        for sl in self.sliders:
            X, Y = px(sl.x, sl.y)
            if sl.kind == GEM:
                fx.draw_gem(scr, glow, X + ox, Y + oy, self.t)
            else:
                # estela
                for k in (3, 2, 1):
                    tr = block.copy()
                    tr.set_alpha(40 * (4 - k))
                    scr.blit(tr, (X - TILE / 2 - sl.d[0] * k * 10 + ox, Y - TILE / 2 - sl.d[1] * k * 10 + oy))
                scr.blit(block, (X - TILE / 2 + ox, Y - TILE / 2 + oy))
                pygame.draw.rect(glow, pal["main"], (X - TILE / 2 + ox, Y - TILE / 2 + oy, TILE, TILE), 4,
                                 border_radius=7)
        for e in self.enemies:
            X, Y = px(e.x, e.y)
            if e.state == "carried":
                X += random.uniform(-2, 2)
            fx.draw_glitcher(scr, glow, X + ox, Y + oy, ENEMY_COLORS[e.kind], self.t, e.seed,
                             e.state if not intro else "walk", e.dir, e.timer)
            if e.state == "drill" and e.drill:
                tx, ty = px(*e.drill)
                fx.draw_drill(scr, X + ox, Y + oy, tx + ox, ty + oy, self.t)
        p = self.player
        X, Y = px(p.x, p.y)
        if self.state == "dying":
            fx.draw_pyro(scr, glow, X + ox, Y + oy, p.dir, self.t, dead=p.dead_t)
        else:
            fx.draw_pyro(scr, glow, X + ox, Y + oy, p.dir, self.t if p.moving else self.t * 0.3,
                         push=p.push_t / 0.25, alpha=128 if p.invuln > 0 else 255)
        self.parts.draw(scr, glow)
        self.texts.draw(scr, glow)

    def draw_hud(self, scr, glow):
        pal = self.palette
        # barra superior
        fx.text(scr, f"NIVEL {self.level_no:02d}", 40, pal["main"], (FIELD_X, 18), glow=glow)
        fx.text(scr, self.level.style_name, 28, pal["alt"], (FIELD_X + 160, 26))
        fx.text(scr, f"{self.score:08d}", 48, (255, 255, 255), (FIELD_X + FIELD_W, 16), "topright", glow=glow)
        # panel lateral
        X = FIELD_X + FIELD_W + 28
        W = SCREEN_W - X - 16
        panel = pygame.Surface((W, SCREEN_H - 32), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 120))
        scr.blit(panel, (X - 8, 16))
        pygame.draw.rect(scr, fx.scale(pal["main"], 0.6), (X - 8, 16, W, SCREEN_H - 32), 2, border_radius=8)
        y = 26
        fx.text(scr, "PYNGO", 64, pal["main"], (X + W / 2 - 8, y), "midtop", glow=glow)
        y += 50
        fx.text(scr, "for Pyros", 26, pal["alt"], (X + W / 2 - 8, y), "midtop")
        y += 42
        best = max([s["score"] for s in self.scores] + [self.score])
        for label, val in (("RÉCORD", f"{best:08d}"), ("DIFICULTAD", self.diff["name"])):
            fx.text(scr, label, 22, (160, 160, 200), (X, y))
            fx.text(scr, val, 32, (255, 255, 255), (X, y + 18))
            y += 54
        fx.text(scr, "VIDAS", 22, (160, 160, 200), (X, y))
        for i in range(min(self.lives, 5)):
            fx.draw_pyro(scr, glow, X + 18 + i * 38, y + 44, DOWN, self.t * 0.2 + i)
        if self.lives > 5:
            fx.text(scr, f"+{self.lives - 5}", 28, (255, 200, 120), (X + 200, y + 36))
        y += 74
        fx.text(scr, "GLITCHERS", 22, (160, 160, 200), (X, y))
        remaining = len(self.enemies) + len(self.cores)
        fx.text(scr, f"{remaining:02d} / {max(self.total_enemies, remaining):02d}", 32, (255, 120, 200), (X, y + 18))
        y += 54
        fx.text(scr, "TIEMPO", 22, (160, 160, 200), (X, y))
        col = (255, 80, 80) if self.overclock else (255, 255, 255)
        fx.text(scr, f"{int(self.level_time // 60)}:{int(self.level_time % 60):02d}", 32, col, (X, y + 18))
        if self.overclock and int(self.t * 4) % 2:
            fx.text(scr, "OVERCLOCK", 26, (255, 60, 60), (X + 80, y + 22), glow=glow)
        y += 60
        fx.text(scr, "MÚSICA", 22, (160, 160, 200), (X, y))
        name = self.jukebox.status if self.jukebox.enabled else "Silencio (M)"
        fx.text(scr, name[:20], 26, pal["alt"], (X, y + 18))
        y += 56
        for line in ("Flechas/WASD: mover", "Espacio: empujar/romper",
                     "Espacio en muro: descarga", "P: pausa   M: música", "N: siguiente tema",
                     "F11: pantalla completa"):
            fx.text(scr, line, 20, (130, 130, 170), (X, y), shadow=False)
            y += 19

    def draw_overlays(self, scr, glow):
        cx, cy = FIELD_X + FIELD_W / 2, FIELD_Y + FIELD_H / 2
        st = self.state
        if st == "intro":
            k = min(1.0, self.state_t * 3)
            band = pygame.Surface((FIELD_W, 150), pygame.SRCALPHA)
            band.fill((0, 0, 0, int(170 * k)))
            scr.blit(band, (FIELD_X, cy - 75))
            fx.text(scr, f"NIVEL {self.level_no}", 76, self.palette["main"], (cx, cy - 28), "center", glow=glow)
            fx.text(scr, self.level.style_name, 40, self.palette["alt"], (cx, cy + 26), "center")
            fx.text(scr, "¡Memoriza los núcleos que parpadean!", 24, (220, 220, 255), (cx, cy + 58), "center")
        elif st == "pause":
            self._dim(scr)
            fx.text(scr, "PAUSA", 90, (255, 255, 255), (cx, cy - 20), "center", glow=glow)
            fx.text(scr, "P/Esc: continuar    Q: salir al menú", 30, (200, 200, 255), (cx, cy + 40), "center")
        elif st == "clear":
            band = pygame.Surface((FIELD_W, 200), pygame.SRCALPHA)
            band.fill((0, 0, 0, 180))
            scr.blit(band, (FIELD_X, cy - 100))
            fx.text(scr, "¡SISTEMA LIMPIO!", 72, (120, 255, 160), (cx, cy - 45), "center", glow=glow)
            t = self.level_time
            fx.text(scr, f"Tiempo: {int(t)} s", 34, (255, 255, 255), (cx, cy + 10), "center")
            if self.state_t > 1.2:
                b = int(self.time_bonus * self.diff["mult"])
                fx.text(scr, f"BONUS DE TIEMPO: {b}" if b else "Sin bonus de tiempo",
                        38, (255, 230, 80), (cx, cy + 52), "center", glow=glow)
        elif st == "gameover":
            self._dim(scr)
            fx.text(scr, "GAME OVER", 100, (255, 60, 90), (cx, cy - 80), "center", glow=glow)
            fx.text(scr, f"Puntuación: {self.score}", 40, (255, 255, 255), (cx, cy - 10), "center")
            if self.qualifies:
                fx.text(scr, "¡NUEVO RÉCORD! Escribe tu nombre:", 32, (255, 230, 80), (cx, cy + 40), "center")
                cur = "_" if int(self.t * 3) % 2 else " "
                fx.text(scr, self.entry_name + cur, 60, (0, 255, 255), (cx, cy + 90), "center", glow=glow)
                fx.text(scr, "Enter para guardar", 24, (180, 180, 220), (cx, cy + 135), "center")
            else:
                fx.text(scr, "Pulsa Enter", 30, (200, 200, 255), (cx, cy + 50), "center")

    def _dim(self, scr):
        d = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        d.fill((0, 0, 0, 160))
        scr.blit(d, (0, 0))

    def draw_title(self, scr, glow, beat):
        lv = self.demo_level
        pal = PALETTES[lv.palette]
        self.palette = pal
        self.bg.draw(scr, self.t, beat, pal)
        # tablero demo desvanecido de fondo
        demo = pygame.Surface((SCREEN_W, SCREEN_H))
        demo.set_colorkey((0, 0, 0))
        dummy = pygame.Surface((SCREEN_W, SCREEN_H))
        self.draw_grid_blocks(demo, dummy, lv.grid, set(), lv.palette, 0, 0, lambda x, y: False)
        demo.set_alpha(55)
        scr.blit(demo, (0, 0))
        cx = SCREEN_W // 2
        pulse = 1 + 0.04 * (1 - beat)
        title = fx.font(int(170 * pulse)).render("PYNGO", True, pal["main"])
        r = title.get_rect(center=(cx, 150))
        red = fx.font(int(170 * pulse)).render("PYNGO", True, (255, 0, 80))
        cyan = fx.font(int(170 * pulse)).render("PYNGO", True, (0, 200, 255))
        off = 4 + (8 if int(self.t * 6) % 13 == 0 else 0)
        glow.blit(red, r.move(-off, 0))
        glow.blit(cyan, r.move(off, 0))
        scr.blit(title, r)
        glow.blit(title, r)
        fx.text(scr, "for  PYROS", 56, pal["alt"], (cx, 240), "center", glow=glow)
        fx.text(scr, "Empuja bloques de neón. Aplasta Glitchers. Alinea los cristales.",
                26, (200, 200, 240), (cx, 285), "center")
        items = []
        for it in self.MENU:
            v = ""
            if it == "DIFICULTAD":
                v = f"<  {self.diff['name']}  >"
            elif it == "NIVEL INICIAL":
                v = f"<  {self.settings.get('start_level', 1)}  >"
            elif it == "MÚSICA":
                v = "SÍ" if self.jukebox.enabled else "NO"
            elif it == "PANTALLA COMPLETA":
                v = "SÍ" if self.settings.get("fullscreen") else "NO"
            items.append((it, v))
        y = 340
        for i, (it, v) in enumerate(items):
            sel = i == self.menu_idx
            col = (255, 255, 255) if sel else (150, 150, 190)
            label = f"{it}   {v}" if v else it
            if sel:
                fx.text(scr, ">", 40, pal["main"], (cx - 230, y), "midleft", glow=glow)
            fx.text(scr, label, 40 if sel else 34, col, (cx, y), "center", glow=glow if sel else None)
            y += 44
        # mini-guía de enemigos
        y = 620
        for i, (k, desc) in enumerate((("drone", "DRONE: deambula"), ("hunter", "HUNTER: te persigue"),
                                       ("breaker", "BREAKER: perfora bloques"))):
            x = 180 + i * 260
            fx.draw_glitcher(scr, glow, x, y, ENEMY_COLORS[k], self.t, i * 3)
            fx.text(scr, desc, 22, ENEMY_COLORS[k], (x + 28, y), "midleft")
        # récords
        top = sorted(self.scores, key=lambda s: -s["score"])[:3]
        if top:
            s = "   ".join(f"{t['name']} {t['score']}" for t in top)
            fx.text(scr, "RÉCORDS: " + s, 24, (255, 230, 120), (cx, 668), "center")
        mus = self.jukebox.status if self.jukebox.enabled else "Música desactivada"
        fx.text(scr, f"MÚSICA: {mus}", 22, (160, 160, 200), (16, SCREEN_H - 24), shadow=False)
        fx.text(scr, f"v{VERSION}", 20, (120, 120, 160), (SCREEN_W - 12, SCREEN_H - 22), "topright", shadow=False)
