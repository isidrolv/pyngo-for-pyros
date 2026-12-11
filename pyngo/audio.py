"""Sintetizador techno procedural + reproductor de música en bucle.

Banda sonora: "Danza Alla Turca Techno", el Rondo alla Turca de Mozart
(K.331, 1783) en versión techno-dance a 140 BPM. La melodía es de DOMINIO
PÚBLICO (Mozart, †1791), así que se usa el tema real.
Suena en bucle sin fin. Si colocas archivos .ogg/.mp3/.wav/.flac en la
carpeta music/, el juego reproduce y alterna ESOS en su lugar.
"""
import threading
import time
import wave
from functools import lru_cache

import numpy as np
import pygame

from .config import CACHE_DIR, MUSIC_DIR

SR = 44100
SYNTH_VERSION = 8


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
def track_danza_turca():
    """'Danza a la Turca Techno' - Rondo alla Turca de Mozart (K.331, 1783) en
    versión techno-dance a 140 BPM, La menor. Melodía de DOMINIO PÚBLICO
    (Mozart, †1791): se usa el tema real, con su turno inicial, sus escalas
    ascendentes y el punto agudo en el do."""
    bpm = 140
    form = [("intro", 6), ("build", 4), ("drop", 15), ("break", 8), ("build", 4), ("drop", 15), ("outro", 6)]
    bars = sum(b for _, b in form)
    mix = Mix(bpm, bars)
    # Tema principal de Mozart (La menor): ciclo de 3 compases (48 semicorcheas)
    theme = [(0, 71), (1, 69), (2, 68), (3, 69),                       # B A G# A (el turno)
             (4, 72, 2), (8, 74), (9, 72), (10, 71), (11, 72),         # C | D C B C
             (12, 76, 2), (16, 77), (17, 76), (18, 75), (19, 76),       # E | F E D# E
             (20, 83), (21, 81), (22, 80), (23, 81),                   # B A G# A
             (24, 83), (25, 81), (26, 80), (27, 81),
             (28, 84), (29, 81), (30, 84, 2),                         # C6 A5 C6
             (32, 83), (33, 81), (34, 79), (35, 81),                   # B A G A
             (36, 83), (37, 81), (38, 79), (39, 81),
             (40, 83), (41, 81), (42, 79), (43, 78),                   # B A G F#
             (44, 76, 4)]                                              # E5
    # final nuevo del reprise (después de la sección central)
    ending = [(0, 84), (1, 81), (2, 82), (4, 84), (5, 82), (6, 81), (7, 80), (8, 81),
              (9, 76), (10, 77), (11, 74), (12, 72), (13, 71), (14, 69), (15, 71), (16, 69, 8)]
    # sección central en Do mayor (notas superiores del original)
    middle = [(0, 76), (1, 77), (2, 79), (3, 79), (4, 81), (5, 79), (6, 77), (7, 76),
              (8, 74), (9, 76), (10, 77), (11, 79), (12, 79), (13, 81), (14, 79), (15, 77),
              (16, 76), (17, 74), (18, 72), (19, 74), (20, 76), (21, 76), (22, 77), (23, 76),
              (24, 74), (25, 72), (26, 71), (27, 72), (28, 74), (29, 76), (30, 76), (31, 77)]
    chords = [(45, (57, 60, 64)), (40, (52, 56, 59, 62)),             # Am | E7
              (36, (48, 52, 55)), (43, (55, 59, 62, 65))]             # C  | G7

    def shift(notes, off):
        return [(s + off, m, *rest) for s, m, *rest in notes]

    bar = 0
    for si, (name, length) in enumerate(form):
        for i in range(length):
            b = bar + i
            if name == "intro":
                _beat(mix, b, kick_on=i >= 3, claps=False, offhat=i >= 3)
            elif name == "drop":
                _beat(mix, b)
            elif name == "outro":
                _beat(mix, b, kick_on=i < 4, claps=i < 3, hats=i < 5)
            elif name == "break" and i >= 4:
                _beat(mix, b, kick_on=False, claps=False, offhat=False)
            # armonía
            if name == "break":
                root, chord = chords[2] if i % 4 < 2 else chords[3]
            else:
                root, chord = chords[0] if i % 3 != 1 else chords[1]
            if name in ("build", "drop", "break", "outro"):
                mix.add("pad", b * 16, pad(chord, mix.step * 16), gain=0.9 if name == "drop" else 1.2)
            # bajo a contratiempo, dejando hueco al tema
            if name == "drop" or (name == "intro" and i >= 3) or (name == "outro" and i < 4):
                for k in (2, 6, 10, 14):
                    mix.add("bass", b * 16 + k, bass(root + (12 if k == 10 else 0), mix.step * 1.9), gain=0.9)
            elif name == "break":
                for k in (0, 8):
                    mix.add("bass", b * 16 + k, bass(root, mix.step * 6), gain=0.7)
            # melodía: el tema de Mozart, siempre al frente
            if name == "intro":
                if i % 3 == 0:
                    for st, m, *d in theme:
                        dur = mix.step * (d[0] if d else 1)
                        mix.add("lead", b * 16 + st, piano(m, dur + 0.5), gain=1.1)
                        mix.add("lead", b * 16 + st, bounce(m, dur * 0.9), gain=0.8)
            elif name == "build":
                if i % 2 == 0:
                    for st, m, *d in theme[:16]:
                        mix.add("lead", b * 16 + st, bounce(m + 12, mix.step * (d[0] if d else 1) * 0.9),
                                gain=0.6 + 0.6 * i / length)
            elif name == "break":
                if i % 2 == 0:
                    for st, m, *d in middle:
                        mix.add("lead", b * 16 + st, piano(m, mix.step * 1.2), gain=1.0)
            elif name == "outro":
                if i == 0:
                    for st, m, *d in theme:
                        dur = mix.step * (d[0] if d else 1)
                        mix.add("lead", b * 16 + st, bounce(m + 12, dur * 0.9), gain=1.2)
                elif i == 3:
                    for st, m, *d in ending:
                        dur = mix.step * (d[0] if d else 1)
                        mix.add("lead", b * 16 + st, piano(m, dur + 0.6), gain=1.1)
                        mix.add("lead", b * 16 + st, bounce(m, dur * 0.9), gain=0.9)
            elif name == "drop":
                if i % 3 == 0:
                    notes = theme
                    if si == 5 and i == length - 3:      # segundo drop: final nuevo
                        notes = theme[:24] + shift(ending, 24)
                    for st, m, *d in notes:
                        dur = mix.step * (d[0] if d else 1)
                        mix.add("lead", b * 16 + st, bounce(m + 12, dur * 0.95),
                                pan=0.15 if st % 4 == 2 else -0.1, gain=1.6)
                        mix.add("lead", b * 16 + st, bounce(m, dur * 0.95), gain=0.8)
                        if d and d[0] >= 2:
                            mix.add("lead", b * 16 + st, piano(m + 12, dur + 0.6), gain=0.7)
        if name == "build":
            _build(mix, bar, length)
        if name == "drop":
            mix.add("bells", bar * 16, tubular(57), gain=0.6)
        bar += length
    return mix.render(echo=("bells",)), bpm


GENERATED = [("Danza Alla Turca Techno", track_danza_turca, 140)]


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
