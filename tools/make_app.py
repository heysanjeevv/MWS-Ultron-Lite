"""Builds FRIDAY.app (a small launcher with FRIDAY's icon) on the Desktop, or at the path given.

The launcher runs start.sh and stays alive while FRIDAY runs, so macOS asks for Microphone and Screen Recording
permission in FRIDAY's name."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def render_icon(png_path: str, size: int = 1024):
    from AppKit import NSBitmapImageRep, NSGraphicsContext, NSBezierPath, NSMakeRect, NSPNGFileType, NSGradient
    from friday.ui import Orb, C, BG
    rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, size, size, 8, 4, True, False, "NSDeviceRGBColorSpace", 0, 0)
    ctx = NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.setCurrentContext_(ctx)
    from AppKit import NSAffineTransform
    tr = NSAffineTransform.transform()          # FRIDAY is drawn for a flipped view: flip to match
    tr.translateXBy_yBy_(0, size)
    tr.scaleXBy_yBy_(1, -1)
    tr.concat()
    m = size * 0.1
    tile = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(m, m, size - 2 * m, size - 2 * m),
                                                                   size * 0.2, size * 0.2)
    g = NSGradient.alloc().initWithColors_([C((0.09, 0.10, 0.14)), C(BG)])
    g.drawInBezierPath_angle_(tile, -90)
    o = Orb()
    o.state = "speaking"
    o.level = 0.35
    o.energy = 0.5
    o.t0 -= 3.3
    o.spin = 2.0
    o.draw(size / 2, size / 2, size * 0.34, 1.0)
    NSGraphicsContext.restoreGraphicsState()
    rep.representationUsingType_properties_(NSPNGFileType, None).writeToFile_atomically_(png_path, True)


def build(dest: Path):
    app = dest / "FRIDAY.app"
    macos = app / "Contents/MacOS"
    res = app / "Contents/Resources"
    macos.mkdir(parents=True, exist_ok=True)
    res.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        png = os.path.join(td, "icon.png")
        render_icon(png)
        iconset = os.path.join(td, "FRIDAY.iconset")
        os.makedirs(iconset)
        for s in (16, 32, 64, 128, 256, 512):
            for scale in (1, 2):
                px_ = s * scale
                name = f"icon_{s}x{s}{'@2x' if scale == 2 else ''}.png"
                subprocess.run(["sips", "-z", str(px_), str(px_), png, "--out", os.path.join(iconset, name)],
                               check=True, capture_output=True)
        subprocess.run(["iconutil", "-c", "icns", iconset, "-o", str(res / "FRIDAY.icns")], check=True)
    (app / "Contents/Info.plist").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>FRIDAY</string>
<key>CFBundleDisplayName</key><string>FRIDAY</string>
<key>CFBundleIdentifier</key><string>local.friday.assistant</string>
<key>CFBundleExecutable</key><string>run</string>
<key>CFBundleIconFile</key><string>FRIDAY</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSUIElement</key><true/>
<key>LSArchitecturePriority</key><array><string>arm64</string></array>
<key>NSMicrophoneUsageDescription</key><string>FRIDAY listens when you press Option-Space or tap her, to hear your market question. Audio is transcribed on this Mac.</string>
</dict></plist>
""")
    run = macos / "run"
    run.write_text(f"""#!/bin/zsh
# FRIDAY launcher: stops a running copy, then runs FRIDAY from {ROOT} (stays alive while FRIDAY runs).
LOG="$HOME/Library/Application Support/Friday/app.log"
mkdir -p "$(dirname "$LOG")"
pkill -if -- "[p]ython -m friday" 2>/dev/null
sleep 0.5
cd "{ROOT}" || exit 1
exec /bin/zsh ./start.sh >> "$LOG" 2>&1
""")
    run.chmod(0o755)
    subprocess.run(["touch", str(app)])
    print("built", app)


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Desktop")
