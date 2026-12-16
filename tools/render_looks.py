"""Renders all ten looks into one PNG (for checking the designs): python tools/render_looks.py out.png [state]"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from AppKit import NSBitmapImageRep, NSGraphicsContext, NSAffineTransform, NSPNGFileType, NSBezierPath, NSMakeRect
from friday.ui import Orb, C, BG
from friday.looks import LOOKS

W, H, cell = 1500, 640, 300
rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
    None, W, H, 8, 4, True, False, "NSDeviceRGBColorSpace", 0, 0)
ctx = NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep)
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.setCurrentContext_(ctx)
tr = NSAffineTransform.transform(); tr.translateXBy_yBy_(0, H); tr.scaleXBy_yBy_(1, -1); tr.concat()
C(BG).set(); NSBezierPath.fillRect_(NSMakeRect(0, 0, W, H))
state = sys.argv[2] if len(sys.argv) > 2 else "speaking"
for i, (k, n) in enumerate(LOOKS):
    o = Orb(); o.state = state; o.level = 0.45 if state != "idle" else 0; o.energy = {"idle": 0, "thinking": 1}.get(state, 0.6)
    o.t0 -= 2.7; o.spin = 1.7; o.mood = "up"
    o.draw(cell * (i % 5) + cell / 2, 320 * (i // 5) + 150, 95, 1.0, style=k)
NSGraphicsContext.restoreGraphicsState()
rep.representationUsingType_properties_(NSPNGFileType, None).writeToFile_atomically_(sys.argv[1], True)
