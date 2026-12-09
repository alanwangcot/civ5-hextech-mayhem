"""Build the draft panel's cues and their BNW audio definitions into sounds/.

    python tools/make_chm_sounds.py --game "<Civilization V folder>"

Pick and Reroll are short hextech interface sounds; the three reveals pair two layers. The hextech
layer is synthesized here after League of Legends' Hextech Crafting reveals and ARAM card sounds:
a broadband strike, a sub thump for weight, crystal partials
tuned to G major and a spray of glitter, with risers and swishes for motion. The orchestral layer is
a real Civilization V recording read from the game's own SoundData.fpk: the "very good" chord under
Silver, the second wonder-completed take under Gold and the full wonder-completed swell under
Prismatic. All three recordings sit in G major, so the crystal agrees with them.
Each WAV is 44.1 kHz, 16-bit stereo PCM, the format of BNW's own turn-start cue. Needs NumPy and
the game install (read only). Pick and Reroll are checked in. The packager builds the three reveals
from the local game installation as part of producing a DLC package.
"""
import argparse
import struct
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sounds"
SR = 44100
# ScriptID, SoundID, file, game volume. The masters sit near the loudness of the stock notification
# stingers, which play at 45 (policy) to 75 (new era); the reveal tiers step up from Silver.
CUES = [
    ("AS2D_CHM_PICK", "SND_CHM_PICK", "CHM_Pick", 50),
    ("AS2D_CHM_REROLL", "SND_CHM_REROLL", "CHM_Reroll", 42),
    ("AS2D_CHM_REVEAL_SILVER", "SND_CHM_REVEAL_SILVER", "CHM_RevealSilver", 50),
    ("AS2D_CHM_REVEAL_GOLD", "SND_CHM_REVEAL_GOLD", "CHM_RevealGold", 56),
    ("AS2D_CHM_REVEAL_PRISMATIC", "SND_CHM_REVEAL_PRISMATIC", "CHM_RevealPrismatic", 62),
]
G_MAJOR = ("G", "B", "D")


def hz(name):
    steps = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}
    return 440 * 2 ** ((steps[name[0]] + name.count("#") - name.count("b") + 12 * (int(name[-1]) - 4)) / 12)


def times(n):
    return np.arange(n) / SR


def shaped(signal, gain_of_freq):
    """Filter in the frequency domain: gain_of_freq maps an array of Hz to gains."""
    spectrum = np.fft.rfft(signal, axis=-1)
    return np.fft.irfft(spectrum * gain_of_freq(np.fft.rfftfreq(signal.shape[-1], 1 / SR)), signal.shape[-1], axis=-1)


def lowpass(cut, order=2):
    return lambda f: 1 / np.sqrt(1 + (f / cut) ** (2 * order))


def highpass(cut, order=2):
    return lambda f: 1 / np.sqrt(1 + (cut / np.maximum(f, 1e-3)) ** (2 * order))


def band(low, high, order=2):
    return lambda f: highpass(low, order)(f) * lowpass(high, order)(f)


# ---- Civilization V recordings --------------------------------------------------------------
IMA_STEPS = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88,
             97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658,
             724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660,
             4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818,
             18500, 20350, 22385, 24623, 27086, 29794, 32767]
IMA_INDEX = [-1, -1, -1, -1, 2, 4, 6, 8] * 2


def fpk_file(package, name):
    """One file from a Firaxis .fpk: a 14-byte header, then name, padding, two words, size and offset."""
    with open(package, "rb") as f:
        head = f.read(14)
        assert head[4:8] == b"FPK_", package
        table = f.read(4_000_000)
        pos = 0
        for _ in range(struct.unpack_from("<I", head, 10)[0]):
            length = struct.unpack_from("<I", table, pos)[0]
            entry = table[pos + 4:pos + 4 + length].decode("latin1").lower()
            pos += 4 + length + (4 - length % 4) % 4 + 8
            size, offset = struct.unpack_from("<II", table, pos)
            pos += 8
            if entry == name.lower():
                f.seek(offset)
                return f.read(size)
    raise KeyError(name)


def decode_wav(data):
    """Stereo float samples from a PCM or IMA ADPCM (Microsoft 0x11) WAV."""
    chunks, pos = {}, 12
    while pos + 8 <= len(data):
        size = struct.unpack_from("<I", data, pos + 4)[0]
        chunks.setdefault(data[pos:pos + 4], data[pos + 8:pos + 8 + size])
        pos += 8 + size + (size & 1)
    fmt, channels, rate, _, align, _ = struct.unpack_from("<HHIIHH", chunks[b"fmt "])
    body = chunks[b"data"]
    if fmt == 1:
        pcm = np.frombuffer(body[:len(body) // (2 * channels) * 2 * channels], "<i2").reshape(-1, channels).T
        return pcm / 32768, rate
    assert fmt == 0x11, fmt
    out = [[] for _ in range(channels)]
    for start in range(0, len(body) - 4 * channels + 1, align):
        block = body[start:start + align]
        predictor, index = [], []
        for c in range(channels):
            p, i = struct.unpack_from("<hB", block, 4 * c)
            predictor.append(p)
            index.append(min(i, 88))
            out[c].append(p)
        for word in range(4 * channels, len(block) - 4 * channels + 1, 4 * channels):
            for c in range(channels):
                for byte in block[word + 4 * c:word + 4 * c + 4]:
                    for nibble in (byte & 15, byte >> 4):
                        step = IMA_STEPS[index[c]]
                        diff = step >> 3
                        if nibble & 4: diff += step
                        if nibble & 2: diff += step >> 1
                        if nibble & 1: diff += step >> 2
                        predictor[c] = max(-32768, min(32767, predictor[c] - diff if nibble & 8 else predictor[c] + diff))
                        index[c] = max(0, min(88, index[c] + IMA_INDEX[nibble]))
                        out[c].append(predictor[c])
    n = min(len(o) for o in out)
    audio = np.array([o[:n] for o in out], float) / 32768
    return (audio if channels == 2 else np.vstack([audio, audio])), rate


class Library:
    """Stock recordings, resampled to 44.1 kHz stereo."""

    def __init__(self, game):
        self.package = Path(game) / "Resource" / "Common" / "SoundData.fpk"

    def __call__(self, name):
        audio, rate = decode_wav(fpk_file(self.package, name + ".wav"))
        n = audio.shape[1] * SR // rate
        return np.fft.irfft(np.fft.rfft(audio, axis=1), n, axis=1) * (n / audio.shape[1])


# ---- the mix --------------------------------------------------------------------------------
class Score:
    """A stereo mix bus. Sounds are added at a start time with a pan from -1 (left) to 1 (right)."""

    def __init__(self, seconds, seed):
        self.bus = np.zeros((2, int(seconds * SR)))
        self.rng = np.random.default_rng(seed)

    def add(self, start, sound, gain=1.0, pan=0.0):
        if sound.ndim == 1:
            angle = (pan + 1) * np.pi / 4
            sound = np.vstack([sound * np.cos(angle), sound * np.sin(angle)]) * np.sqrt(2)
        i = int(start * SR)
        if i < 0:
            sound, i = sound[:, -i:], 0
        n = min(sound.shape[1], self.bus.shape[1] - i)
        tail = min(n, int(.03 * SR))  # every layer ends at silence, even where its buffer is cut short
        sound = sound[:, :n].copy()
        sound[:, n - tail:] *= np.linspace(1, 0, tail)
        self.bus[:, i:i + n] += sound * gain

    def recording(self, start, audio, gain, skip=0.0, length=None, fade=.6):
        """Place a stock recording, optionally trimmed and faded out over its last `fade` seconds."""
        clip = audio[:, int(skip * SR):]
        if length:
            clip = clip[:, :int(length * SR)].copy()
            k = int(fade * SR)
            clip[:, -k:] *= np.linspace(1, 0, k) ** 2
        self.add(start, clip, gain)

    # ---- hextech layer ------------------------------------------------------------------------
    def strike(self, start, gain, body=1.0):
        """The reveal crack: a click, a bright burst of noise, a mid slap and a resonant knock."""
        t = times(int(.6 * SR))
        noise = self.rng.standard_normal((2, t.size))
        click = shaped(noise, highpass(3000)) * np.exp(-t / .0025)
        bright = shaped(noise, highpass(1800)) * np.exp(-t / .03) * .45
        slap = shaped(noise, band(250, 1600)) * np.exp(-t / .055) * .5 * body
        knock = sum(np.sin(2 * np.pi * f * t + self.rng.uniform(0, 6)) * np.exp(-t / d) * a
                    for f, d, a in ((150, .12, 1), (232, .09, .7), (395, .06, .5), (610, .04, .35)))
        self.add(start, (click + bright + slap + knock * .22 * body) * np.clip(t / .0004, 0, 1), gain)

    def thump(self, start, gain, freq=49.0, decay=.35):
        """Sub weight under the strike: a sine that drops onto its pitch, lightly saturated."""
        t = times(int(decay * 6 * SR))
        f = freq * (1 + 1.4 * np.exp(-t / .03))
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / decay) * np.clip(t / .002, 0, 1)
        self.add(start, np.tanh(1.8 * tone) / np.tanh(1.8), gain)

    def crystal(self, start, gain, notes, decay=1.2, strum=.06, spread=.8, shimmer=2.5):
        """Struck glass bars tuned to the chord: each bar has bar-mode overtones and a slow beating."""
        n = int(decay * 5 * SR)
        t = times(n)
        mix = np.zeros((2, n))
        for note in notes:
            f = hz(note)
            delay = self.rng.uniform(0, strum)
            bar = np.zeros(n)
            for ratio, amp, life in ((1, 1, 1), (2.756, .42, .45), (5.404, .18, .2)):
                if f * ratio > 16000:
                    continue
                beat = 1 + .5 * np.sin(2 * np.pi * self.rng.uniform(.6, 1) * shimmer * t + self.rng.uniform(0, 6))
                bar += amp * beat * np.exp(-t / (decay * life)) * np.sin(2 * np.pi * f * ratio * t + self.rng.uniform(0, 6))
            bar *= np.clip(t / .001, 0, 1) * (f / 1000) ** -.35
            shift = int(delay * SR)
            bar = np.concatenate([np.zeros(shift), bar[:n - shift]])
            angle = (np.clip(spread * self.rng.uniform(-1, 1), -1, 1) + 1) * np.pi / 4
            mix += np.vstack([np.cos(angle), np.sin(angle)]) * bar
        self.add(start, mix / len(notes) ** .5, gain)

    def glitter(self, start, gain, length, density=60.0, low=5000.0, high=12000.0):
        """A spray of tiny metallic grains that thins out: the sparkle over a reveal."""
        n = int((length + .1) * SR)
        mix = np.zeros((2, n))
        count = int(density * length)
        for _ in range(count):
            at = length * self.rng.uniform(0, 1) ** 1.8  # most grains early, fewer later
            f = np.exp(self.rng.uniform(np.log(low), np.log(high)))
            life = self.rng.uniform(.004, .03)
            k = int(life * 6 * SR)
            g = times(k)
            grain = np.sin(2 * np.pi * f * g + self.rng.uniform(0, 6)) * np.exp(-g / life) * (1 - at / length) ** .7
            angle = self.rng.uniform(0, np.pi / 2)
            i = int(at * SR)
            mix[:, i:i + k] += np.vstack([np.cos(angle), np.sin(angle)]) * grain[:min(k, n - i)]
        self.add(start, mix * 1.6 / np.sqrt(max(1, count) / 10), gain)

    def riser(self, start, length, gain, top=7000.0):
        """Charged air that brightens and swells into the next downbeat (start + length)."""
        t = times(int(length * SR))
        noise = self.rng.standard_normal((2, t.size))
        edges = np.geomspace(200, top, 10)
        out = np.zeros_like(noise)
        for i, (lo, hi) in enumerate(zip(edges, edges[1:])):
            x = i / (len(edges) - 2)
            peak = length * (.45 + .55 * x)
            out += shaped(noise, band(lo, hi)) * np.exp(-((t - peak) / (length * .3)) ** 2) * (1.4 - .6 * x)
        self.add(start, out * (t / length) ** 2 * .45, gain)

    def swell(self, start, length, gain, notes, decay=1.0):
        """Crystal played backwards so it rushes into start + length."""
        held = Score(decay * 5, int(self.rng.integers(1 << 30)))
        held.crystal(0, 1, notes, decay=decay, strum=0)
        tail = held.bus[:, :int(length * SR)][:, ::-1]
        self.add(start, tail * np.linspace(0, 1, tail.shape[1]) ** 1.5, gain)

    def swish(self, start, length, gain, rising=True, flutter=8.0):
        """Cards riffling past: a moving noise band with a gentle flutter.

        A hard on/off flutter at 16-26 Hz played in game as a stutter, so the flutter is a
        smooth dip to 40% at 8-13 Hz.
        """
        t = times(int(length * SR))
        noise = self.rng.standard_normal((2, t.size))
        edges = np.geomspace(300, 7000, 8)
        out = np.zeros_like(noise)
        for i, (lo, hi) in enumerate(zip(edges, edges[1:])):
            x = i / (len(edges) - 2)
            peak = length * ((.2 + .6 * x) if rising else (.8 - .6 * x))
            out += shaped(noise, band(lo, hi)) * np.exp(-((t - peak) / (length * .25)) ** 2)
        rate = flutter * (1 + .6 * (t / length if rising else 1 - t / length))
        riffle = .7 + .3 * np.sin(2 * np.pi * np.cumsum(rate) / SR)
        self.add(start, shaped(out * riffle, lowpass(11000)) * np.sin(np.pi * t / length) * .5, gain)

    def ticks(self, start, count, span, gain, low=2600.0, high=5200.0):
        """Small metallic ticks that speed up and climb."""
        for i in range(count):
            x = i / max(1, count - 1)
            at = start + span * (1 - (1 - x) ** 1.6)
            t = times(int(.06 * SR))
            f = low * (high / low) ** x
            tick = (np.sin(2 * np.pi * f * t) + .5 * np.sin(2 * np.pi * f * 2.76 * t)) * np.exp(-t / .008)
            self.add(at, tick * np.clip(t / .0005, 0, 1), gain * (.6 + .4 * x), pan=-.5 + x)

    # ---- the room and the master -------------------------------------------------------------
    def hall(self, seconds, mix, predelay=.02):
        """Convolve with a synthetic stereo room. The wet path skips the deep bass."""
        n = int(seconds * 1.15 * SR)
        t = times(n)
        ir = np.zeros((2, n))
        for lo, hi, scale in ((20, 250, 1.1), (250, 1000, 1.0), (1000, 4000, .85), (4000, 20000, .6)):
            ir += shaped(self.rng.standard_normal((2, n)), band(lo, hi)) * np.exp(-6.9 * t / (seconds * scale))
        ir = np.hstack([np.zeros((2, int(predelay * SR))), ir * np.clip(t / .004, 0, 1)])
        ir /= np.sqrt((ir ** 2).sum(axis=1, keepdims=True))
        dry = self.bus
        send = shaped(dry, highpass(200))
        size = 1 << int(np.ceil(np.log2(dry.shape[1] + ir.shape[1])))
        wet = np.fft.irfft(np.fft.rfft(send, size) * np.fft.rfft(ir, size), size)[:, :dry.shape[1]]
        self.bus = dry + (wet + .2 * wet[::-1]) * mix * 2

    def write(self, path, loudness_db=-20.0, ceiling_db=-3.0):
        """Normalize to stock-stinger loudness (RMS over the sounding part) under a soft ceiling."""
        bus = shaped(self.bus, highpass(26, 3))
        frames = bus[:, :bus.shape[1] // 2205 * 2205].reshape(2, -1, 2205)
        rms = np.sqrt((frames ** 2).mean(axis=(0, 2)))
        sounding = rms[rms > rms.max() * .1]
        bus *= 10 ** (loudness_db / 20) / np.sqrt((sounding ** 2).mean())
        ceiling = 10 ** (ceiling_db / 20)
        bus = np.where(np.abs(bus) > ceiling * .7, np.sign(bus) * (ceiling * .7 + ceiling * .3 * np.tanh(
            (np.abs(bus) - ceiling * .7) / (ceiling * .3))), bus)
        loud = np.abs(bus).max(axis=0)
        last = np.nonzero(loud > 10 ** (-60 / 20))[0][-1]
        bus = bus[:, :last + int(.05 * SR)]
        fade = int(.08 * SR)
        bus[:, -fade:] *= np.linspace(1, 0, fade)
        pcm = np.round(np.clip(bus, -1, 1) * 32767).astype("<i2")
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes(pcm.T.tobytes())


def chord(octaves):
    return [n + str(o) for o in octaves for n in G_MAJOR]


def pick():
    # Locking the choice in: a strike with real weight and one bright crystal glint.
    s = Score(2.0, 11)
    s.strike(0, .8, body=2.2)
    s.thump(0, .55, freq=55, decay=.22)
    s.crystal(.01, .3, ["D7", "G7"], decay=.45, strum=.02, spread=.3)
    s.glitter(.01, .12, .5, density=40)
    s.hall(1.2, .18)
    return s


def reroll():
    # The offer turns over: a riffle of cards one way and back, ticks, and a fresh sparkle.
    s = Score(1.8, 23)
    s.swish(0, .28, .9, rising=True)
    s.swish(.2, .4, .75, rising=False)
    s.ticks(.04, 7, .34, .14)
    s.strike(.44, .45, body=1.6)
    s.thump(.44, .4, freq=62, decay=.14)
    s.crystal(.45, .22, ["G6", "B6", "D7"], decay=.35, strum=.05)
    s.glitter(.45, .15, .6, density=50)
    s.hall(1.0, .16)
    return s


def silver(civ):
    # A modest reveal: strike and glint, the "very good" chord blooming underneath.
    s = Score(3.0, 31)
    s.recording(-.05, civ("NotificationVeryGood"), .8, length=2.9, fade=1.0)
    s.strike(0, .6, body=1.5)
    s.thump(0, .22, decay=.3)
    s.crystal(.01, .4, chord([6]) + ["G7"], decay=.8, strum=.05)
    s.glitter(.01, .25, .9, density=45)
    s.hall(1.4, .2)
    return s


def gold(civ):
    # Charge, then a bright reveal: a short riser into the strike, the second wonder take swelling up.
    s = Score(3.8, 47)
    hit = .45
    s.riser(0, hit, .55)
    s.swell(hit - .3, .3, .3, chord([6]))
    s.recording(hit - .05, civ("WonderCompleteRev1"), .9, length=3.3, fade=1.2)
    s.strike(hit, .75, body=1.5)
    s.thump(hit, .28, decay=.45)
    s.crystal(hit + .01, .5, chord([5, 6]) + ["G7"], decay=1.3, strum=.07)
    s.glitter(hit, .35, 1.6, density=80)
    s.hall(1.9, .22)
    return s


def prismatic(civ):
    # The big one: a long charge with the crystal rushing in, a deep strike, the full wonder-completed
    # swell and a crystal bed that keeps glittering above it.
    s = Score(5.6, 89)
    hit = .85
    s.riser(0, hit, .7, top=9000)
    s.swell(hit - .55, .55, .4, chord([5, 6]))
    s.thump(hit - .6, .1, freq=36, decay=.25)
    s.recording(hit - .15, civ("NotificationWonderCompleted"), 1.0)
    s.strike(hit, 1.0, body=1.6)
    s.strike(hit + .025, .45, body=.4)
    s.thump(hit, .45, decay=.4)
    s.crystal(hit + .01, .55, chord([5, 6, 7]), decay=2.4, strum=.12, shimmer=3.5)
    s.crystal(hit + 1.1, .25, ["D6", "G6", "B6", "D7"], decay=1.6, strum=.3)
    s.glitter(hit, .45, 3.2, density=110)
    s.hall(2.6, .26)
    return s


def write_definitions():
    xml = OUT / "XML"
    xml.mkdir(parents=True, exist_ok=True)
    defines = ["<?xml version=\"1.0\" encoding=\"utf-8\"?>", "<AudioDefinesFile>", "  <SoundDatas>"]
    scripts = ["<?xml version=\"1.0\" encoding=\"utf-8\"?>", "<Script2DFile>", "  <Script2DSounds>"]
    for script, sound, filename, volume in CUES:
        # In game, a bare name did not find the WAV in our Sounds folder. Each cue names its WAV
        # by the path tools/package.py installs it to, from the game folder.
        path = "Assets\\DLC\\HextechMayhem\\Sounds\\Interface\\" + filename
        defines += ["    <SoundData>", f"      <SoundID>{sound}</SoundID>", f"      <Filename>{path}</Filename>",
                    "      <bDontCache/>", "      <LoadType>DYNAMIC_RES</LoadType>", "    </SoundData>"]
        scripts += ["    <Script2DSound>", f"      <ScriptID>{script}</ScriptID>", f"      <SoundID>{sound}</SoundID>",
                    "      <SoundType>GAME_SFX</SoundType>", f"      <iMinVolume>{volume}</iMinVolume>",
                    f"      <iMaxVolume>{volume}</iMaxVolume>", "      <bDontTriggerDuplicates>1</bDontTriggerDuplicates>",
                    "    </Script2DSound>"]
    (xml / "CHM_AudioDefines.xml").write_text("\n".join(defines + ["  </SoundDatas>", "</AudioDefinesFile>", ""]), encoding="utf-8")
    (xml / "CHM_Audio2DScripts.xml").write_text("\n".join(scripts + ["  </Script2DSounds>", "</Script2DFile>", ""]), encoding="utf-8")


def write_reveals(game, folder):
    civ = Library(game)
    for (_, _, filename, _), build in zip(CUES[2:], (silver, gold, prismatic)):
        build(civ).write(folder / f"{filename}.wav")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game", type=Path, required=True, help="Civilization V install folder (read only)")
    args = parser.parse_args()
    folder = OUT / "Interface"
    folder.mkdir(parents=True, exist_ok=True)
    for (_, _, filename, _), build in zip(CUES[:2], (pick, reroll)):
        build().write(folder / f"{filename}.wav")
    write_reveals(args.game, folder)
    write_definitions()


if __name__ == "__main__":
    main()
