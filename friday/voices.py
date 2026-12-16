"""Voice library (owner, 10 Dec): 20 male voices (the assistant is ULTRON) and 20 female voices (it is FRIDAY).

Every voice speaks Hindi with a Hindi accent: the male ones are built on Microsoft's Hindi neural voice Madhur, the
female ones on Swara, for Hindi and English alike. Each voice is a recipe on top of that base:
  pitch    the neural voice's own pitch shift (Hz)
  rate     speaking speed (% over normal)
  fx       voicefx colour: main_cents (deeper / higher), sub layer (octave-down "machine" undertone),
           metal (short robotic echoes), ring (ring-modulated synthetic edge), bass / air shelves, reverb (room)
None for fx means the plain neural voice.
Pick one in the panel (menu › voice icon); the choice is saved ("voice_id") and used for every sentence."""
from __future__ import annotations

M_HI, F_HI = "hi-IN-MadhurNeural", "hi-IN-SwaraNeural"


def _m(vid, name, desc, pitch, rate, **fx):
    return {"id": vid, "name": name, "desc": desc, "gender": "m", "voice": M_HI, "pitch": pitch, "rate": rate,
            "fx": fx or None}


def _f(vid, name, desc, pitch, rate, **fx):
    return {"id": vid, "name": name, "desc": desc, "gender": "f", "voice": F_HI, "pitch": pitch, "rate": rate,
            "fx": fx or None}


MALE = [
    _m("m_prime", "Ultron Prime", "Deep, calm, a faint machine undertone",
       -8, 20, main_cents=-250, sub_gain=0.30, metal=0.16, bass_db=5, reverb=9),
    _m("m_abyss", "Abyss", "Very deep and slow, huge chest",
       -14, 12, main_cents=-450, sub_gain=0.42, metal=0.10, bass_db=7, reverb=12),
    _m("m_titan", "Titan", "Heavy and booming, big hall",
       -10, 16, main_cents=-350, sub_gain=0.38, metal=0.08, bass_db=7, reverb=20),
    _m("m_monolith", "Monolith", "Flat, cold, metallic",
       -10, 18, main_cents=-300, sub_gain=0.25, metal=0.32, bass_db=4, reverb=6),
    _m("m_sentinel", "Sentinel", "Robotic edge, synthetic ring",
       -8, 20, main_cents=-200, sub_gain=0.20, metal=0.20, ring=0.22, ring_hz=48, reverb=6),
    _m("m_overlord", "Overlord", "Commanding, very low, slow",
       -16, 8, main_cents=-500, sub_gain=0.45, metal=0.14, bass_db=8, reverb=14),
    _m("m_leviathan", "Leviathan", "Cavernous, dark echo",
       -12, 14, main_cents=-420, sub_gain=0.40, metal=0.06, bass_db=6, air_db=-6, reverb=24),
    _m("m_obsidian", "Obsidian", "Smooth and dark, close mic",
       -10, 20, main_cents=-300, sub_gain=0.22, metal=0.0, bass_db=6, air_db=-4, reverb=3),
    _m("m_warlord", "Warlord", "Gritty, aggressive, low",
       -12, 18, main_cents=-380, sub_gain=0.35, metal=0.28, ring=0.10, ring_hz=33, bass_db=6, reverb=8),
    _m("m_colossus", "Colossus", "Giant, octave-heavy",
       -14, 14, main_cents=-400, sub_gain=0.55, metal=0.10, bass_db=8, reverb=16),
    _m("m_phantom", "Phantom", "Whispery machine, wide room",
       -6, 18, main_cents=-180, sub_gain=0.18, metal=0.22, air_db=1, reverb=26),
    _m("m_reactor", "Reactor", "Humming core, strong ring",
       -8, 20, main_cents=-260, sub_gain=0.28, metal=0.18, ring=0.30, ring_hz=60, reverb=8),
    _m("m_specter", "Specter", "Hollow and eerie",
       -6, 16, main_cents=-220, sub_gain=0.15, metal=0.38, air_db=-2, reverb=18),
    _m("m_nexus", "Nexus", "Clean AI, light depth",
       -4, 22, main_cents=-120, sub_gain=0.12, metal=0.10, bass_db=3, reverb=5),
    _m("m_juggernaut", "Juggernaut", "Thick, unstoppable, loud",
       -14, 16, main_cents=-420, sub_gain=0.48, metal=0.20, bass_db=9, reverb=10, gain=1.3),
    _m("m_eclipse", "Eclipse", "Dark, smooth, deep space",
       -12, 16, main_cents=-360, sub_gain=0.32, metal=0.05, air_db=-5, reverb=22),
    _m("m_forge", "Forge", "Metallic clang, heavy",
       -10, 18, main_cents=-320, sub_gain=0.30, metal=0.40, ring=0.08, ring_hz=40, bass_db=5, reverb=10),
    _m("m_void", "Void", "Lowest of all, slow and grand",
       -20, 6, main_cents=-600, sub_gain=0.50, metal=0.12, bass_db=9, air_db=-5, reverb=18),
    _m("m_command", "Commander", "Natural deep male, no effects",
       -12, 18, main_cents=-200, sub_gain=0.0, metal=0.0, bass_db=5, reverb=2),
    _m("m_plain", "Madhur Natural", "The plain Hindi male voice",
       0, 18),
]

FEMALE = [
    _f("f_classic", "Friday Classic", "The plain Hindi female voice", 0, 18),
    _f("f_warm", "Warm", "Softer and a little lower", -4, 14, main_cents=-80, bass_db=3, reverb=4),
    _f("f_aurora", "Aurora", "Bright, airy, light room", 2, 18, main_cents=60, air_db=2, reverb=10),
    _f("f_nova", "Nova", "Clean AI shimmer", 0, 20, main_cents=0, metal=0.10, reverb=6),
    _f("f_athena", "Athena", "Calm, low and confident", -6, 14, main_cents=-150, bass_db=4, reverb=6),
    _f("f_echo", "Echo", "Wide hall, dreamy", 0, 16, main_cents=0, reverb=24),
    _f("f_siren", "Siren", "Smooth, a touch deeper, dark", -4, 16, main_cents=-120, air_db=-3, reverb=12),
    _f("f_cipher", "Cipher", "Robotic ring, synthetic", 0, 20, main_cents=-40, metal=0.18, ring=0.18, ring_hz=55, reverb=5),
    _f("f_halo", "Halo", "Soft and close", -2, 14, main_cents=-40, air_db=-1, reverb=2),
    _f("f_vega", "Vega", "Quick and crisp", 2, 26, main_cents=40, air_db=2, reverb=3),
    _f("f_luna", "Luna", "Slow, gentle, deep room", -4, 8, main_cents=-100, reverb=18),
    _f("f_iris", "Iris", "Metallic AI, light", 0, 20, main_cents=0, metal=0.26, reverb=8),
    _f("f_orion", "Orion", "Low and husky", -8, 14, main_cents=-220, bass_db=5, air_db=-3, reverb=6),
    _f("f_seraph", "Seraph", "Bright with a long tail", 4, 16, main_cents=80, air_db=3, reverb=20),
    _f("f_quantum", "Quantum", "Futuristic, ring + echo", 0, 20, main_cents=-60, metal=0.14, ring=0.12, ring_hz=70, reverb=12),
    _f("f_raven", "Raven", "Dark and mysterious", -6, 12, main_cents=-180, metal=0.08, air_db=-4, reverb=16),
    _f("f_pulse", "Pulse", "Energetic and fast", 2, 30, main_cents=20, reverb=4),
    _f("f_velvet", "Velvet", "Rich and smooth", -4, 14, main_cents=-100, bass_db=4, air_db=-2, reverb=8),
    _f("f_stellar", "Stellar", "Space-station announcer", 0, 16, main_cents=-40, metal=0.12, reverb=22),
    _f("f_jarvis", "Assistant", "Neutral, even, no effects", -2, 20, main_cents=-30, reverb=2),
]

ALL = MALE + FEMALE
BY_ID = {v["id"]: v for v in ALL}
DEFAULT = "m_prime"
SAMPLE = {"m": ("Ji boss, main Ultron hoon. Market par meri nazar hai.", "Hello boss, I am Ultron. I'm watching the market."),
          "f": ("Ji boss, main Friday hoon. Market par meri nazar hai.", "Hello boss, I'm Friday. I'm watching the market.")}


def demo_text(v: dict, hindi: bool) -> str:
    """The line a voice says when you click it: its own name, then who it is."""
    who = "Ultron" if v["gender"] == "m" else "Friday"
    if hindi:
        return f"Ji boss, yeh {v['name']} awaaz hai. Main {who} hoon, aur market par meri poori nazar hai."
    return f"Hello boss, this is the {v['name']} voice. I am {who}, and I am watching the market for you."


def get(vid) -> dict:
    return BY_ID.get(vid or "") or BY_ID[DEFAULT]


def current(settings: dict) -> dict:
    return get(settings.get("voice_id"))
