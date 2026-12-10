"""Sintetizador techno procedural + reproductor de música en bucle.

Se generan dos temas techno-dance ORIGINALES que rinden homenaje, por estilo
y sonido (no por melodía), a dos clásicos de la electrónica:
  * "Palomitas Electricas"  (140 BPM) - lead analógico staccato y burbujeante
  * "Campanas del Servidor" (128 BPM) - piano minimalista en 15/8 que suma
    bajo, órgano y campanas tubulares hasta estallar en dance
Ambos se alternan sin fin. Si colocas archivos .ogg/.mp3/.wav/.flac en la
carpeta music/ (por ejemplo tus propias versiones techno con licencia de
Popcorn y Tubular Bells), el juego reproduce y alterna ESOS en su lugar.
"""
import threading
import time
import wave
from functools import lru_cache

import numpy as np
import pygame

from .config import CACHE_DIR, MUSIC_DIR

SR = 44100
SYNTH_VERSION = 5


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def _env(n, attack, decay_time):
    t = np.arange(n) / SR
    e = np.exp(-t / max(decay_time, 1e-4))
    a = int(attack * SR)
    if a > 0:
        e[:a] *= np.linspace(0, 1, a)
    return e


# ---------------------------------------------------------------- instrumentos
@lru_cache(maxsize=None)
def kick():
    """Bombo techno duro: caída de tono rápida, click y saturación."""
    n = int(0.42 * SR)
    t = np.arange(n) / SR
    f = 48 + 150 * np.exp(-t * 32)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t * 6.5)
    s[:150] += np.linspace(0.8, 0, 150)          # click
    return np.tanh(s * 2.2) * 0.98


@lru_cache(maxsize=None)
def hat(open_=False):
    n = int((0.22 if open_ else 0.05) * SR)
    rng = np.random.default_rng(1 if open_ else 2)
    s = rng.uniform(-1, 1, n)
    s = np.diff(s, prepend=0)                     # paso-alto
    return s * _env(n, 0.001, 0.07 if open_ else 0.012) * 0.28


@lru_cache(maxsize=None)
def clap():
    n = int(0.25 * SR)
    rng = np.random.default_rng(3)
    s = rng.uniform(-1, 1, n)
    s = np.diff(s, prepend=0) * 0.7 + s * 0.3
    e = _env(n, 0.001, 0.06)
    for k in (0.011, 0.022):
        i = int(k * SR)
        e[i:] += _env(n - i, 0.0, 0.015)[: n - i] * 0.7
    return s * e * 0.35


@lru_cache(maxsize=None)
def bass(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    s = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 7))   # sierra
    s = np.tanh(s * 1.4)
    return s * _env(n, 0.003, dur * 0.55) * 0.42


@lru_cache(maxsize=None)
def pluck(m, dur):
    """Lead burbujeante: pulso estrecho con 'blip' de tono al atacar."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = mtof(m) * (1 + 0.5 * np.exp(-t * 90))
    ph = np.cumsum(f) / SR
    s = np.where((ph % 1.0) < 0.28, 1.0, -1.0)
    s += 0.5 * np.sin(2 * np.pi * ph * 2)
    s = _smooth(s, 3)
    return s * _env(n, 0.002, 0.075) * 0.22


@lru_cache(maxsize=None)
def bell(m, dur):
    """Campana tubular FM (relación inarmónica)."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    idx = 4.0 * np.exp(-t * 3.0)
    mod = np.sin(2 * np.pi * f * 3.51 * t) * idx
    s = np.sin(2 * np.pi * f * t + mod) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 4)
    return s * _env(n, 0.002, 0.9) * 0.2


@lru_cache(maxsize=None)
def pad(chord, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for m in chord:
        f = mtof(m)
        for det in (-0.12, 0.0, 0.13):
            ff = f * 2 ** (det / 12)
            s += 2 * ((t * ff) % 1.0) - 1
    s = _smooth(s, 18) / (len(chord) * 3)
    e = np.minimum(1, t / 0.4) * np.minimum(1, (dur - t) / 0.3).clip(0)
    return s * e * 0.25


def _smooth(x, k):
    if k <= 1:
        return x
    return np.convolve(x, np.ones(k) / k, mode="same")


# ------------------------------------------------------ instrumentos extra
@lru_cache(maxsize=None)
def snare():
    n = int(0.2 * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(5)
    s = rng.uniform(-1, 1, n) * np.exp(-t * 22) * 0.5
    s += np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.5
    return s * 0.5


@lru_cache(maxsize=None)
def riser(dur):
    """Subida de ruido + barrido para los 'builds' dance."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(6)
    nz = rng.uniform(-1, 1, n)
    k = np.clip((t / dur), 0, 1)
    nz = _smooth(nz, 6) * (1 - k) + nz * k                 # se abre el filtro
    sw = np.sin(2 * np.pi * np.cumsum(200 + 1800 * k ** 2) / SR)
    return (nz * 0.25 + sw * 0.12) * k ** 2


@lru_cache(maxsize=None)
def piano(m, dur):
    """Piano/celesta aditivo para intros minimalistas."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    s = np.zeros(n)
    for h, (a, d) in enumerate(((1.0, 1.6), (0.45, 0.9), (0.25, 0.5), (0.12, 0.3), (0.06, 0.2)), 1):
        s += a * np.sin(2 * np.pi * f * h * 1.0008 ** h * t) * np.exp(-t / d)
    return s * _env(n, 0.002, 10) * 0.16


@lru_cache(maxsize=None)
def tubular(m):
    """Campana tubular grande: parciales inarmónicos y cola larga."""
    n = int(3.5 * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    s = np.zeros(n)
    for ratio, amp, dec in ((1.0, 1.0, 2.6), (2.76, 0.55, 1.6), (5.40, 0.35, 0.9),
                            (8.93, 0.2, 0.5), (0.5, 0.25, 3.0)):
        s += amp * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t / dec)
    s[:300] *= np.linspace(0, 1, 300)
    return s * 0.2


@lru_cache(maxsize=None)
def organ(chord, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    s = np.zeros(n)
    for m in chord:
        f = mtof(m)
        for h, a in ((0.5, 0.6), (1, 1.0), (2, 0.5), (3, 0.25), (4, 0.2)):
            s += a * np.sin(2 * np.pi * f * h * t + 0.3 * np.sin(2 * np.pi * 5.5 * t))
    e = np.minimum(1, t / 0.05) * np.minimum(1, (dur - t) / 0.05).clip(0)
    return s * e / (len(chord) * 3) * 0.3


@lru_cache(maxsize=None)
def bounce(m, dur):
    """Lead analógico ultra-staccato y burbujeante (sonido 'palomita')."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = mtof(m) * (1 + 0.9 * np.exp(-t * 140))           # 'pop' de tono al atacar
    ph = np.cumsum(f) / SR
    sq = np.where((ph % 1.0) < 0.5, 1.0, -1.0)
    tri = 2 * np.abs(2 * (ph % 1.0) - 1) - 1
    s = _smooth(sq * 0.6 + tri * 0.6, 4)
    return s * _env(n, 0.001, 0.055) * 0.3


# ------------------------------------------------------------ mezcla dance
class Mix:
    """Buses estéreo con sidechain al bombo y eco en el lead."""

    def __init__(self, bpm, bars):
        self.bpm = bpm
        self.step = 60.0 / bpm / 4
        self.n = int(bars * 16 * self.step * SR) + 4 * SR
        self.bus = {}
        self.kicks = []

    def add(self, bus, step, sig, pan=0.0, gain=1.0):
        if bus not in self.bus:
            self.bus[bus] = [np.zeros(self.n), np.zeros(self.n)]
        L, R = self.bus[bus]
        i = int(step * self.step * SR)
        if i >= self.n:
            return
        sig = sig[: self.n - i] * gain
        L[i:i + len(sig)] += sig * (1 - max(0, pan))
        R[i:i + len(sig)] += sig * (1 + min(0, pan))

    def kick(self, step):
        self.kicks.append(step)
        self.add("drums", step, kick())

    def render(self, sidechain=("bass", "pad", "organ"), echo=("lead", "bells"), echo_steps=3):
        duck = np.ones(self.n)
        rel = int(self.step * 4 * SR * 0.9)
        curve = 1 - 0.75 * np.exp(-np.arange(rel) / (rel * 0.25))
        for st in self.kicks:
            i = int(st * self.step * SR)
            seg = duck[i:i + rel]
            duck[i:i + rel] = np.minimum(seg, curve[: len(seg)])
        L, R = np.zeros(self.n), np.zeros(self.n)
        d = int(echo_steps * self.step * SR)
        for name, (bl, br) in self.bus.items():
            if name in sidechain:
                bl, br = bl * duck, br * duck
            if name in echo:
                el, er = bl.copy(), br.copy()
                for k in range(1, 4):
                    g = 0.33 ** k
                    el[d * k:] += (br if k % 2 else bl)[: -d * k] * g
                    er[d * k:] += (bl if k % 2 else br)[: -d * k] * g
                bl, br = el, er
            L += bl
            R += br
        st = np.tanh(np.stack([L, R], axis=1) * 1.2)
        st = st / (np.max(np.abs(st)) or 1) * 0.92
        # recorta el silencio final
        nz = np.nonzero(np.abs(st[:, 0]) > 1e-3)[0]
        end = (nz[-1] + 1) if len(nz) else len(st)
        return (st[:end] * 32767).astype(np.int16)


def _beat(mix, bar, kick_on=True, hats=True, claps=True, offhat=True):
    b = bar * 16
    for q in range(4):
        if kick_on:
            mix.kick(b + q * 4)
        if hats:
            if offhat:
                mix.add("drums", b + q * 4 + 2, hat(True), pan=0.2, gain=0.9)
            mix.add("drums", b + q * 4 + 1, hat(), pan=-0.3, gain=0.5)
            mix.add("drums", b + q * 4 + 3, hat(), pan=-0.3, gain=0.7)
    if claps:
        mix.add("drums", b + 4, clap())
        mix.add("drums", b + 12, clap())


def _build(mix, bar, bars):
    """Redoble de caja que se acelera + riser."""
    total = bars * 16
    mix.add("fx", bar * 16, riser(total * mix.step), gain=1.0)
    for k in range(total):
        pos = k / total
        every = 4 if pos < 0.5 else 2 if pos < 0.75 else 1
        if k % every == 0:
            mix.add("drums", bar * 16 + k, snare(), gain=0.35 + 0.65 * pos)


# ----------------------------------------------------------------- temas
def track_palomitas():
    """'Palomitas Eléctricas' - homenaje ORIGINAL al electro-pop de Moog de
    finales de los 60: lead staccato que rebota a saltos de octava, en clave
    dance a 140 BPM. Melodía 100 % propia."""
    bpm = 140
    # estructura (nombre, compases)
    form = [("intro", 8), ("build", 4), ("drop", 16), ("break", 8), ("build", 4), ("drop", 16), ("outro", 8)]
    bars = sum(b for _, b in form)
    mix = Mix(bpm, bars)
    prog = [(45, (57, 60, 64)), (41, (53, 57, 60)), (43, (55, 59, 62)), (40, (52, 56, 59))]  # Am F G E
    # frase A (4 compases, en semicorcheas): saltos de octava y rebotes
    A = [(0, 69), (2, 81), (3, 79), (4, 76), (6, 72), (7, 74), (8, 76), (10, 88), (11, 86), (12, 84),
         (14, 81), (16, 77), (18, 89), (19, 88), (20, 84), (22, 81), (23, 79), (24, 77), (26, 76), (28, 74),
         (30, 72), (32, 79), (34, 91), (35, 89), (36, 86), (38, 83), (40, 79), (42, 81), (43, 83), (44, 86),
         (46, 83), (48, 80), (50, 92), (51, 88), (52, 83), (54, 80), (56, 76), (58, 80), (59, 83), (60, 88)]
    # frase B: respuesta en registro grave con contratiempos
    B = [(0, 64), (1, 69), (3, 72), (5, 76), (6, 74), (8, 72), (9, 69), (11, 72), (13, 77), (14, 76),
         (16, 74), (17, 77), (19, 81), (21, 79), (22, 77), (24, 76), (26, 74), (27, 72), (28, 71), (30, 67),
         (32, 67), (33, 71), (35, 74), (37, 79), (38, 77), (40, 76), (42, 74), (43, 71), (44, 76), (46, 79),
         (48, 76), (49, 80), (51, 83), (53, 88), (54, 86), (56, 83), (58, 80), (60, 76), (62, 71)]
    bar = 0
    for name, length in form:
        for i in range(length):
            b = bar + i
            root, chord = prog[(b // 1) % 4] if name != "intro" else prog[(b // 2) % 4]
            if name == "intro":
                _beat(mix, b, kick_on=i >= 4, claps=False, offhat=i >= 4)
            elif name == "drop":
                _beat(mix, b)
            elif name == "outro":
                _beat(mix, b, claps=i < 4, hats=i < 6)
            elif name == "break":
                if i >= 4:
                    _beat(mix, b, kick_on=False, claps=False, offhat=False)
            # bajo saltarín a corcheas con octavas
            if name in ("drop", "outro") or (name == "intro" and i >= 4):
                for k in range(8):
                    mix.add("bass", b * 16 + k * 2, bass(root + (12 if k % 2 else 0), mix.step * 1.7))
            if name in ("break", "build", "drop"):
                mix.add("pad", b * 16, pad(chord, mix.step * 16), gain=0.9 if name == "drop" else 1.3)
            # melodía
            phrase = None
            if name == "drop":
                phrase = A if (i // 4) % 2 == 0 else B
            elif name == "break":
                phrase = B
            elif name == "intro" and i >= 4:
                phrase = A
            if phrase is not None and i % 4 == 0:
                tr = 0 if name != "break" else -12
                for st, m in phrase:
                    mix.add("lead", b * 16 + st, bounce(m + tr, mix.step * 0.9),
                            pan=0.25 if st % 4 == 2 else -0.15, gain=0.8 if name == "intro" else 1.0)
        if name == "build":
            _build(mix, bar, length)
        bar += length
    return mix.render(), bpm


def track_campanas():
    """'Campanas del Servidor' - homenaje ORIGINAL al rock progresivo
    minimalista de los 70: un patrón de piano en 15/8 que hipnotiza y va
    sumando capas (bajo, órgano, campanas tubulares) hasta estallar en dance
    a 128 BPM. Patrón 100 % propio."""
    bpm = 128
    form = [("piano", 8), ("layers", 8), ("build", 4), ("drop", 16), ("break", 8), ("build", 4),
            ("drop", 16), ("outro", 8)]
    bars = sum(b for _, b in form)
    mix = Mix(bpm, bars)
    prog = [(40, (52, 55, 59)), (36, (48, 52, 55)), (43, (55, 59, 62)), (38, (50, 54, 57))]  # Em C G D
    cycle = [64, 71, 67, 74, 71, 76, 74, 67, 79, 76, 71, 74, 69, 72, 71]      # ciclo de 15 pasos
    bells_line = [76, 74, 71, 79]                                            # una campana por compás
    bar = 0
    gstep = 0
    for name, length in form:
        for i in range(length):
            b = bar + i
            root, chord = prog[(b // 2) % 4]
            # piano minimalista, siempre presente salvo en el build final
            for k in range(16):
                m = cycle[(b * 16 + k) % len(cycle)]
                if name in ("drop",) and (b * 16 + k) % 3 == 0:
                    m += 12
                vel = 1.0 if k % 4 == 0 else 0.7
                mix.add("lead", b * 16 + k, piano(m, 1.2), pan=((k % 5) - 2) * 0.2,
                        gain=vel * (0.8 if name in ("drop", "outro") else 1.0))
            if name in ("layers", "drop", "break", "outro"):
                for k in (0, 6, 10):
                    mix.add("bass", b * 16 + k, bass(root, mix.step * 3))
            if name in ("layers", "break") or (name == "drop" and i % 2 == 0):
                if i % 2 == 0:
                    mix.add("organ", b * 16, organ(chord, mix.step * 32))
            if name in ("drop", "outro") or (name == "layers" and i >= 4):
                mix.add("bells", b * 16, tubular(bells_line[b % 4] - 12),
                        gain=1.0 if name == "drop" else 0.7)
            if name == "drop":
                _beat(mix, b)
                if i % 4 == 3:
                    mix.add("bells", b * 16 + 8, tubular(bells_line[(b + 1) % 4]), gain=0.6)
            elif name == "layers":
                _beat(mix, b, kick_on=False, claps=False, offhat=i >= 4)
            elif name == "outro":
                _beat(mix, b, claps=False, hats=i < 4)
            if name in ("break", "build"):
                mix.add("pad", b * 16, pad(chord, mix.step * 16), gain=1.2)
        if name == "build":
            _build(mix, bar, length)
        bar += length
        gstep += length * 16
    return mix.render(echo_steps=3), bpm


GENERATED = [("Palomitas Electricas", track_palomitas, 140),
             ("Campanas del Servidor", track_campanas, 128)]


def _write_wav(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


# ------------------------------------------------------------------- jukebox
class Jukebox:
    """Reproduce en bucle alternando entre pistas sin silencio entre ellas."""
    END = pygame.USEREVENT + 7

    def __init__(self):
        self.enabled = True
        self.tracks = []            # (nombre, ruta, bpm)
        self.index = 0
        self.ready = False
        self.current = None
        self.started_at = 0.0
        self.status = "Sintetizando música..."
        user = sorted(p for p in MUSIC_DIR.glob("*")
                      if p.suffix.lower() in (".ogg", ".mp3", ".wav", ".flac", ".opus"))
        if user:
            self.tracks = [(p.stem.replace("_", " "), p, 130) for p in user]
            self.ready = True
        else:
            threading.Thread(target=self._build, daemon=True).start()

    def _build(self):
        out = []
        for name, fn, bpm in GENERATED:
            path = CACHE_DIR / f"{name.replace(' ', '_').lower()}_v{SYNTH_VERSION}.wav"
            if not path.exists():
                try:
                    data, bpm = fn()
                    _write_wav(path, data)
                except Exception as exc:          # pragma: no cover
                    self.status = f"Error de audio: {exc}"
                    return
            out.append((name, path, bpm))
        self.tracks = out
        self.ready = True

    def update(self):
        if not self.ready or not self.enabled or not pygame.mixer.get_init():
            return
        if self.current is None:
            self._play(self.index)

    def handle_event(self, ev):
        if ev.type == self.END and self.enabled and self.tracks:
            self.next()

    def _play(self, i):
        if not self.tracks:
            return
        self.index = i % len(self.tracks)
        name, path, bpm = self.tracks[self.index]
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.set_volume(0.75)
            pygame.mixer.music.play()
            pygame.mixer.music.set_endevent(self.END)
            self.current = name
            self.started_at = time.perf_counter()
            self.status = name
        except pygame.error as exc:
            self.status = f"No se pudo reproducir {name}: {exc}"
            self.current = name

    def next(self):
        self._play(self.index + 1)

    def toggle(self):
        self.enabled = not self.enabled
        if not pygame.mixer.get_init():
            return
        if self.enabled:
            self.current = None
        else:
            pygame.mixer.music.set_endevent()
            pygame.mixer.music.stop()
            self.current = None

    @property
    def bpm(self):
        if self.tracks:
            return self.tracks[self.index][2]
        return 130

    def beat_phase(self):
        """Fase 0..1 dentro del pulso actual (para efectos visuales)."""
        t = time.perf_counter() - self.started_at
        return (t * self.bpm / 60.0) % 1.0


# ----------------------------------------------------------------------- SFX
def _to_sound(mono, vol=1.0):
    mono = np.clip(mono * vol, -1, 1)
    st = np.stack([mono, mono], axis=1)
    return pygame.sndarray.make_sound((st * 32767).astype(np.int16).copy(order="C"))


def build_sfx():
    if not pygame.mixer.get_init():
        return {}
    r = np.random.default_rng(9)

    def sweep(f0, f1, dur, wave_="sq", dec=None):
        n = int(dur * SR)
        t = np.arange(n) / SR
        f = f0 * (f1 / f0) ** (t / dur)
        ph = np.cumsum(f) / SR
        s = np.sign(np.sin(2 * np.pi * ph)) if wave_ == "sq" else np.sin(2 * np.pi * ph)
        return s * _env(n, 0.002, dec or dur / 3)

    def noise(dur, dec):
        n = int(dur * SR)
        return r.uniform(-1, 1, n) * _env(n, 0.001, dec)

    def mixs(*parts):
        n = max(len(a) for a in parts)
        out = np.zeros(n)
        for a in parts:
            out[:len(a)] += a
        return out

    sfx = {
        "push": sweep(300, 900, 0.12, "sq") * 0.25,
        "break": mixs(noise(0.35, 0.08) * 0.36, sweep(900, 120, 0.3, "sin") * 0.24),
        "crush": mixs(sweep(1200, 60, 0.5, "sq") * 0.35, noise(0.5, 0.15) * 0.4),
        "shock": mixs(sweep(80, 2400, 0.35, "sq") * 0.2, noise(0.35, 0.2) * 0.2),
        "death": sweep(900, 40, 1.2, "sq") * 0.3,
        "hatch": sweep(200, 600, 0.25, "sin") * 0.4,
        "gem": mixs(*(sweep(f, f, 0.6, "sin", 0.25) * 0.18 for f in (1046, 1318, 1568))),
        "stomp": sweep(500, 1500, 0.1, "sq") * 0.25,
        "clink": sweep(2000, 1800, 0.08, "sin") * 0.3,
        "core": sweep(1400, 300, 0.25, "sq") * 0.25,
        "menu": sweep(600, 900, 0.06, "sq") * 0.18,
        "life": np.concatenate([sweep(f, f, 0.09, "sq", 0.05) for f in (523, 659, 784, 1046, 1318)]) * 0.22,
        "clear": np.concatenate([sweep(f, f * 1.01, 0.12, "sq", 0.08) for f in (392, 523, 659, 784, 1046, 1568)]) * 0.22,
    }
    return {k: _to_sound(v) for k, v in sfx.items()}
