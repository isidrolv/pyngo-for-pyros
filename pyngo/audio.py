"""Sintetizador techno-dance procedural + reproductor de música en bucle.

Se generan dos temas ORIGINALES (no son Popcorn ni Tubular Bells, que están
protegidos por derechos de autor):
  * "Pop Circuit"  - lead burbujeante electro-pop 70s sobre bajo acid 303
  * "Bell Matrix"  - campanas FM en patrón minimalista de 15 pasos
Producción techno-dance: bombo four-on-the-floor saturado, sidechain que
bombea al ritmo del bombo, hi-hats a semicorchea, risers y crashes en los
cambios de sección. Ambos se alternan sin fin. Si colocas archivos
.ogg/.mp3/.wav/.flac en la carpeta music/ (por ejemplo tus propias versiones
techno con licencia de Popcorn y Tubular Bells), el juego reproduce y alterna
ESOS en su lugar.
"""
import threading
import time
import wave
from functools import lru_cache

import numpy as np
import pygame

from .config import CACHE_DIR, MUSIC_DIR

SR = 44100
SYNTH_VERSION = 4
POP_BPM = 134
BELL_BPM = 128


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
def acid(m, dur, accent=False):
    """Bajo acid estilo 303: sierra + filtro resonante con envolvente rápida."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    x = 2 * ((t * f) % 1.0) - 1
    x += 0.3 * (2 * ((t * f * 2) % 1.0) - 1)
    fc0 = 5200.0 if accent else 3000.0
    fc = 180 + (fc0 - 180) * np.exp(-t / (0.09 if accent else 0.06))
    a = 1 - np.exp(-2 * np.pi * fc / SR)
    y = np.empty(n)
    y1 = y2 = 0.0
    res = 0.6
    for i in range(n):                            # low-pass 2 polos con realce
        y1 += a[i] * (x[i] - y1 + res * (y1 - y2))
        y2 += a[i] * (y1 - y2)
        y[i] = y2
    e = _env(n, 0.002, dur * 0.5) * np.minimum(1, (dur - t) / 0.02).clip(0)
    return np.tanh(y * 1.8) * e * (0.5 if accent else 0.4)


@lru_cache(maxsize=None)
def crash():
    n = int(1.4 * SR)
    rng = np.random.default_rng(5)
    s = rng.uniform(-1, 1, n)
    s = np.diff(s, prepend=0)                     # paso-alto
    return s * _env(n, 0.001, 0.4) * 0.22


def riser(dur):
    """Barrido ascendente de ruido + tono para anunciar la entrada."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(7)
    s = np.diff(rng.uniform(-1, 1, n), prepend=0)
    f = 200 * 2 ** (t / dur * 3)
    s = s * 0.5 + 0.2 * np.sin(2 * np.pi * np.cumsum(f) / SR)
    return s * (t / dur) ** 2.5 * 0.3


def _duck(sig, bpm, depth=0.6):
    """Sidechain: el volumen se hunde tras cada bombo y se recupera (pumping)."""
    period = 60.0 / bpm
    ph = ((np.arange(len(sig)) / SR) % period) / period
    return sig * (1.0 - depth * np.exp(-ph * 9.0))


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


# ------------------------------------------------------------------ secuenciador
class Seq:
    def __init__(self, bpm, bars):
        self.bpm = bpm
        self.step = 60.0 / bpm / 4            # semicorchea
        self.n = int(bars * 16 * self.step * SR) + SR
        self.L = np.zeros(self.n)
        self.R = np.zeros(self.n)

    def add(self, step, sig, pan=0.0, gain=1.0):
        i = int(step * self.step * SR)
        if i >= self.n:
            return
        sig = sig[: self.n - i] * gain
        self.L[i:i + len(sig)] += sig * (1 - max(0, pan))
        self.R[i:i + len(sig)] += sig * (1 + min(0, pan))

    def echo(self, sig_l, sig_r, steps=3, fb=0.35):
        d = int(steps * self.step * SR)
        out_l, out_r = sig_l.copy(), sig_r.copy()
        for k in range(1, 4):
            g = fb ** k
            out_l[d * k:] += (sig_r if k % 2 else sig_l)[: -d * k] * g
            out_r[d * k:] += (sig_l if k % 2 else sig_r)[: -d * k] * g
        return out_l, out_r

    def render(self):
        st = np.stack([self.L, self.R], axis=1)
        st = np.tanh(st * 1.1)
        peak = np.max(np.abs(st)) or 1
        st = st / peak * 0.92
        return (st * 32767).astype(np.int16)


def _drums(s, bar0, bars, kick_on=True, hats=True, claps=True):
    for b in range(bar0, bar0 + bars):
        base = b * 16
        for q in range(4):
            if kick_on:
                s.add(base + q * 4, kick(), gain=1.05)
            if hats:
                s.add(base + q * 4 + 2, hat(True), pan=0.2)
                s.add(base + q * 4 + 1, hat(), pan=-0.3, gain=0.65)
                s.add(base + q * 4 + 3, hat(), pan=-0.3, gain=0.85)
                if kick_on:
                    s.add(base + q * 4, hat(), pan=0.25, gain=0.3)
        if claps:
            s.add(base + 4, clap())
            s.add(base + 12, clap())


def track_pop_circuit():
    """Tema A original: 134 BPM, La menor. Techno-dance con bajo acid 303,
    sidechain al bombo y lead burbujeante saltarín."""
    bpm, bars = POP_BPM, 36
    s = Seq(bpm, bars)
    mus = Seq(bpm, bars)                          # bus melódico (recibe sidechain)
    prog = [(45, (57, 60, 64)), (41, (53, 57, 60)), (48, (55, 60, 64)), (43, (55, 59, 62))]
    # melodía original (paso, nota, duración en pasos) - 2 compases
    motif = [(0, 76, 1), (1, 81, 1), (3, 79, 1), (4, 76, 1), (6, 72, 2), (8, 74, 1),
             (9, 76, 1), (11, 74, 1), (12, 71, 2), (14, 67, 1), (15, 69, 1),
             (16, 72, 1), (17, 76, 1), (19, 74, 1), (20, 72, 1), (22, 69, 2),
             (24, 71, 1), (25, 72, 1), (26, 74, 1), (27, 76, 1), (28, 79, 2), (30, 77, 1), (31, 76, 1)]
    answer = [(0, 84, 1), (2, 83, 1), (3, 81, 1), (5, 79, 1), (6, 81, 2), (8, 76, 1),
              (10, 77, 1), (11, 79, 1), (12, 76, 3), (16, 72, 1), (17, 74, 1), (18, 76, 1),
              (20, 81, 1), (21, 79, 1), (22, 76, 1), (24, 74, 2), (27, 72, 1), (28, 71, 1), (29, 72, 3)]
    acid_pat = [(0, 0, True), (3, 0, False), (6, 12, False), (8, 0, True),
                (10, 7, False), (11, 0, False), (14, 12, False), (15, 7, False)]
    lead = Seq(bpm, bars)
    sections = [("intro", 4), ("A", 8), ("B", 8), ("break", 4), ("A", 8), ("outro", 4)]
    bar = 0
    for name, length in sections:
        _drums(s, bar, length, kick_on=name != "break", claps=name not in ("intro", "break"),
               hats=name != "break")
        if name in ("A", "B"):
            s.add(bar * 16, crash())
        for b in range(bar, bar + length):
            root, chord = prog[b % 4]
            if name in ("A", "B", "outro"):           # bajo acid 303 con acentos
                for st, iv, acc in acid_pat:
                    mus.add(b * 16 + st, acid(root + iv, s.step * (1.8 if acc else 1.3), acc))
            if name in ("break", "B", "outro"):
                mus.add(b * 16, pad(chord, s.step * 16), gain=1.2)
            if name in ("A", "B", "break") and (b - bar) % 2 == 0:
                mel = motif if name != "B" or (b - bar) % 4 == 0 else answer
                for st, m, d in mel:
                    lead.add(b * 16 + st, pluck(m, s.step * d + 0.05), pan=-0.15 if st % 2 else 0.15)
            if name in ("intro", "break") and b == bar + length - 1:
                s.add(b * 16, riser(s.step * 16), gain=0.9)
        bar += length
    ll, lr = s.echo(lead.L, lead.R, steps=3, fb=0.3)
    mus.L += ll
    mus.R += lr
    s.L += _duck(mus.L, bpm, 0.62)
    s.R += _duck(mus.R, bpm, 0.62)
    return s.render(), bpm


def track_bell_matrix():
    """Tema B original: 128 BPM, Mi menor. Campanas en ciclo de 15 pasos
    sobre compases de 16 (polirritmia que evoluciona), bajo rolling a
    contratiempo y sidechain al bombo."""
    bpm, bars = BELL_BPM, 36
    s = Seq(bpm, bars)
    mus = Seq(bpm, bars)                          # bus melódico (recibe sidechain)
    prog = [(40, (52, 55, 59)), (36, (48, 52, 55)), (38, (50, 54, 57)), (35, (47, 50, 54))]
    cycle = [76, 71, 79, 78, 74, 71, 76, 83, 81, 79, 74, 78, 76, 71, 74]
    bells = Seq(bpm, bars)
    sections = [("intro", 4), ("A", 8), ("B", 8), ("break", 4), ("B", 8), ("outro", 4)]
    bar = 0
    for name, length in sections:
        _drums(s, bar, length, kick_on=name not in ("intro", "break"),
               claps=name in ("A", "B"), hats=name != "break")
        if name in ("A", "B"):
            s.add(bar * 16, crash())
        for b in range(bar, bar + length):
            root, chord = prog[(b // 2) % 4]
            if name in ("A", "B", "outro"):         # bajo rolling a contratiempo
                for k in (2, 6, 10, 14):
                    mus.add(b * 16 + k, bass(root, s.step * 1.8), gain=0.95)
                mus.add(b * 16 + 15, bass(root + 12, s.step * 0.8), gain=0.5)
            if name in ("A", "break", "outro") and (b - bar) % 2 == 0:
                mus.add(b * 16, pad(chord, s.step * 32), gain=1.0)
            if name in ("intro", "A", "B", "break", "outro"):
                for k in range(16):
                    gstep = b * 16 + k
                    if name == "intro" and k % 2:
                        continue
                    m = cycle[gstep % len(cycle)]
                    if name == "B" and gstep % 3 == 0:
                        m += 12
                    bells.add(gstep, bell(m, 1.2), pan=((gstep % 5) - 2) * 0.25,
                              gain=0.7 if k % 4 else 1.0)
            if name in ("intro", "break") and b == bar + length - 1:
                s.add(b * 16, riser(s.step * 16), gain=0.9)
        bar += length
    bl, br = s.echo(bells.L, bells.R, steps=3, fb=0.4)
    mus.L += bl
    mus.R += br
    s.L += _duck(mus.L, bpm, 0.5)
    s.R += _duck(mus.R, bpm, 0.5)
    return s.render(), bpm


GENERATED = [("Pop Circuit", track_pop_circuit, POP_BPM),
             ("Bell Matrix", track_bell_matrix, BELL_BPM)]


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
                    data, _ = fn()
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
