"""Faster Whisper for short questions (owner, 16 Dec: the reply must start within a second).

Whisper always listens to a 30 s window, mostly silence for a 3 s question, and ~95% of its time goes there. Here the
window is cut to 10 or 15 s when the question is short: about 2.4 s -> 0.8 s on this M1, same words in tests. If the
short window misfires (it can loop or come back empty on a one-word question) the full window is used once."""
from __future__ import annotations

import re

FULL = 1500
_ctx = [FULL]
_ready = False


def install():
    """Patch the encoder to honour the window, and stop MLX from hoarding memory (it kept > 1 GB on an 8 GB Mac)."""
    global _ready
    if _ready:
        return
    import mlx.core as mx
    import mlx.nn as nn
    from mlx_whisper import whisper as W

    def call(self, x):
        x = x[:, :2 * _ctx[0]]
        x = nn.gelu(self.conv1(x))
        x = nn.gelu(self.conv2(x))
        x = x + self._positional_embedding[:x.shape[1]]
        for b in self.blocks:
            x, _, _ = b(x)
        return self.ln_post(x)
    W.AudioEncoder.__call__ = call
    try:
        mx.set_cache_limit(64 * 1024 * 1024)
    except AttributeError:
        mx.metal.set_cache_limit(64 * 1024 * 1024)
    _ready = True


def window(seconds: float) -> int:
    return 500 if seconds <= 8.5 else 750 if seconds <= 13.5 else FULL


def loop_unit(txt: str):
    """'Haan. Haan. Haan. Haan' -> 'Haan.'; None when the text is not one phrase repeated 3+ times."""
    toks = re.findall(r"[^\s.,!?]+[.,!?]*", txt)
    k = [re.sub(r"\W", "", w.lower()) for w in toks]
    for n in range(1, len(k) // 3 + 1):
        if k[:n] == k[n:2 * n] == k[2 * n:3 * n]:
            return " ".join(toks[:n])
    return None


# what the model writes for market words it mishears, short window or full
_FIX = [(re.compile(r"\btop (?:din+ers?|den+ers?|gain+er)\b", re.I), "Top gainers"),
        (re.compile(r"\bsonak\b(?= (?:kit|ka |ki |ke ))", re.I), "Sona"),
        (re.compile(r"\btraded room\b", re.I), "Trade room"),
        (re.compile(r"\b(?:crewd|crewed|crode|crowd) (?:all|oil)\b", re.I), "Crude oil"),
        (re.compile(r"\bf\.?\s?i+\.?\s?d\.?i+\b", re.I), "FII DII")]


def fix(txt: str) -> str:
    for rx, rep in _FIX:
        txt = rx.sub(rep, txt)
    return txt


def transcribe(audio, model: str, prompt: str) -> str:
    import mlx_whisper
    secs = len(audio) / 16000

    def run(ctx):
        _ctx[0] = ctx
        try:
            r = mlx_whisper.transcribe(audio, path_or_hf_repo=model, language="en", initial_prompt=prompt,
                                       condition_on_previous_text=False, no_speech_threshold=0.5, verbose=None,
                                       temperature=0.0, sample_len=min(224, int(16 + secs * 10)))
        finally:
            _ctx[0] = FULL
        return (r.get("text") or "").strip()
    ctx = window(secs)
    txt = run(ctx)
    unit = loop_unit(txt)
    if ctx < FULL and (not txt or unit):
        if unit and len(re.sub(r"\W", "", unit)) >= 4:
            return fix(unit)
        txt = run(FULL)
        unit = loop_unit(txt)
    return fix(unit or txt)
