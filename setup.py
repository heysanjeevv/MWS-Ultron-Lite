"""Builds ULTRON.app (alias mode: the app runs friday_app.py from this folder), with a real app binary so macOS
asks for Microphone, Screen Recording and Accessibility permission in ULTRON's name.

    .venv/bin/python setup.py py2app -A
"""
import os

from setuptools import setup

LITE = os.getenv("ULTRON_LITE") == "1"      # ULTRON_LITE=1 ... py2app -A --dist-dir dist-lite  builds ULTRON Lite.app
NAME = "ULTRON Lite" if LITE else "ULTRON"

setup(
    app=["ultron_lite_app.py" if LITE else "friday_app.py"],
    name=NAME,
    options={
        "py2app": {
            "iconfile": "assets/LITE.icns" if LITE else "assets/FRIDAY.icns",
            "plist": {
                "CFBundleName": NAME,
                "CFBundleDisplayName": NAME,
                "CFBundleIdentifier": "local.ultron.lite" if LITE else "local.friday.assistant",
                "CFBundleShortVersionString": "1.0",
                "LSUIElement": True,
                "LSArchitecturePriority": ["arm64"],
                "LSEnvironment": {"PYTHONIOENCODING": "utf-8", "LANG": "en_US.UTF-8",
                                  "HF_HUB_DISABLE_PROGRESS_BARS": "1", "TQDM_DISABLE": "1"},
                "NSMicrophoneUsageDescription": NAME + " listens when you tap Option or tap the orb, to hear your market question. Audio is transcribed on this Mac.",
            },
        }
    },
)
