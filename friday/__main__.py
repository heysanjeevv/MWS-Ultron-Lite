"""ULTRON: a market assistant in your Mac's notch.

    python -m friday             start the notch app (⌥Space to talk)
    python -m friday ask "..."   ask from the terminal (same brain, no UI)
"""
import sys


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["ask"]:
        from .brain import Brain
        from .settings import DATA_DIR
        from .chartread import ChartReader
        from .llm import LLM
        from .settings import load
        cr = ChartReader(DATA_DIR)
        b = Brain(DATA_DIR, chart_reader=cr.read, llm=LLM(load()), screen_reader=cr.screen_text)
        r = b.ask(" ".join(argv[1:]))
        print(r.text)
        return
    _crash_guard()
    from .ui import run
    run()


def _crash_guard():
    """Every uncaught error in a worker thread is logged (with where it happened) instead of vanishing."""
    import threading
    import traceback

    def hook(a):
        print(f"thread {getattr(a.thread, 'name', '?')} crashed:",
              "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback, limit=6)), flush=True)
    threading.excepthook = hook


if __name__ == "__main__":
    main()
