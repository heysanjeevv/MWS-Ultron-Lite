"""ULTRON."""
import locale as _locale

# Opened from Finder, the app starts with the plain "C" locale, where Python reads and writes files and other programs' output
# as ASCII: the first ₹, • or Hindi letter then stopped an answer half-way (16 Dec). UTF-8 everywhere, however it is started.
for _n in ("en_US.UTF-8", "C.UTF-8", "UTF-8"):
    try:
        _locale.setlocale(_locale.LC_CTYPE, _n)
        break
    except _locale.Error:
        pass

# The log was opened before this point, still as ASCII: printing a ₹ must never stop the app.
import sys as _sys

for _f in (_sys.stdout, _sys.stderr):
    try:
        _f.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError, OSError):
        pass
