"""Voice: microphone capture with silence detection, Whisper (Hinglish model, runs on this Mac), and speech output.

- Listening: 16 kHz mono from the default mic. Recording ends ~0.55 s after you stop talking (max 20 s); if nothing
  is said within 7 s it gives up. The live level drives the orb.
- Understanding: mlx-whisper with a Hinglish fine-tune: Hindi comes out as Roman Hinglish, English as English.
  Audio never leaves the Mac.
- Speaking: macOS voices (NSSpeechSynthesizer). Tara (English, India) by default, Lekha for Devanagari text.
"""
from __future__ import annotations

import os
import queue
import re
import threading
import time
from concurrent.futures import Future
from typing import Callable, Optional

import numpy as np

SR = 16000


def mic_status() -> str:
    """'granted', 'denied', 'restricted' or 'undetermined' (macOS microphone permission for this app)."""
    try:
        import AVFoundation as AV
        st = AV.AVCaptureDevice.authorizationStatusForMediaType_(AV.AVMediaTypeAudio)
        return {0: "undetermined", 1: "restricted", 2: "denied", 3: "granted"}.get(int(st), str(st))
    except Exception as e:  # noqa: BLE001
        return "unknown:" + str(e)[:40]


def request_mic(done: Optional[Callable[[bool], None]] = None):
    """Shows macOS's 'Ultron would like to access the microphone' prompt (once)."""
    try:
        import AVFoundation as AV

        def cb(ok):
            print("mic: permission", "granted" if ok else "denied", flush=True)
            if done:
                done(bool(ok))
        AV.AVCaptureDevice.requestAccessForMediaType_completionHandler_(AV.AVMediaTypeAudio, cb)
    except Exception as e:  # noqa: BLE001
        print("mic: request failed", e, flush=True)
MODEL = os.getenv("FRIDAY_WHISPER", "getzenproducts/whisper-hindi2hinglish-apex-mlx-4bit")
PROMPT = ("Ultron, Friday, Nifty, Bank Nifty, Sensex, Reliance, HDFC Bank, Infosys, TCS, gold, silver, crude, chart, "
          "support, resistance, market update, top gainers, sector, news.")


TIMING: dict = {}   # one question's milestones (time.time()), printed as one "timing:" line when the voice starts


def timing_line():
    t = TIMING
    if "say" not in t:
        return
    now = time.time()
    seg = []
    if "speech_end" in t and "heard" in t:
        seg.append(f"silence-wait {t.get('rec_end', t['heard']) - t['speech_end']:.2f}s")
        seg.append(f"whisper {t['heard'] - t.get('rec_end', t['speech_end']):.2f}s")
    if "submit" in t and "answer" in t:
        seg.append(f"answer {t['answer'] - t['submit']:.2f}s")
    seg.append(f"voice {now - t['say']:.2f}s")
    t0 = t.get("speech_end", t.get("submit", t["say"]))
    if "first" in t:
        seg.append(f"FIRST SOUND {t['first'] - t0:.2f}s")
    seg.append(f"TOTAL {now - t0:.2f}s")
    print(time.strftime("%H:%M:%S"), "timing:", " | ".join(seg), flush=True)
    TIMING.clear()


_SERVICE = threading.BoundedSemaphore(2)      # the voice service drops a third request made at the same time

class Listener:
    """One utterance at a time. Callbacks run on the worker thread: the UI must hop to the main thread."""

    def __init__(self, on_level: Callable[[float], None], on_text: Callable[[str], None],
                 on_state: Callable[[str], None]):
        self.on_level, self.on_text, self.on_state = on_level, on_text, on_state
        self.on_end: Optional[Callable[[], None]] = None      # a real question just ended (before it is understood)
        self._used = 0.0
        self._recording = False
        self.model_ready = False
        self.busy = False
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._jobs: queue.Queue = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    # ---- model: MLX streams belong to one thread, so every transcription runs on this single worker
    def _worker(self):
        try:
            from . import fastasr
            fastasr.install()
            self._warm_now()
            self.model_ready = True
        except Exception as e:
            print("whisper warm-up failed:", e, flush=True)
        while True:
            audio, box, ev = self._jobs.get()
            try:
                if audio is None:
                    self._warm_now()
                elif not box.get("drop"):            # dropped: you went on talking, so this half question is stale
                    box["text"] = self._transcribe_now(audio)
            except Exception as e:  # noqa: BLE001
                box["err"] = e
            ev.set()

    def _warm_now(self):
        import mlx_whisper
        from . import fastasr
        fastasr._ctx[0] = 500
        try:
            mlx_whisper.transcribe(np.zeros(SR // 2, dtype=np.float32), path_or_hf_repo=MODEL, language="en",
                                   verbose=None, sample_len=2, temperature=0.0)
        finally:
            fastasr._ctx[0] = fastasr.FULL
        self._used = time.time()

    def warm(self):
        """Bring the model back into memory while you are still talking (an 8 GB Mac swaps it out when idle)."""
        if time.time() - self._used > 20:
            self._used = time.time()
            self._jobs.put((None, {}, threading.Event()))

    def begin(self, audio: np.ndarray):
        """Start understanding now; collect with finish(). Set handle[0]["drop"] to throw it away."""
        box, ev = {}, threading.Event()
        self._jobs.put((audio, box, ev))
        return box, ev

    def transcribe(self, audio: np.ndarray) -> str:
        return self.finish(self.begin(audio))

    def finish(self, handle) -> str:
        box, ev = handle
        ev.wait(120)
        if "err" in box:
            raise box["err"]
        return box.get("text", "")

    def _transcribe_now(self, audio: np.ndarray) -> str:
        from . import fastasr
        with self._lock:
            txt = fastasr.transcribe(audio.astype(np.float32), MODEL, PROMPT)
        self._used = time.time()
        if txt.lower().strip(" .") in ("", "you", "thank you", "thanks for watching") or not re.search(r"\w", txt):
            return ""
        if PROMPT[:30].lower() in txt.lower():
            return ""
        return txt

    # ---- capture
    def start(self):
        if self.busy:
            self.stop()
            return
        self.busy = True
        self._stop.clear()
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        """Finish now (the speech so far is still transcribed)."""
        self._stop.set()

    def busy_again(self) -> bool:
        """True when a new recording has started, so nothing should be said over it."""
        return self.busy and self._recording

    def cancel(self):
        self._cancel = True
        self._stop.set()

    def _run(self):
        import sounddevice as sd
        self._cancel = False
        q: queue.Queue = queue.Queue()
        chunks: list[np.ndarray] = []
        st = mic_status()
        if st in ("denied", "restricted"):
            self.busy = False
            print("mic: permission", st, flush=True)
            self.on_state("mic_denied")
            return
        if st == "undetermined":
            ev = threading.Event()
            request_mic(lambda ok: ev.set())
            ev.wait(60)
            if mic_status() != "granted":
                self.busy = False
                self.on_state("mic_denied")
                return
        self._recording = True
        self.on_state("listening")
        self.warm()
        try:
            stream = sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=SR // 20,
                                    callback=lambda d, f, t, s: q.put(d[:, 0].copy()))
        except Exception as e:
            self.busy = False
            self._recording = False
            self.on_state("mic_error:" + str(e)[:80])
            return
        noise = 0.004
        started = False
        last_voice = first_voice = 0.0
        spec = None                        # the question being understood during the closing pause
        t0 = time.time()

        def speech():                      # without the silence before you started talking (0.3 s kept)
            thr_ = max(0.012, noise * 3.0)
            first = next((k for k, c in enumerate(chunks) if float(np.sqrt(np.mean(c * c))) > thr_), 0)
            return np.concatenate(chunks[max(0, first - 6):])
        with stream:
            while not self._stop.is_set():
                try:
                    c = q.get(timeout=0.3)
                except queue.Empty:
                    continue
                chunks.append(c)
                rms = float(np.sqrt(np.mean(c * c)) + 1e-9)
                if not started and time.time() - t0 < 0.4:
                    noise = 0.7 * noise + 0.3 * rms
                thr = max(0.012, noise * 3.0)
                self.on_level(min(1.0, rms / max(thr * 4, 0.05)))
                now = time.time()
                if rms > thr:
                    if not started:
                        started = True
                        first_voice = now
                    last_voice = now
                    if spec is not None:               # still talking: that was only a short pause
                        spec[0]["drop"] = True
                        spec = None
                elif started and spec is None and now - last_voice > 0.18:
                    spec = self.begin(speech())        # speed: understand it while waiting to see if you are done
                if started and now - last_voice > 0.55:     # speed (owner): answer sooner after you stop
                    break
                if not started and now - t0 > 7:
                    break
                if now - t0 > 20:
                    break
        self._recording = False
        self.on_level(0.0)
        peak = max((float(np.abs(c).max()) for c in chunks), default=0.0)
        print(f"mic: {len(chunks) / 20:.1f}s captured, peak {peak:.4f}, noise {noise:.4f}, speech={started}", flush=True)
        if not self._cancel and chunks and peak == 0.0:
            self.busy = False
            self.on_state("mic_denied")
            return
        if self._cancel or not started:
            self.busy = False
            self.on_state("idle" if self._cancel else "no_speech")
            return
        TIMING.clear()
        TIMING["speech_end"], TIMING["rec_end"] = last_voice, time.time()
        if self.on_end and last_voice - first_voice > 0.8:     # long enough to be a question, not "stop" or a cough
            self.on_end()
        self.on_state("transcribing")
        try:
            txt = self.finish(spec or self.begin(speech()))
            TIMING["heard"] = time.time()
        except Exception as e:
            txt = ""
            print("transcribe failed:", e, flush=True)
        self.busy = False
        if txt:
            self.on_text(txt)
        else:
            self.on_state("no_speech")


def _make_delegate():
    import objc
    from Foundation import NSObject

    class FridaySpeechDelegate(NSObject):
        owner = None

        def speechSynthesizer_willSpeakWord_ofString_(self, synth, rng, string):
            try:
                loc, ln = (rng.location, rng.length) if hasattr(rng, "location") else rng
                if self.owner is not None:
                    self.owner._on_mac_word(str(string)[loc:loc + ln])
            except Exception:  # noqa: BLE001
                pass

        def speechSynthesizer_didFinishSpeaking_(self, synth, ok):
            if self.owner is not None:
                self.owner.mac_word = None
    del objc
    return FridaySpeechDelegate


try:
    _SpeechDelegate = _make_delegate()
except Exception:  # noqa: BLE001  (class already registered on reload)
    from Foundation import NSClassFromString
    _SpeechDelegate = NSClassFromString("FridaySpeechDelegate")


class Speaker:
    """Speaks replies in a natural neural voice (Microsoft Edge read-aloud voices: Swara for Hindi, Neerja for
    English), sentence by sentence so speech starts fast; falls back to macOS voices offline. Must be used from the
    main thread. amp() gives the real loudness of what is playing, for the orb."""

    MAC = {"en": "com.apple.voice.Aman.premium", "hi": "com.apple.voice.compact.hi-IN.Lekha"}

    def __init__(self, rate: float = 195, neural: bool = True, tmp_dir: str = "/tmp"):
        from AppKit import NSSpeechSynthesizer
        self._mac = None                 # the installed-voices scan takes ~0.5 s: done on first offline use, not at start
        self.synth = NSSpeechSynthesizer.alloc().initWithVoice_(None)
        self._sdel = _SpeechDelegate.alloc().init()
        self._sdel.owner = self
        self.synth.setDelegate_(self._sdel)
        self.rate = rate
        from . import voices
        self.preset = voices.get(None)  # the chosen voice recipe (voices.py, settings "voice_id")
        self.pitch_adj = 0             # settings "voice_pitch": Hz added to the recipe's pitch
        self.fx = True                 # settings "voice_fx": False plays the plain neural voice
        threading.Thread(target=lambda: (__import__("scipy.signal"), __import__("AVFoundation")), daemon=True).start()
        self.speed = 20                # neural voice speed in percent over normal (settings "voice_speed")
        self.neural = neural
        self.muted = False
        self.tmp = tmp_dir
        os.makedirs(self.tmp, exist_ok=True)
        self.gen = 0
        self.queue: list = []          # [(gen, path)] ready to play, in order
        self.pending = 0               # sentences still being synthesised
        self.player = None
        self._lock = threading.Lock()
        self.neural_ok = True
        self.acks: dict = {}           # ready "one second" lines: {(voice, speed, lang, kind): [paths]}
        self._ack_on = False           # what is playing now is one of those
        self._ack_last = ""
        self._primed: dict = {}        # sentences voiced while the answer was still being written: {(voice, text): Future}
        self._prime_n = 0
        self.answer_at = 0.0           # when an answer (not a "one second" line) last started to sound
        self.sink = None               # live.Live while live mode is on: her voice goes through its echo canceller

    @property
    def mac(self):
        if self._mac is None:
            from AppKit import NSSpeechSynthesizer
            avail = set(NSSpeechSynthesizer.availableVoices())
            self._mac = {k: (v if v in avail else None) for k, v in self.MAC.items()}
        return self._mac

    # ---- public
    def say(self, text: str, hindi: bool = False):
        if self.muted or not text:
            return
        from . import persona
        text = persona.name_it(text).replace("ULTRON", "Ultron").replace("FRIDAY", "Friday")   # said as a name, not spelled out
        self.stop(keep_ack=True)             # "one second" finishes, then the answer follows straight on
        TIMING["say"] = time.time()
        self.cur_text, self.cur_t0 = text, time.time() + 0.9    # for on-screen subtitles
        self.gen += 1
        g = self.gen
        lang = "hi" if hindi else "en"
        if not (self.neural and self.neural_ok):
            return self._mac_say(text, lang)
        parts = self._sentences(text)
        self.pending = len(parts)
        self._tail = threading.Thread(target=self._synth_all, args=(g, parts, lang, text), daemon=True)
        self._tail.start()

    def more_begin(self) -> int:
        """The answer goes on: stay "speaking" until more_end, even if the next sentence is not here yet."""
        if not self.muted:
            self.pending += 1
        return self.gen

    def say_more(self, text: str, hindi: bool, g: int):
        """One more sentence of the same answer, said after everything before it. Nothing if it was stopped meanwhile."""
        if self.muted or not text or g != self.gen or not (self.neural and self.neural_ok):
            return
        from . import persona
        text = persona.name_it(text).replace("ULTRON", "Ultron").replace("FRIDAY", "Friday")
        parts = self._sentences(text)
        self.pending += len(parts)
        prev = getattr(self, "_tail", None)
        self._tail = threading.Thread(target=self._synth_all, args=(g, parts, "hi" if hindi else "en", text, prev), daemon=True)
        self._tail.start()

    def more_end(self, g: int):
        if g == self.gen:
            self.pending = max(0, self.pending - 1)

    def speaking(self) -> bool:
        self._pump()
        if self.synth.isSpeaking():
            return True
        if self.player is not None and self.player.isPlaying():
            return True
        if self.sink is not None and self.sink.playing():
            return True
        return self.pending > 0 or bool(self.queue)

    def amp(self) -> float:
        if self.sink is not None and self.sink.playing():
            return self.sink.amp()
        p = self.player
        if p is not None and p.isPlaying():
            p.updateMeters()
            db = p.averagePowerForChannel_(0)          # -160..0
            return max(0.0, min(1.0, (db + 42) / 36))
        if self.synth.isSpeaking():
            t = time.time()
            return 0.35 + 0.25 * np.sin(t * 13) * np.sin(t * 3.1)
        return 0.0

    # ---- instant first words
    ACKS = {("hi", "go"): ["Ji, dekhta hoon.", "Haan, ek second.", "Achha, batata hoon.", "Ji, abhi batata hoon."],
            ("hi", "wait"): ["Bas, ho hi gaya.", "Ek pal aur."],
            ("hi", "web"): ["Ek minute, internet par dekhta hoon.", "Ye internet se check karta hoon."],
            ("en", "web"): ["Let me look that up online.", "One moment, I'm checking the web."],
            ("en", "go"): ["Sure, let me see.", "Okay, one second.", "Right, let me check.", "Got it, one moment."],
            ("en", "wait"): ["Almost there.", "Just a moment more."]}

    def _ack_key(self, hindi, kind):
        return self.preset["id"], int(self.speed), "hi" if hindi else "en", kind

    def warm_acks(self, hindi: bool):
        """Make the short "one second" lines in the chosen voice once; they are kept on disk and play instantly."""
        pr = dict(self.preset)
        pr["rate"] = int(pr["rate"]) + self.speed - 20
        keys = {k: self._ack_key(hindi, k) for k in ("go", "wait", "web")}
        base = os.path.join(os.path.dirname(self.tmp), "acks")

        def work():
            from . import voicefx
            os.makedirs(base, exist_ok=True)
            for kind, key in keys.items():
                for i, line in enumerate(self.ACKS[(key[2], kind)]):
                    if pr["gender"] == "f":
                        line = re.sub(r"ta hoon", "ti hoon", line)
                    out = os.path.join(base, f"{key[0]}_{key[1]}_{key[2]}_{kind}{i}.wav")
                    if not os.path.exists(out):
                        raw = out[:-4] + ".raw.wav"
                        if not self.render_demo(pr, line, raw):
                            continue
                        src = raw if os.path.exists(raw) else raw[:-4] + ".mp3"
                        ok = voicefx.trim(src, out, tail=0.12)
                        os.remove(src)
                        if not ok:
                            continue
                    have = self.acks.setdefault(key, [])
                    if out not in have:
                        have.append(out)
        threading.Thread(target=work, daemon=True).start()

    def ack(self, hindi: bool, kind: str = "go") -> bool:
        """Say a short "one second" line right now, from disk. False if there is none yet or something is playing."""
        import random
        import shutil
        have = self.acks.get(self._ack_key(hindi, kind)) or []
        if self.muted or not have:
            return False
        between = kind == "wait" and self.pending > 0 and not self.queue and not self._sounding()
        if not between and self.speaking():          # between: the answer is known, its voice is still on the way
            return False
        pick = random.choice([p for p in have if p != self._ack_last] or have)
        self._ack_last = pick
        if not between:
            self.stop()
        tmp = os.path.join(self.tmp, f"ack_{self.gen}.wav")
        shutil.copyfile(pick, tmp)                   # the player deletes what it played
        with self._lock:
            self.queue.append((self.gen, tmp, [], "ack"))
        self._pump()
        return True

    def _sounding(self) -> bool:
        return bool((self.player is not None and self.player.isPlaying()) or self.synth.isSpeaking()
                    or (self.sink is not None and self.sink.playing()))

    def _ack_playing(self) -> bool:
        return self._ack_on and self._sounding()

    def stop(self, keep_ack: bool = False):
        if keep_ack and self._ack_playing():
            self.gen += 1
            with self._lock:
                self.queue.clear()
            self.pending = 0
            return
        self._ack_on = False
        self.gen += 1
        self.cur_words = []
        self.cur_clock = None
        self.mac_word = None
        with self._lock:
            self.queue.clear()
        self.pending = 0
        if self.player is not None:
            self.player.stop()
            self.player = None
        if self.sink is not None:
            self.sink.stop_playback()
        if self.synth.isSpeaking():
            self.synth.stopSpeaking()

    def play_file(self, path: str, text: str = "") -> bool:
        """Play a ready audio file now (a cached voice demo), cutting off anything being said."""
        if self.muted or not os.path.exists(path):
            return False
        import shutil
        self.stop()
        g = self.gen
        tmp = os.path.join(self.tmp, f"demo_{g}{os.path.splitext(path)[1]}")
        shutil.copyfile(path, tmp)                   # the player deletes what it played
        self.cur_text, self.cur_t0 = text, time.time()
        with self._lock:
            self.queue.append((g, tmp, []))
        return True

    def render_demo(self, preset: dict, text: str, out_path: str) -> bool:
        """Synthesise one line in a voice recipe straight to out_path (wav or mp3), off the main thread."""
        import asyncio
        import edge_tts
        mp3 = out_path.rsplit(".", 1)[0] + ".src.mp3"

        async def go():
            await edge_tts.Communicate(text, preset["voice"], rate=f"{int(preset['rate']):+d}%",
                                       pitch=f"{int(preset['pitch']):+d}Hz", volume="+15%",
                                       connect_timeout=5, receive_timeout=15, max_retries=1).save(mp3)
        for _ in range(3):
            try:
                asyncio.run(asyncio.wait_for(go(), 25))
                break
            except Exception as e:  # noqa: BLE001
                print("voice demo synth failed:", type(e).__name__, flush=True)
        else:
            return False
        if preset.get("fx"):
            from . import voicefx
            if voicefx.render(mp3, out_path, {**voicefx.NEUTRAL, **preset["fx"]}):
                os.remove(mp3)
                return True
        os.replace(mp3, out_path if out_path.endswith(".mp3") else out_path.rsplit(".", 1)[0] + ".mp3")
        return True

    # ---- internals
    @staticmethod
    def _sentences(text: str) -> list[str]:
        parts = re.split(r"(?<=[.!?।;])\s+", text.strip())
        out, buf = [], ""
        for p in parts:
            buf = (buf + " " + p).strip()
            if len(buf) > 40 or p is parts[-1]:
                out.append(buf)
                buf = ""
        if buf:
            out.append(buf)
        out = [o for o in out if o.strip()]
        # speed: a long first sentence is split at its first comma, so the voice starts sooner
        if out and len(out[0]) > 50:
            m = re.search(r"^(.{18,70}?[,:])\s+(.+)$", out[0])
            if m:
                out[0:1] = [m.group(1), m.group(2)]
        return out

    def prime(self, text: str, hindi: bool = False):
        """The answer is still being written: make the voice for the sentences that are already finished, so say() can
        start the moment the answer is complete. Wrong guesses cost nothing, they are just never played."""
        if self.muted or not text or not (self.neural and self.neural_ok):
            return
        from . import persona
        text = persona.name_it(text).replace("ULTRON", "Ultron").replace("FRIDAY", "Friday")
        for txt in self._sentences(text)[:-1][:2]:           # the last one may still grow
            key = (self._voice_key(), txt)
            if key in self._primed:
                continue
            for old in list(self._primed)[:-5]:
                del self._primed[old]
            fut = self._primed[key] = Future()
            self._prime_n += 1
            make = self._maker(f"p{self._prime_n}", "hi" if hindi else "en", lambda: True)

            def work(make=make, fut=fut, txt=txt):
                try:
                    fut.set_result(make(0, txt))
                except Exception as e:  # noqa: BLE001
                    print("prime:", repr(e)[:100], flush=True)
                    fut.set_result(None)
            threading.Thread(target=work, daemon=True).start()

    def _voice_key(self):
        return self.preset["id"], self.speed, self.pitch_adj, bool(self.fx)

    def _synth_all(self, g, parts, lang, full, after=None):
        try:
            import edge_tts
        except ImportError:
            self.neural_ok = False
            from PyObjCTools import AppHelper
            AppHelper.callAfter(self._mac_say, full, lang)
            return
        make = self._maker(g, lang, lambda: g == self.gen)
        vk = self._voice_key()

        def ready(i, txt):
            fut = self._primed.pop((vk, txt), None)          # made while the answer was still being written
            with _SERVICE:
                return (fut.result() if fut is not None else None) or make(i, txt)

        # speed (owner, 10 Dec): sentences are made two at a time (the voice service drops three) and played in order as soon as
        # the one due next is ready, instead of one after another
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as ex:
            futs = [ex.submit(ready, i, txt) for i, txt in enumerate(parts)]
            if after is not None:
                after.join(60)                             # made ahead, but said in order
            for i, f in enumerate(futs):
                try:
                    res = f.result()
                except Exception as e:  # noqa: BLE001
                    print("sentence failed:", repr(e)[:100], flush=True)
                    res = None
                if g != self.gen:
                    for f2 in futs:
                        f2.cancel()
                    return
                if res is not None:
                    if i == 0 and getattr(self, "t_say", 0):
                        self.t_first_ready = time.time()
                    with self._lock:
                        self.queue.append((g, res[0], res[1]))
                self.pending = max(0, self.pending - 1)

    def _maker(self, g, lang, alive):
        """make(i, sentence) -> (audio file, word times), in the voice chosen now."""
        import asyncio
        import edge_tts
        pr = self.preset                    # snapshot: a voice change mid-answer applies from the next answer
        voice = pr["voice"]                 # one voice for Hindi and English: Hindi accent in both (owner)
        rate = f"{int(pr['rate'] + self.speed - 20):+d}%"
        pitch = f"{int(pr['pitch'] + self.pitch_adj):+d}Hz"
        fxp = pr.get("fx")
        from . import numwords, voicefx

        def ck(txt):                        # repeated phrases without numbers are kept, so they play at once
            import hashlib
            if len(txt) > 160 or re.search(r"\d", txt):
                return None
            return hashlib.sha1(repr((pr["id"], voice, rate, pitch, bool(self.fx), txt)).encode()).hexdigest()[:20]

        async def stream(path, txt):
            words = []                      # (start s, end s, word) for word-by-word subtitles
            said, nums = numwords.spoken(txt, lang == "hi")      # figures as words of the language being spoken
            comm = edge_tts.Communicate(said, voice, rate=rate, pitch=pitch, volume="+15%", boundary="WordBoundary",
                                        connect_timeout=4, receive_timeout=12, max_retries=1)
            with open(path, "wb") as f:
                async for ch in comm.stream():
                    if ch.get("type") == "audio":
                        f.write(ch["data"])
                    elif ch.get("type") == "WordBoundary":
                        st = ch.get("offset", 0) / 1e7
                        words.append((st, st + ch.get("duration", 0) / 1e7, ch.get("text", "")))
            return numwords.collapse(words, nums)

        def colour(path):
            from . import voicefx                    # the voice's colour (voicefx.py)
            mac_hi = path.endswith(".aiff") and lang == "hi"
            if mac_hi and pr["gender"] == "m":       # offline Hindi voice is female: take it much lower for a male recipe
                rec = {**voicefx.PRESET, **voicefx.MAC_HI}
            elif self.fx and fxp:
                rec = {**voicefx.NEUTRAL, **fxp}
            else:
                return path
            wav = voicefx.render(path, path.rsplit(".", 1)[0] + "_fx.wav", rec)
            if wav:
                try:
                    os.remove(path)
                except OSError:
                    pass
                return wav
            return path

        async def one(i, txt):
            """speed: about one request in six to the voice service stalls (2-7 s instead of 1). Nothing after 1.1 s, or a
            failure, starts another one, up to three; whichever finishes first is played."""
            base = os.path.join(self.tmp, f"say_{g}_{i}")
            jobs, n, t0, err = {}, 0, time.time(), None
            end = t0 + 16 + len(txt) * 0.05
            try:
                while time.time() < end:
                    if n < 3 and (not jobs or time.time() - t0 >= 1.1 * n + len(txt) * 0.004):
                        p = f"{base}_{n}.mp3"
                        jobs[asyncio.ensure_future(stream(p, txt))] = p
                        n += 1
                    if not jobs:
                        break
                    done, _ = await asyncio.wait(list(jobs), timeout=0.15 if n < 3 else 2, return_when=asyncio.FIRST_COMPLETED)
                    for x in done:
                        p = jobs.pop(x)
                        if x.exception() is None:
                            return p, x.result()
                        err = x.exception()
            finally:
                for x, p in jobs.items():
                    x.cancel()
                    try:
                        os.remove(p)
                    except OSError:
                        pass
            raise err or asyncio.TimeoutError()

        def make(i, txt):
            """One sentence, start to finish (own event loop: runs on a pool thread)."""
            path, words, t0 = None, [], time.time()
            hit = self._phrase_get(ck(txt))
            if hit:
                return hit
            for attempt in range(3):                 # owner: the voice must never drop back to a plain one
                if not alive():
                    return None
                try:
                    path, words = asyncio.run(one(i, txt))
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"neural voice try {attempt + 1} failed:", type(e).__name__, flush=True)
            real, t1 = path is not None, time.time()
            if path is None and alive():       # offline: the Mac voice, rendered to a file and coloured too
                path, words = self._mac_file(g, i, txt, lang), []
            if path is None or not alive():
                return None
            path = colour(path)
            if i == 0:
                print(f"voice: service {t1 - t0:.2f}s | colour {time.time() - t1:.2f}s", flush=True)
            cut = path.rsplit(".", 1)[0] + "_t.wav"   # no dead air before or after the words
            lead = voicefx.trim(path, cut, tail=0.22)
            if lead:
                os.remove(path)
                path = cut
                words = [(max(0.0, a - lead[0]), max(0.0, b - lead[0]), w) for a, b, w in words]
                if real:
                    self._phrase_put(ck(txt), path, words)
            return path, words

        return make

    def _mac_file(self, g, i, txt, lang):
        """One sentence from the built-in Mac voice into an aiff (so it can get ULTRON's colour), or None."""
        import subprocess
        dev = bool(re.search(r"[\u0900-\u097F]", txt))
        name = "Lekha" if (dev or lang == "hi") else ("Aman" if self.preset["gender"] == "m" else "Tara")
        path = os.path.join(self.tmp, f"say_{g}_{i}.aiff")
        from . import numwords
        txt = numwords.spoken(txt, lang == "hi")[0]
        try:
            subprocess.run(["/usr/bin/say", "-v", name, "-r", str(int(self.rate)), "-o", path, txt],
                           timeout=20, capture_output=True)
            return path if os.path.exists(path) and os.path.getsize(path) > 1000 else None
        except Exception as e:  # noqa: BLE001
            print("mac voice file failed:", e, flush=True)
            return None

    def _phrase_get(self, key):
        import json
        import shutil
        src = os.path.join(os.path.dirname(self.tmp), "phrases", f"{key}.wav")
        if not key or not os.path.exists(src):
            return None
        try:
            words = [tuple(w) for w in json.load(open(src[:-4] + ".json"))]
            out = os.path.join(self.tmp, f"hit_{key}_{time.time_ns()}.wav")
            shutil.copyfile(src, out)
            os.utime(src)
            return out, words
        except (OSError, ValueError):
            return None

    def _phrase_put(self, key, path, words, keep=120):
        import glob
        import json
        import shutil
        if not key:
            return
        try:
            d = os.path.join(os.path.dirname(self.tmp), "phrases")
            os.makedirs(d, exist_ok=True)
            json.dump(words, open(os.path.join(d, f"{key}.json"), "w"))
            shutil.copyfile(path, os.path.join(d, f"{key}.part"))
            os.replace(os.path.join(d, f"{key}.part"), os.path.join(d, f"{key}.wav"))
            for old in sorted(glob.glob(os.path.join(d, "*.wav")), key=os.path.getmtime, reverse=True)[keep:]:
                for f in (old, old[:-4] + ".json"):
                    if os.path.exists(f):
                        os.remove(f)
        except (OSError, ValueError) as e:
            print("phrase cache:", repr(e)[:80], flush=True)

    def _retry_neural(self):
        self.neural_ok = True

    def _pump(self):
        """Start the next sentence when the current one has finished (called from the UI clock)."""
        if self.player is not None and self.player.isPlaying():
            return
        sink = self.sink if (self.sink is not None and self.sink.running) else None
        if sink is not None and sink.playing():
            return                      # live mode: one sentence at a time keeps barge-in instant
        with self._lock:
            while self.queue and self.queue[0][0] != self.gen:
                self.queue.pop(0)
            nxt = self.queue.pop(0) if self.queue else None
        if not nxt:
            if self.player is not None and not self.player.isPlaying():
                self.player = None
            return
        self._ack_on = len(nxt) > 3 and nxt[3] == "ack"
        if self._ack_on:
            TIMING.setdefault("first", time.time())
        else:
            self.answer_at = time.time()
        if not self._ack_on and TIMING.get("say"):
            TIMING.setdefault("first", time.time())
            timing_line()
        if sink is not None and sink.play(nxt[1]):
            st0 = sink.last_start
            self._words_start(nxt, lambda: sink.position(st0))
            try:
                os.remove(nxt[1])
            except OSError:
                pass
            return
        from AVFoundation import AVAudioPlayer
        from Foundation import NSURL
        pl, err = AVAudioPlayer.alloc().initWithContentsOfURL_error_(NSURL.fileURLWithPath_(nxt[1]), None)
        if pl is None:
            return
        pl.setMeteringEnabled_(True)
        pl.prepareToPlay()
        ok = pl.play()
        self._words_start(nxt, lambda: pl.currentTime() if pl.isPlaying() else None)
        if not getattr(self, "_said_once", False):
            self._said_once = True
            print(time.strftime("%H:%M:%S"), "voice: neural playback", "ok" if ok else "FAILED", flush=True)
        self.player = pl
        try:
            os.remove(nxt[1])
        except OSError:
            pass

    def _words_start(self, item, clock):
        """A sentence started playing: remember its word timings and the audio clock that times them."""
        self.cur_words = list(item[2]) if len(item) > 2 and item[2] else []
        self.cur_clock = clock

    def current_word(self):
        """(index, start, end, word, age) of the word coming out of the speakers right now, else None.

        Timed by the audio player's own clock, not the wall clock, so a slow start or a gap between sentences
        never shows words that are not being heard. Nothing is returned while no audio is playing."""
        if self.synth.isSpeaking():                  # Mac voice: the synthesizer tells us each word as it says it
            w = getattr(self, "mac_word", None)
            if w:
                return (0, 0.0, 0.0, w[0], time.time() - w[1])
            return None
        ws = getattr(self, "cur_words", None)
        clock = getattr(self, "cur_clock", None)
        if not ws or clock is None:
            return None
        try:
            t = clock()
        except Exception:  # noqa: BLE001
            return None
        if t is None or t < ws[0][0] - 0.02:
            return None
        cur = None
        for i, (st, en, w) in enumerate(ws):
            if st <= t + 0.02:
                cur = (i, st, en, w)
            else:
                break
        if cur is None:
            return None
        i, st, en, w = cur
        nxt = ws[i + 1][0] if i + 1 < len(ws) else en + 0.25
        hold = nxt if nxt - en < 0.6 else en + 0.25   # short gaps keep the word; a real pause clears it
        if t > hold:
            return None
        if os.getenv("FRIDAY_CAPDBG") and getattr(self, "_dbg_last", None) != (id(ws), i):
            self._dbg_last = (id(ws), i)
            print(f"caption: {w!r} audio_t={t:.2f} word_st={st:.2f}", flush=True)
        return (i, st, en, w, t - st)

    def _on_mac_word(self, word):
        self.mac_word = (word, time.time())

    def _mac_say(self, text, lang):
        if self.muted:
            return
        dev = bool(re.search(r"[\u0900-\u097F]", text))
        v = self.mac["hi"] if dev else self.mac["en"]
        if v:
            self.synth.setVoice_(v)
        self.synth.setRate_(self.rate)
        self.mac_word = None
        self.synth.startSpeakingString_(text)
