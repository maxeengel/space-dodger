#!/usr/bin/env python3
"""Compose App Store images from raw simulator captures. Usage: make_screenshots.py RAW_DIR OUT_DIR"""
import sys, os, random
from PIL import Image, ImageDraw, ImageFont, ImageFilter
raw, out = sys.argv[1:3]
SHOTS = [  # scene, accent, Norwegian, English
 ("play",  (45,212,191), "Samle soler. Unngå asteroider.", "Collect suns. Dodge asteroids."),
 ("power", (244,114,182), "Skjold, pistol og magnet", "Shield, gun and magnet"),
 ("ufo",   (59,130,246), "Se opp for romvesenene!", "Watch out for the aliens!"),
 ("shop",  (251,191,36), "Lås opp nye rakettfarger", "Unlock new rocket colours"),
 ("menu",  (167,139,250), "Klarer du å slå rekorden?", "Can you beat the high score?"),
]
DEV = {"iphone": ((2868,1320), 215, 104, 70), "ipad": ((2752,2064), 310, 132, 48)}
for dev,(size,top,fs,rad) in DEV.items():
    W,H = size
    font = ImageFont.truetype("/System/Library/Fonts/SFNSRounded.ttf", fs)
    font.set_variation_by_axes([800 if a["name"] in (b"Weight","Weight") else a["default"] for a in font.get_variation_axes()])
    for n,(sc,acc,no,en) in enumerate(SHOTS,1):
        # background: dark gradient, accent glow, stars
        bg = Image.new("RGB",(1,H)); d0=(12,16,40)
        for y in range(H):
            t=y/H; bg.putpixel((0,y), tuple(int(d*(1-t*.5)+a*(.10+.28*t)) for d,a in zip(d0,acc)))
        bg = bg.resize(size)
        random.seed(n); d=ImageDraw.Draw(bg)
        for _ in range(130):
            x,y,r=random.randrange(W),random.randrange(H),random.choice((2,2,3,4)); d.ellipse((x,y,x+r,y+r),fill=(205,215,235))
        for loc,cap in (("no",no),("en-GB",en)):
            im = bg.copy()
            s = Image.open(f"{raw}/{dev}-{loc[:2]}-{sc}.png").convert("RGB")
            if dev=="iphone":  # hide the simulator's camera cutout so all images match
                ImageDraw.Draw(s).rectangle((30,450,160,870), fill=s.getpixel((20,440)))
            h = H-top-60; w = round(h*W/H); s = s.resize((w,h), Image.LANCZOS)
            x,y = (W-w)//2, top
            m = Image.new("L",(w,h),0); ImageDraw.Draw(m).rounded_rectangle((0,0,w-1,h-1),rad,fill=255)
            sh = Image.new("L",size,0); ImageDraw.Draw(sh).rounded_rectangle((x-14,y-14,x+w+14,y+h+14),rad+14,fill=170)
            im.paste(acc, mask=sh.filter(ImageFilter.GaussianBlur(45)).point(lambda v:v//2))
            ImageDraw.Draw(im).rounded_rectangle((x-10,y-10,x+w+9,y+h+9),rad+10,fill=(30,36,56))
            im.paste(s,(x,y),m)
            dr = ImageDraw.Draw(im); assert dr.textlength(cap,font=font) < W-200
            dr.text((W//2,top//2),cap,font=font,fill="white",anchor="mm")
            p=f"{out}/{loc}/{dev}"; os.makedirs(p,exist_ok=True); im.save(f"{p}/{n:02d}-{sc}.png",optimize=False)
