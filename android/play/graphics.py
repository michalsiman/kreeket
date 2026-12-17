#!/usr/bin/env python3
# KREEKET pro Android – grafika pro Google Play (fastlane/metadata/android/*/images)
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
"""Ikona 512×512, úvodní obrázek 1024×500 a snímky telefonu (oříznuté na
poměr nejvýš 2:1, jak chce Play) ze snímků test_android.py.

Použití: python3 android/play/graphics.py [složka_se_snímky_z_test_android]
"""
import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
META = os.path.join(os.path.dirname(HERE), "fastlane", "metadata", "android")
FONT = "/usr/share/fonts/truetype/noto/NotoSans-%s.ttf"
TAG = {"cs-CZ": "Programování ručních radiostanic\nkabelem i přes Bluetooth",
       "en-US": "Program handheld radios\nby USB cable or Bluetooth"}
SHOTS = ["a02-mem.png", "a03-radio.png", "a04-blocks.png", "a06-rw.png", "a08-upd-dlg.png"]


def feature(text: str) -> Image.Image:
    im = Image.new("RGB", (1024, 500), "#141917")
    d = ImageDraw.Draw(im)
    for y in range(500):                         # jemný přechod do barvy motivu
        d.line([(0, y), (1024, y)], fill=(20 + y // 40, 25 + y // 18, 23 + y // 22))
    icon = Image.open(os.path.join(ROOT, "chirp", "okui", "assets", "icon_512.png")).convert("RGBA")
    icon = icon.resize((280, 280), Image.LANCZOS)
    im.paste(icon, (60, 110), icon)
    d.text((385, 130), "KREEKET", font=ImageFont.truetype(FONT % "Bold", 96), fill="#2FD4BF")
    d.multiline_text((389, 270), text, font=ImageFont.truetype(FONT % "Regular", 34), fill="#E6EDEA", spacing=10)
    return im


def phone(src: str) -> Image.Image:
    im = Image.open(src).convert("RGB")
    w, h = im.size
    if h > 2 * w:                                # Play: delší strana nejvýš 2× kratší
        im = im.crop((0, 0, w, 2 * w))
    return im


def main() -> None:
    shots = sys.argv[1] if len(sys.argv) > 1 else None
    for loc, text in TAG.items():
        img = os.path.join(META, loc, "images")
        os.makedirs(img, exist_ok=True)
        shutil.copy(os.path.join(ROOT, "chirp", "okui", "assets", "icon_512.png"), os.path.join(img, "icon.png"))
        feature(text).save(os.path.join(img, "featureGraphic.png"))
        if shots:
            out = os.path.join(img, "phoneScreenshots")
            os.makedirs(out, exist_ok=True)
            for i, name in enumerate(n for n in SHOTS if os.path.exists(os.path.join(shots, n))):
                phone(os.path.join(shots, name)).save(os.path.join(out, f"{i + 1}.png"))
        print(loc, "→", img)


if __name__ == "__main__":
    main()
