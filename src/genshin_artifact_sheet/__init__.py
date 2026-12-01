"""Genshin Impact artifact contact sheet builder.

Turns a screen recording of the in-game artifact inventory (or any list of
scrolling panels) into a folder of clean PNG sheets, one artifact panel per
cell, numbered so a human or an AI can refer to them.

No OCR is involved: the panel is located geometrically, held frames are found
by motion, and duplicates are removed with a perceptual fingerprint.
"""

__version__ = "0.2.0"
