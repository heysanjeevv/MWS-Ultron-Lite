"""ULTRON's voice colour (owner, 10 Dec: "aawaz me depth, Ultron jaisi", Hindi and English).

Takes a sentence the neural voice made (mp3) and renders a deeper, resonant version to a wav, offline and fast, with
Apple's own audio units (no extra installs):
  main layer   pitched down (time unchanged, so the word-by-word subtitles stay in sync)
  sub layer    the same words an octave lower, mixed in quietly: the low "machine" undertone
  metal        a few very short echoes (comb), the faint robotic ring
  low shelf    more chest, a little less hiss
  room         a touch of large-hall reverb for weight
Any failure returns None and the plain mp3 plays instead."""
from __future__ import annotations

import numpy as np

PRESET = {"main_cents": -250, "sub_cents": -1200, "sub_gain": 0.30, "metal": 0.16, "bass_db": 5.0,
          "air_db": -2.5, "reverb": 9.0, "gain": 1.15}
NEUTRAL = {"main_cents": 0, "sub_cents": -1200, "sub_gain": 0.0, "metal": 0.0, "ring": 0.0, "ring_hz": 50.0,
           "bass_db": 0.0, "air_db": 0.0, "reverb": 0.0, "gain": 1.1}     # a voice recipe starts from here
MAC_HI = {"main_cents": -650, "sub_cents": -1500}            # offline Hindi voice is female: take it much lower


def _read(path):
    import AVFoundation as AV
    from Foundation import NSURL
    f, _ = AV.AVAudioFile.alloc().initForReading_error_(NSURL.fileURLWithPath_(path), None)
    if f is None or f.length() <= 0:
        return None, 0
    ff = f.processingFormat()
    buf = AV.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_(ff, f.length())
    f.readIntoBuffer_error_(buf, None)
    n = int(buf.frameLength())
    x = np.frombuffer(buf.floatChannelData()[0].as_buffer(n), dtype=np.float32).copy()
    return x, float(ff.sampleRate())


def _pitch_layers(x, sr, p):
    """Both pitch layers through AVAudioEngine in manual (offline) rendering mode."""
    import AVFoundation as AV
    fmt = AV.AVAudioFormat.alloc().initStandardFormatWithSampleRate_channels_(sr, 1)
    eng = AV.AVAudioEngine.alloc().init()
    out = []
    pads = int(sr * 0.25)                                   # let the pitch units flush their tail
    for cents in (p["main_cents"], p["sub_cents"] if p["sub_gain"] > 0 else None):
        if cents is None:
            out.append(np.zeros_like(out[0]))
            continue
        if abs(cents) < 1:
            out.append(np.concatenate([x, np.zeros(pads, np.float32)]))
            continue
        eng = AV.AVAudioEngine.alloc().init()
        pl = AV.AVAudioPlayerNode.alloc().init()
        tp = AV.AVAudioUnitTimePitch.alloc().init()
        tp.setPitch_(float(cents))
        tp.setOverlap_(16.0)
        eng.attachNode_(pl)
        eng.attachNode_(tp)
        eng.connect_to_format_(pl, tp, fmt)
        eng.connect_to_format_(tp, eng.mainMixerNode(), fmt)
        ok, err = eng.enableManualRenderingMode_format_maximumFrameCount_error_(0, fmt, 4096, None)
        if not ok:
            return None
        ok, err = eng.startAndReturnError_(None)
        if not ok:
            return None
        src = AV.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_(fmt, len(x) + pads)
        src.setFrameLength_(len(x) + pads)
        a = np.frombuffer(src.floatChannelData()[0].as_buffer(len(x) + pads), dtype=np.float32)
        a[:] = 0
        a[:len(x)] = x
        pl.scheduleBuffer_completionHandler_(src, None)
        pl.play()
        total, got = len(x) + pads, []
        blk = AV.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_(eng.manualRenderingFormat(), 4096)
        done = 0
        while done < total:
            n = min(4096, total - done)
            st, err = eng.renderOffline_toBuffer_error_(n, blk, None)
            if st != 0:                                     # AVAudioEngineManualRenderingStatusSuccess
                break
            m = int(blk.frameLength())
            got.append(np.frombuffer(blk.floatChannelData()[0].as_buffer(m), dtype=np.float32).copy())
            done += m
        eng.stop()
        y = np.concatenate(got) if got else np.zeros(0, np.float32)
        out.append(y)
    k = min(len(o) for o in out)
    return out[0][:k], out[1][:k]


def _shelf(x, sr, f0, db, high=False):
    """RBJ biquad shelf."""
    from scipy.signal import lfilter
    A = 10 ** (db / 40)
    w = 2 * np.pi * f0 / sr
    cw, sw = np.cos(w), np.sin(w)
    al = sw / 2 * np.sqrt(2)
    s = -1 if high else 1
    b0 = A * ((A + 1) - s * (A - 1) * cw + 2 * np.sqrt(A) * al)
    b1 = s * 2 * A * ((A - 1) - s * (A + 1) * cw)
    b2 = A * ((A + 1) - s * (A - 1) * cw - 2 * np.sqrt(A) * al)
    a0 = (A + 1) + s * (A - 1) * cw + 2 * np.sqrt(A) * al
    a1 = -s * 2 * ((A - 1) + s * (A + 1) * cw)
    a2 = (A + 1) + s * (A - 1) * cw - 2 * np.sqrt(A) * al
    return lfilter([b0 / a0, b1 / a0, b2 / a0], [1, a1 / a0, a2 / a0], x).astype(np.float32)


def _room(x, sr, wet):
    """A small, dark Schroeder-style tail (parallel damped combs), mixed in at wet %."""
    if wet <= 0:
        return x
    y = np.zeros(len(x) + int(sr * 0.6), np.float32)
    xx = np.concatenate([x, np.zeros(len(y) - len(x), np.float32)])
    from scipy.signal import lfilter
    for ms, g in ((29.7, 0.78), (37.1, 0.76), (41.1, 0.74), (43.7, 0.72)):
        d = int(sr * ms / 1000)
        a = np.zeros(d + 1)
        a[0], a[d] = 1, -g
        y += lfilter([1], a, xx).astype(np.float32)
    y = _shelf(y, sr, 2500, -9, high=True) / 4
    return (xx * (1 - wet / 100) + y * (wet / 100) * 1.6)[:len(x) + int(sr * 0.35)]


def render(src_mp3: str, dst_wav: str, preset: dict | None = None) -> str | None:
    p = {**PRESET, **(preset or {})}
    try:
        x, sr = _read(src_mp3)
        if x is None or sr <= 0:
            return None
        layers = _pitch_layers(x, sr, p)
        if layers is None:
            return None
        main, sub = layers
        y = main + sub * p["sub_gain"]
        if p["metal"] > 0:                                   # robotic ring: three short echoes
            for ms, g in ((7.0, 1.0), (11.0, 0.7), (17.0, 0.5)):
                d = int(sr * ms / 1000)
                y[d:] += y[:-d] * (p["metal"] * g)
        if p.get("ring", 0) > 0:                             # synthetic edge: ring modulation mixed in
            t = np.arange(len(y)) / sr
            y = y * (1 - p["ring"]) + y * np.sin(2 * np.pi * p.get("ring_hz", 50) * t).astype(np.float32) * p["ring"] * 1.4
        y = _shelf(y, sr, 180, p["bass_db"])
        y = _shelf(y, sr, 6000, p["air_db"], high=True)
        y = _room(y, sr, p["reverb"])
        pk = float(np.max(np.abs(y))) or 1.0
        y = np.tanh(y / pk * 1.2 * p["gain"]) * 0.92          # loud, but never clips
        _write_wav(dst_wav, y, int(sr))
        return dst_wav
    except Exception as e:  # noqa: BLE001
        print("voicefx failed, plain voice:", repr(e)[:120], flush=True)
        return None


def trim(src: str, dst: str, tail: float = 0.2, lead: float = 0.03):
    """Cut the dead air before and after the words (speed). Returns (seconds cut from the start,), or None."""
    try:
        x, sr = _read(src)
        if x is None or sr <= 0:
            return None
        loud = np.flatnonzero(np.abs(x) > max(0.008, 0.02 * float(np.max(np.abs(x)))))
        if not len(loud):
            return None
        a, b = max(0, int(loud[0] - lead * sr)), min(len(x), int(loud[-1] + tail * sr))
        _write_wav(dst, x[a:b], int(sr))
        return (a / sr,)
    except Exception as e:  # noqa: BLE001
        print("trim failed:", repr(e)[:100], flush=True)
        return None


def _write_wav(path, y, sr):
    import wave
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
