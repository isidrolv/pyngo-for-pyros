"""Gráficos neón: tiles prerenderizados, bloom, partículas y personajes."""
import math
import random

import pygame

from .config import TILE, SCREEN_W, SCREEN_H, FIELD_X, FIELD_Y, FIELD_W, FIELD_H

_fonts = {}


def font(size):
    if size not in _fonts:
        _fonts[size] = pygame.font.Font(None, size)
    return _fonts[size]


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def scale(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def text(surf, s, size, color, pos, anchor="topleft", glow=None, shadow=True):
    f = font(size)
    img = f.render(s, True, color)
    r = img.get_rect(**{anchor: pos})
    if shadow:
        sh = f.render(s, True, (0, 0, 0))
        surf.blit(sh, r.move(2, 2))
    surf.blit(img, r)
    if glow is not None:
        glow.blit(img, r)
    return r


# ----------------------------------------------------------------- bloom/glow
class Bloom:
    """Bloom aditivo: se dibuja lo brillante en una capa, se desenfoca a
    baja resolución y se suma a la imagen final."""

    def __init__(self, size=(SCREEN_W, SCREEN_H), down=4):
        self.size = size
        self.small = (size[0] // down, size[1] // down)
        self.surf = pygame.Surface(size).convert()
        self.has_blur = hasattr(pygame.transform, "gaussian_blur")

    def clear(self):
        self.surf.fill((0, 0, 0))

    def apply(self, target, strength=2):
        s = pygame.transform.smoothscale(self.surf, self.small)
        if self.has_blur:
            s = pygame.transform.gaussian_blur(s, 4)
        else:
            s = pygame.transform.smoothscale(
                pygame.transform.smoothscale(s, (self.small[0] // 3, self.small[1] // 3)), self.small)
        big = pygame.transform.smoothscale(s, self.size)
        for _ in range(strength):
            target.blit(big, (0, 0), special_flags=pygame.BLEND_ADD)


# -------------------------------------------------------------------- tiles
def make_block(color, alt):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    r = pygame.Rect(2, 2, TILE - 4, TILE - 4)
    for i in range(r.h):                                   # degradado interno
        t = i / r.h
        c = mix(scale(color, 0.45), scale(alt, 0.18), t)
        pygame.draw.line(s, (*c, 235), (r.x + 1, r.y + i), (r.right - 2, r.y + i))
    # circuito grabado
    cc = (*scale(color, 0.75), 160)
    pygame.draw.line(s, cc, (10, 24), (20, 24), 2)
    pygame.draw.line(s, cc, (20, 24), (26, 16), 2)
    pygame.draw.line(s, cc, (26, 16), (38, 16), 2)
    pygame.draw.circle(s, cc, (10, 24), 3)
    pygame.draw.circle(s, cc, (38, 16), 3)
    pygame.draw.line(s, cc, (24, 34), (38, 34), 2)
    pygame.draw.circle(s, cc, (24, 34), 2)
    # brillo tipo hielo
    pygame.draw.line(s, (255, 255, 255, 170), (7, 7), (20, 7), 2)
    pygame.draw.line(s, (255, 255, 255, 120), (7, 7), (7, 18), 2)
    pygame.draw.rect(s, (*color, 255), r, 2, border_radius=7)
    # máscara de esquinas redondeadas
    mask = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), r, border_radius=7)
    s.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    pygame.draw.rect(s, (*color, 255), r, 2, border_radius=7)
    return s


def make_block_glow(color):
    s = pygame.Surface((TILE, TILE)).convert()
    s.fill((0, 0, 0))
    pygame.draw.rect(s, scale(color, 0.55), pygame.Rect(3, 3, TILE - 6, TILE - 6), 3, border_radius=7)
    return s


def draw_gem(surf, glow, cx, cy, t, color=(255, 60, 220), size=1.0):
    rr = 18 * size
    pts = [(cx, cy - rr), (cx + rr * 0.85, cy), (cx, cy + rr), (cx - rr * 0.85, cy)]
    bg = pygame.Rect(0, 0, TILE - 4, TILE - 4)
    bg.center = (cx, cy)
    pygame.draw.rect(surf, (25, 5, 30), bg, border_radius=7)
    pygame.draw.rect(surf, color, bg, 2, border_radius=7)
    pygame.draw.polygon(surf, scale(color, 0.6), pts)
    pygame.draw.polygon(surf, (255, 255, 255), pts, 2)
    pygame.draw.polygon(surf, (255, 255, 255), [(cx, cy - rr), (cx + rr * 0.4, cy), (cx, cy + rr * 0.3), (cx - rr * 0.4, cy)])
    k = (math.sin(t * 5) + 1) / 2
    pygame.draw.polygon(glow, scale(color, 0.6 + 0.4 * k), pts)
    sx = cx + math.cos(t * 3) * rr * 0.6
    sy = cy - rr * 0.4
    pygame.draw.line(surf, (255, 255, 255), (sx - 4, sy), (sx + 4, sy), 2)
    pygame.draw.line(surf, (255, 255, 255), (sx, sy - 4), (sx, sy + 4), 2)


# -------------------------------------------------------------- personajes
def draw_pyro(surf, glow, cx, cy, facing, t, push=0.0, alpha=255, dead=0.0):
    """Pyro: robotito de fuego con llama en la cabeza."""
    if dead > 0:
        r = int(18 * (1 - dead))
        if r > 1:
            pygame.draw.circle(surf, (255, 200, 60), (int(cx), int(cy)), r)
            pygame.draw.circle(glow, (255, 120, 20), (int(cx), int(cy)), r + 8)
        return
    if alpha < 255 and int(t * 12) % 2:
        return
    sq = 1 + push * 0.15
    w, h = 17 * sq, 16 / sq
    bx, by = cx + facing[0] * push * 4, cy + 4 + facing[1] * push * 4
    # llama
    for i, (col, k) in enumerate((((255, 60, 20), 1.0), ((255, 150, 30), 0.75), ((255, 240, 120), 0.45))):
        fl = math.sin(t * 18 + i * 2) * 3
        hh = (22 + fl) * k
        ww = 13 * k
        pts = [(bx - ww, by - h + 4), (bx - ww * 0.4 + fl * 0.5, by - h - hh * 0.6),
               (bx + fl, by - h - hh), (bx + ww * 0.5, by - h - hh * 0.55), (bx + ww, by - h + 4)]
        pygame.draw.polygon(surf, col, pts)
        if i == 0:
            pygame.draw.polygon(glow, (200, 80, 10), pts)
    # cuerpo
    body = pygame.Rect(0, 0, w * 2, h * 2)
    body.center = (bx, by)
    pygame.draw.ellipse(surf, (60, 20, 40), body.inflate(4, 4))
    pygame.draw.ellipse(surf, (255, 110, 40), body)
    pygame.draw.ellipse(surf, (255, 190, 90), body.inflate(-12, -14).move(-3, -4))
    pygame.draw.ellipse(glow, (120, 50, 10), body)
    # visor
    vx, vy = bx + facing[0] * 6, by - 2 + facing[1] * 4
    visor = pygame.Rect(0, 0, 24, 11)
    visor.center = (vx, vy)
    pygame.draw.rect(surf, (20, 10, 40), visor, border_radius=5)
    for ex in (-6, 6):
        e = (int(vx + ex + facing[0] * 2), int(vy + facing[1] * 2))
        pygame.draw.circle(surf, (0, 255, 255), e, 3)
        pygame.draw.circle(glow, (0, 200, 255), e, 4)
    # pies
    step = math.sin(t * 20) * 3
    pygame.draw.ellipse(surf, (90, 30, 60), (bx - 15, by + h - 5 + step * 0.3, 12, 7))
    pygame.draw.ellipse(surf, (90, 30, 60), (bx + 3, by + h - 5 - step * 0.3, 12, 7))


def draw_glitcher(surf, glow, cx, cy, color, t, seed, state="walk", facing=(0, 1), timer=0.0):
    """Glitcher: virus de datos con aberración cromática."""
    if state == "hatch":
        k = 1 - max(0.0, timer)                          # 0 -> 1
        jit = random.uniform(-2, 2) * k
        r = pygame.Rect(0, 0, TILE - 4, TILE - 4)
        r.center = (cx + jit, cy)
        pygame.draw.rect(surf, scale(color, 0.4), r, border_radius=7)
        pygame.draw.rect(surf, color, r, 2, border_radius=7)
        rnd = random.Random(seed)
        for _ in range(int(2 + k * 6)):
            a = rnd.uniform(0, math.tau)
            pygame.draw.line(surf, (255, 255, 255), (cx, cy),
                             (cx + math.cos(a) * 20, cy + math.sin(a) * 20), 2)
        pygame.draw.rect(glow, scale(color, 0.4 + k * 0.6), r, border_radius=7)
        return
    stunned = state == "stunned"
    col = (150, 150, 170) if stunned else color
    n = 9
    pts = []
    for i in range(n):
        a = i / n * math.tau
        rr = 17 + math.sin(t * 9 + i * 1.7 + seed) * (1.5 if stunned else 3)
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr * 0.92))
    if not stunned:                                        # separación RGB
        off = 2 + (3 if int(t * 7 + seed) % 11 == 0 else 0)
        pygame.draw.polygon(glow, (110, 0, 0), [(x - off, y) for x, y in pts])
        pygame.draw.polygon(glow, (0, 70, 110), [(x + off, y) for x, y in pts])
        pygame.draw.polygon(glow, scale(col, 0.5), pts)
    pygame.draw.polygon(surf, scale(col, 0.35), pts)
    pygame.draw.polygon(surf, col, pts, 3)
    # ojos
    fx, fy = facing
    for ex in (-7, 7):
        ec = (int(cx + ex + fx * 3), int(cy - 3 + fy * 3))
        if stunned:
            pygame.draw.line(surf, (255, 255, 255), (ec[0] - 3, ec[1] - 3), (ec[0] + 3, ec[1] + 3), 2)
            pygame.draw.line(surf, (255, 255, 255), (ec[0] - 3, ec[1] + 3), (ec[0] + 3, ec[1] - 3), 2)
        else:
            pygame.draw.circle(surf, (255, 255, 255), ec, 5)
            pygame.draw.circle(surf, (10, 0, 20), (ec[0] + fx * 2, ec[1] + fy * 2), 2)
            pygame.draw.line(surf, (10, 0, 20), (ec[0] - 5, ec[1] - 7 + (2 if ex < 0 else -2)),
                             (ec[0] + 5, ec[1] - 7 + (-2 if ex < 0 else 2)), 2)
    # dientes / boca glitch
    if not stunned:
        for i in range(4):
            x = cx - 8 + i * 5
            pygame.draw.line(surf, (255, 255, 255), (x, cy + 7), (x + 2, cy + 11), 2)
    else:
        for i in range(3):
            a = t * 4 + i * math.tau / 3
            sx, sy = cx + math.cos(a) * 16, cy - 20 + math.sin(a) * 5
            pygame.draw.circle(surf, (255, 255, 120), (int(sx), int(sy)), 3)
            pygame.draw.circle(glow, (200, 200, 60), (int(sx), int(sy)), 4)
    # rebanada glitch
    if not stunned and (int(t * 13 + seed * 3) % 17) == 0:
        y = cy + random.randint(-12, 12)
        sl = pygame.Rect(cx - 20, y, 40, 4)
        pygame.draw.rect(surf, col, sl.move(random.randint(-6, 6), 0))


def draw_drill(surf, cx, cy, tx, ty, t):
    for i in range(3):
        k = (t * 6 + i / 3) % 1.0
        x = cx + (tx - cx) * k
        y = cy + (ty - cy) * k
        pygame.draw.circle(surf, (255, 230, 120), (int(x), int(y)), 3)


# ------------------------------------------------------------- partículas
class Particles:
    def __init__(self):
        self.items = []

    def burst(self, x, y, color, n=16, speed=220, life=0.7, size=4, grav=300):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            v = random.uniform(0.3, 1.0) * speed
            self.items.append([x, y, math.cos(a) * v, math.sin(a) * v, life * random.uniform(0.6, 1.0),
                               life, color, size, grav])

    def update(self, dt):
        keep = []
        for p in self.items:
            p[4] -= dt
            if p[4] > 0:
                p[0] += p[2] * dt
                p[1] += p[3] * dt
                p[3] += p[8] * dt
                p[2] *= 0.985
                keep.append(p)
        self.items = keep

    def draw(self, surf, glow, ox=0, oy=0):
        for x, y, _, _, life, maxl, col, size, _ in self.items:
            k = life / maxl
            s = max(1, int(size * k + 1))
            r = (int(x + ox) - s // 2, int(y + oy) - s // 2, s, s)
            surf.fill(col, r)
            glow.fill(scale(col, k), r)


class FloatTexts:
    def __init__(self):
        self.items = []

    def add(self, x, y, s, color=(255, 255, 255), size=30):
        self.items.append([x, y, s, color, 1.2, size])

    def update(self, dt):
        for it in self.items:
            it[1] -= 40 * dt
            it[4] -= dt
        self.items = [i for i in self.items if i[4] > 0]

    def draw(self, surf, glow, ox=0, oy=0):
        for x, y, s, col, life, size in self.items:
            text(surf, s, size, col, (x + ox, y + oy), "center", glow=glow if life > 0.6 else None)


# ----------------------------------------------------------------- fondo
class Background:
    def __init__(self):
        self.base = pygame.Surface((SCREEN_W, SCREEN_H)).convert()
        self.stars = [(random.randrange(SCREEN_W), random.randrange(SCREEN_H), random.random())
                      for _ in range(140)]
        self.scan = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        for y in range(0, SCREEN_H, 3):
            pygame.draw.line(self.scan, (0, 0, 0, 55), (0, y), (SCREEN_W, y))
        # viñeta
        vig = pygame.Surface((SCREEN_W // 8, SCREEN_H // 8), pygame.SRCALPHA)
        w, h = vig.get_size()
        for y in range(h):
            for x in range(w):
                d = math.hypot((x - w / 2) / (w / 2), (y - h / 2) / (h / 2))
                vig.set_at((x, y), (0, 0, 0, int(max(0, min(1, (d - 0.65) * 1.4)) * 200)))
        self.scan.blit(pygame.transform.smoothscale(vig, (SCREEN_W, SCREEN_H)), (0, 0))
        self.palette = None

    def set_palette(self, pal):
        if pal is self.palette:
            return
        self.palette = pal
        bg = pal["bg"]
        for y in range(SCREEN_H):
            t = y / SCREEN_H
            self.base.fill(mix(bg, scale(pal["alt"], 0.12), t * t), (0, y, SCREEN_W, 1))

    def draw(self, surf, t, beat, pal):
        self.set_palette(pal)
        surf.blit(self.base, (0, 0))
        # estrellas
        for x, y, z in self.stars:
            yy = (y + t * 20 * (0.3 + z)) % SCREEN_H
            c = int(80 + 170 * z)
            surf.fill((c, c, c), (x, int(yy), 2 if z > 0.8 else 1, 2 if z > 0.8 else 1))
        # suelo synthwave en perspectiva (parte baja)
        horizon = SCREEN_H - 150
        col = scale(pal["alt"], 0.35 + 0.35 * (1 - beat))
        for i in range(1, 12):
            k = ((i + (t * 1.5) % 1.0) / 12) ** 2
            y = horizon + k * 150
            pygame.draw.line(surf, col, (0, y), (SCREEN_W, y), 1)
        cx = SCREEN_W // 2
        for i in range(-14, 15):
            pygame.draw.line(surf, col, (cx + i * 12, horizon), (cx + i * 110, SCREEN_H), 1)

    def draw_field(self, surf, glow, pal, beat, ox, oy, shock_side=None, shock_t=0.0):
        r = pygame.Rect(FIELD_X + ox, FIELD_Y + oy, FIELD_W, FIELD_H)
        dark = pygame.Surface(r.size, pygame.SRCALPHA)
        dark.fill((*scale(pal["bg"], 0.6), 215))
        surf.blit(dark, r)
        gc = scale(pal["main"], 0.12 + 0.12 * (1 - beat))
        for i in range(1, 15):
            x = r.x + i * TILE
            pygame.draw.line(surf, gc, (x, r.y), (x, r.bottom))
        for j in range(1, 13):
            y = r.y + j * TILE
            pygame.draw.line(surf, gc, (r.x, y), (r.right, y))
        # marco neón
        frame = r.inflate(12, 12)
        pygame.draw.rect(surf, pal["main"], frame, 3, border_radius=6)
        pygame.draw.rect(glow, scale(pal["main"], 0.8 + 0.2 * (1 - beat)), frame, 6, border_radius=6)
        if shock_side and shock_t > 0:
            k = shock_t / 0.5
            c = mix(pal["main"], (255, 255, 255), k)
            seg = {"L": ((frame.left, frame.top), (frame.left, frame.bottom)),
                   "R": ((frame.right, frame.top), (frame.right, frame.bottom)),
                   "U": ((frame.left, frame.top), (frame.right, frame.top)),
                   "D": ((frame.left, frame.bottom), (frame.right, frame.bottom))}[shock_side]
            for w, sf in ((10, glow), (5, surf)):
                pts = []
                n = 24
                for i in range(n + 1):
                    x = seg[0][0] + (seg[1][0] - seg[0][0]) * i / n
                    y = seg[0][1] + (seg[1][1] - seg[0][1]) * i / n
                    j = random.uniform(-6, 6) * k
                    pts.append((x + (j if shock_side in "LR" else 0), y + (j if shock_side in "UD" else 0)))
                pygame.draw.lines(sf, c, False, pts, w)

    def overlay(self, surf):
        surf.blit(self.scan, (0, 0))
