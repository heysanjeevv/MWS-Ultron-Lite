"""Live conversation mode: ULTRON keeps listening, answers when you stop talking, and stops talking the moment
you start (barge-in).

How it works
- One AVAudioEngine with Apple's voice processing (the echo cancellation FaceTime uses). ULTRON's own voice is
  played THROUGH this engine, so the canceller knows what to subtract and her voice doesn't trigger the mic.
- A small voice-activity detector on the cleaned mic signal: speech starts above an adaptive noise floor, ends
  after ~0.75 s of quiet. Each utterance is transcribed locally (mlx-whisper, via the Listener's model).
- While she is speaking, the bar for "you started talking" is higher and must hold for 0.3 s, so leftover echo
  blips don't cut her off. Transcripts that just repeat what she was saying are dropped as echo.
Nothing leaves the Mac for listening; the mic is on only while live mode is on (macOS shows the orange dot)."""
from __future__ import annotations

import queue
import re
import threading
import time
from typing import Callable, Optional

import numpy as np

SR = 16000
FRAME_S = 0.1
DEBUG = bool(__import__('os').getenv('FRIDAY_LIVE_DEBUG'))


# whisper's favourite inventions on noise / breath
_HALLUCINATIONS = {"nice day", "have a nice day", "thank you", "thanks", "thank you very much", "bye", "bye bye",
                   "you", "okay", "ok", "hmm", "uh", "um", "so", "subscribe", "please subscribe", "thanks for watching",
                   "i'm sorry", "oh", "ah", "yeah", "the end"}


class Live:
    def __init__(self, transcribe: Callable[[np.ndarray], str], on_text: Callable[[str], None],
                 on_barge: Callable[[], None], on_level: Callable[[float], None], on_state: Callable[[str], None]):
        self.transcribe = transcribe
        self.on_text, self.on_barge, self.on_level, self.on_state = on_text, on_barge, on_level, on_state
        self.running = False
        self.eng = None
        self.player = None
        self.pfmt = None
        self.q: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._pend = 0                       # buffers scheduled and not finished
        self._sched_end = 0                  # player sample where the last scheduled buffer ends (for subtitles)
        self.last_start = None               # player sample where the most recently queued sentence starts
        self._play_lock = threading.Lock()
        self._cur = None                     # (samples, start time, sample rate) of what is playing, for amp()
        self._queue_samples: list = []
        self.ext_speaking: Callable[[], bool] = lambda: False   # Mac-voice fallback (not echo-cancelled)
        self.last_heard = time.time()
        self.said_recent = ""                # what she said lately, to drop echo transcripts
        self.paused = False                  # e.g. while the answer is being worked out
        self.error = ""
        self.begin = self.collect = None     # Listener.begin / finish: understand the question during the closing pause

    # ------------------------------------------------------------------ engine
    def start(self) -> bool:
        if self.running:
            return True
        try:
            import AVFoundation as AV
            eng = AV.AVAudioEngine.alloc().init()
            mm = eng.mainMixerNode()          # must exist before voice processing is switched on
            inp = eng.inputNode()
            ok, err = inp.setVoiceProcessingEnabled_error_(True, None)
            self.vp = bool(ok)
            if not ok:
                print("live: voice processing unavailable:", err, flush=True)
            try:                               # don't squash the user's music/videos while live
                inp.setVoiceProcessingOtherAudioDuckingConfiguration_((False, 10))
            except Exception:
                pass
            pl = AV.AVAudioPlayerNode.alloc().init()
            eng.attachNode_(pl)
            self.pfmt = AV.AVAudioFormat.alloc().initStandardFormatWithSampleRate_channels_(24000, 1)
            eng.connect_to_format_(pl, mm, self.pfmt)
            fmt = inp.outputFormatForBus_(0)
            self.in_sr = float(fmt.sampleRate())

            def tap(buf, when):
                try:
                    n = buf.frameLength()
                    a = np.array(np.frombuffer(buf.floatChannelData()[0].as_buffer(n), dtype=np.float32), copy=True)
                    self.q.put(a)
                except Exception as e:  # noqa: BLE001
                    if not getattr(self, "_tap_err", False):
                        self._tap_err = True
                        print("live: tap error:", repr(e), flush=True)
            self._tap = tap                    # keep the block alive
            inp.installTapOnBus_bufferSize_format_block_(0, int(self.in_sr * FRAME_S), fmt, tap)
            eng.prepare()
            ok, err = eng.startAndReturnError_(None)
            if not ok:
                self.error = str(err)[:120]
                print("live: engine failed:", err, flush=True)
                return False
            pl.play()
            self.eng, self.player, self.inp = eng, pl, inp
        except Exception as e:  # noqa: BLE001
            self.error = repr(e)[:120]
            print("live: start failed:", repr(e), flush=True)
            return False
        self.running = True
        self._stop.clear()
        self.last_heard = time.time()
        threading.Thread(target=self._vad, daemon=True).start()
        print(f"live: on (echo cancellation {'on' if self.vp else 'OFF'}, mic {self.in_sr:.0f} Hz)", flush=True)
        return True

    def stop(self):
        if not self.running:
            return
        self.running = False
        self._stop.set()
        try:
            self.stop_playback()
            self.inp.removeTapOnBus_(0)
            self.eng.stop()
        except Exception:
            pass
        self.eng = self.player = None
        self.on_level(0.0)
        print("live: off", flush=True)

    # ------------------------------------------------------------------ playback (her voice, echo-cancelled)
    def play(self, path: str) -> bool:
        """Queue one sentence (an mp3 from the speaker). Returns False if it can't go through the engine."""
        if not self.running or self.player is None:
            return False
        try:
            import AVFoundation as AV
            from Foundation import NSURL
            f, err = AV.AVAudioFile.alloc().initForReading_error_(NSURL.fileURLWithPath_(path), None)
            if f is None:
                return False
            ff = f.processingFormat()
            src = AV.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_(ff, f.length())
            f.readIntoBuffer_error_(src, None)
            x = np.frombuffer(src.floatChannelData()[0].as_buffer(src.frameLength()), dtype=np.float32).copy()
            if ff.sampleRate() != 24000:
                n = int(len(x) * 24000 / ff.sampleRate())
                x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
            buf = AV.AVAudioPCMBuffer.alloc().initWithPCMFormat_frameCapacity_(self.pfmt, len(x))
            buf.setFrameLength_(len(x))
            dst = buf.floatChannelData()[0].as_buffer(len(x))
            np.frombuffer(dst, dtype=np.float32)[:] = x
            with self._play_lock:
                self._pend += 1
                self._queue_samples.append(x)
                if self._cur is None:
                    self._cur = (self._queue_samples.pop(0), time.time())

            def done():
                with self._play_lock:
                    self._pend = max(0, self._pend - 1)
                    self._cur = (self._queue_samples.pop(0), time.time()) if self._queue_samples else None
            was = self.player.isPlaying()
            now_s = self._sample_now() if was else 0
            start = max(self._sched_end if was else 0, now_s)
            self._sched_end = start + len(x)
            self.last_start = start
            self.player.scheduleBuffer_completionHandler_(buf, done)
            if not was:
                self.player.play()
            return True
        except Exception as e:  # noqa: BLE001
            print("live: play failed:", repr(e), flush=True)
            return False

    def playing(self) -> bool:
        return self._pend > 0

    def _sample_now(self) -> int:
        """The player's own clock (samples since it last started), i.e. what the speakers are playing now."""
        try:
            nt = self.player.lastRenderTime()
            pt = self.player.playerTimeForNodeTime_(nt) if nt is not None else None
            return int(pt.sampleTime()) if pt is not None else 0
        except Exception:  # noqa: BLE001
            return 0

    def position(self, start) -> float | None:
        """Seconds into the sentence that was queued at sample `start` (negative = not started yet)."""
        if self.player is None or start is None or not self.player.isPlaying():
            return None
        return (self._sample_now() - start) / 24000.0

    def amp(self) -> float:
        c = self._cur
        if not c:
            return 0.0
        x, t0 = c
        i = int((time.time() - t0) * 24000)
        if i >= len(x):
            return 0.0
        w = x[max(0, i - 1200): i + 1200]
        rms = float(np.sqrt(np.mean(w * w))) if len(w) else 0.0
        return max(0.0, min(1.0, rms * 6))

    def stop_playback(self):
        with self._play_lock:
            self._pend = 0
            self._queue_samples.clear()
            self._cur = None
            self._sched_end = 0
        try:
            if self.player is not None:
                self.player.stop()
                self.player.play()           # stays armed for the next sentence
        except Exception:
            pass

    # ------------------------------------------------------------------ listening
    def _to16k(self, a: np.ndarray) -> np.ndarray:
        if self.in_sr == SR:
            return a
        k = self.in_sr / SR
        if abs(k - round(k)) < 1e-6:
            k = int(round(k))
            n = len(a) // k * k
            return a[:n].reshape(-1, k).mean(axis=1)
        n = int(len(a) / k)
        return np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)

    def _vad(self):
        try:
            self._vad_loop()
        except Exception:
            import traceback
            print("live: listener crashed:", traceback.format_exc(limit=4), flush=True)

    def _vad_loop(self):
        noise = 0.004
        residual = 0.004                      # echo left over while she talks
        pre: list = []                        # 0.3 s before speech starts
        cur: list = []
        in_speech = False
        voiced = 0
        loud_run = 0
        last_voice = 0.0
        started_at = 0.0
        speaking_during = False
        spec = None
        dbg, dbg_t = [], [time.time()]
        while not self._stop.is_set():
            try:
                a = self.q.get(timeout=0.3)
            except queue.Empty:
                continue
            a = self._to16k(a)
            rms = float(np.sqrt(np.mean(a * a)) + 1e-9)
            now = time.time()
            if DEBUG:
                dbg.append(rms)
                if now - dbg_t[0] > 3:
                    print(f"live: rms max {max(dbg):.4f} med {sorted(dbg)[len(dbg)//2]:.4f} noise {noise:.4f}", flush=True)
                    dbg.clear(); dbg_t[0] = now
            her = self.playing()
            ext = self.ext_speaking()
            if her and not getattr(self, "_her_since", 0):
                self._her_since = now
            elif not her:
                self._her_since = 0
            warm = her and now - self._her_since < 1.2      # echo canceller still adapting to a new sentence
            if her or ext:
                residual = 0.9 * residual + 0.1 * min(rms, 0.05)
                thr = max(0.016 if self.vp and not ext else 0.04, residual * 2.5, noise * 4)
                need = 4 if warm else 3        # 0.3-0.4 s of steady voice to cut her off
                if warm:
                    thr *= 1.6
            else:
                if not in_speech:
                    noise = (0.95 * noise + 0.05 * rms) if rms < noise * 2.5 else (0.995 * noise + 0.005 * rms)
                thr = max(0.009, noise * 3.0)
                need = 2
            self.on_level(min(1.0, rms / max(thr * 4, 0.04)) if not her else 0.0)
            if self.paused and not her:
                pre = []
                continue
            loud = rms > thr
            loud_run = loud_run + 1 if loud else 0
            if not in_speech:
                pre = (pre + [a])[-3:]
                if loud_run >= need:
                    in_speech = True
                    cur = list(pre)
                    voiced = loud_run
                    started_at = last_voice = now
                    speaking_during = her or ext
                    if her or ext:
                        self.on_barge()
                    self.on_state("hearing")
                    spec = None
                continue
            cur.append(a)
            if loud:
                voiced += 1
                last_voice = now
                if spec is not None:               # still talking
                    spec[0]["drop"] = True
                    spec = None
            elif spec is None and self.begin and voiced >= 5 and now - last_voice > 0.2:
                spec = self.begin(np.concatenate(cur))
            gap = 0.6 if voiced < 25 else 0.75
            if now - last_voice > gap or now - started_at > 25:
                in_speech = False
                pre = []
                loud_run = 0
                if voiced >= (5 if speaking_during else 4):
                    audio = np.concatenate(cur)
                    threading.Thread(target=self._finish, args=(audio, speaking_during, spec, last_voice), daemon=True).start()
                else:
                    self.on_state("live")
                cur = []

    def _finish(self, audio: np.ndarray, during_her: bool, spec=None, ended: float = 0.0):
        self.on_state("transcribing")
        try:
            rec = time.time()
            txt = self.collect(spec) if spec is not None else self.transcribe(audio)
            from .voice import TIMING
            TIMING.clear()
            TIMING.update(speech_end=ended or rec, rec_end=rec, heard=time.time())
        except Exception as e:  # noqa: BLE001
            print("live: transcribe failed:", repr(e), flush=True)
            txt = ""
        if txt and during_her and len(re.findall(r"\w+", txt)) <= 2 and not re.search(
                r"\b(ruko|stop|bas|wait|chup|hold)\b", txt.lower()):
            print("live: dropped short blip while she spoke:", txt[:40], flush=True)
            txt = ""
        if txt and txt.lower().strip(" .!?") in _HALLUCINATIONS:
            print("live: dropped likely noise transcript:", txt[:40], flush=True)
            txt = ""
        if txt and self._is_echo(txt):
            print("live: dropped echo:", txt[:60], flush=True)
            txt = ""
        if not txt:
            self.on_state("live")
            return
        self.last_heard = time.time()
        print("live: heard:", txt[:80], flush=True)
        self.on_text(txt)

    def _is_echo(self, txt: str) -> bool:
        """True if the 'speech' is just her own words leaking back."""
        said = set(re.findall(r"[a-zऀ-ॿ]+", self.said_recent.lower()))
        heard = re.findall(r"[a-zऀ-ॿ]+", txt.lower())
        if len(heard) < 2 or not said:
            return False
        hit = sum(1 for w in heard if w in said)
        return hit / len(heard) >= 0.8
