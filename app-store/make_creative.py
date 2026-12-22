#!/usr/bin/env python3
"""Draw the App Store header and search results images. Usage: make_creative.py OUT_DIR
Shapes and colours follow GameRenderer.swift. Key art stays inside Apple's art safe area.
  OUT/header.png (no text, shared by all languages)   OUT/{en-GB,no}/search.png   OUT/guides/*.jpg with --guides"""
import math, os, random, sys
from PIL import Image, ImageDraw, ImageFont
out, SS = sys.argv[1], 2  # drawn at double size, then reduced for smooth edges
NAVY, TEAL, SKY = (15,23,41), (94,235,212), (56,189,248)

def background(W, H, seed, glows):
    w, h = W//16, H//16
    im = Image.new("RGB", (w, h)); px = im.load()
    for y in range(h):
        for x in range(w):
            c = [7+8*y/h, 10+8*y/h, 28+20*y/h]
            for gx, gy, gr, col, a in glows:
                f = a*math.exp(-(((x/w-gx)*W)**2+((y/h-gy)*H)**2)/(gr*gr))
                c = [p*(1-f)+q*f for p, q in zip(c, col)]
            px[x, y] = tuple(int(v+random.random()) for v in c)
    im = im.resize((W*SS, H*SS), Image.BICUBIC); d = ImageDraw.Draw(im); rnd = random.Random(seed)
    for _ in range(W*H//16000):
        x, y, r, b = rnd.randrange(W*SS), rnd.randrange(H*SS), rnd.choice((2,3,3,4,6,8)), rnd.uniform(.35,1)
        base = im.getpixel((x, y)); d.rectangle((x, y, x+r, y+r), fill=tuple(int(p*(1-b)+240*b) for p in base))
    return im

class Pen:
    """Draws in game units around (x, y), scaled by s and turned by deg."""
    def __init__(self, im, x, y, s, deg=0):
        self.d, self.x, self.y, self.s = ImageDraw.Draw(im, "RGBA"), x*SS, y*SS, s*SS
        self.c, self.n = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    def pts(self, ps): return [(self.x+(a*self.c-b*self.n)*self.s, self.y+(a*self.n+b*self.c)*self.s) for a, b in ps]
    def poly(self, ps, fill, line=None, lw=2):
        p = self.pts(ps); self.d.polygon(p, fill=fill)
        if line:
            w = max(1, round(lw*self.s)); self.d.line(p+p[:2], fill=line, width=w, joint="curve")
    def oval(self, cx, cy, rx, ry, fill):
        self.poly([(cx+rx*math.cos(t*math.pi/60), cy+ry*math.sin(t*math.pi/60)) for t in range(120)], fill)

def quad(a, c, b): return [tuple((1-t)**2*p+2*t*(1-t)*q+t*t*r for p, q, r in zip(a, c, b)) for t in [i/24 for i in range(25)]]

def rocket(im, x, y, s, deg):
    p = Pen(im, x, y, s, deg)
    for i in range(80):  # smoke trail: thin slices that narrow and fade
        a, b = 5.5*(1-i/80), 5.5*(1-(i+1)/80)
        p.poly([(-a,26+i),(a,26+i),(b,27+i),(-b,27+i)], (251,146,60,int(110*(1-i/80)**1.3)))
    p.poly([(-7,14),(0,33),(7,14)], (249,115,22)); p.poly([(-4,14),(0,23),(4,14)], (253,224,71))
    p.poly([(-10,8),(-18,18),(-8,14)], SKY); p.poly([(10,8),(18,18),(8,14)], SKY)
    p.poly([(-9,12)]+quad((-9,-8),(-9,-18),(0,-18))+quad((0,-18),(9,-18),(9,-8))+[(9,12)], TEAL, NAVY)
    p.poly([(0,-28),(-7,-16),(7,-16)], (226,232,240), NAVY)
    p.oval(0, -4, 5, 7, SKY)

def sun(im, x, y, r, rot=0):
    for i in range(8, 0, -1): Pen(im, x, y, 1).oval(0, 0, r*(1.2+i*.16), r*(1.2+i*.16), (251,191,36,9))
    for i in range(8): Pen(im, x, y, r, rot+i*45).poly([(0,.4),(.13,1.45),(-.13,1.45)], (253,224,71))
    p = Pen(im, x, y, r); p.oval(0, 0, .9, .9, (250,191,36)); p.oval(0, 0, .32, .32, (255,255,230))

def rock(im, x, y, r, rot, verts=8):
    ps = [(math.cos(i/verts*2*math.pi)*(.75+i%3*.08), math.sin(i/verts*2*math.pi)*(.75+i%3*.08)) for i in range(verts)]
    Pen(im, x, y, r, rot).poly(ps, (71,85,105), (148,163,184), .055)

def ufo(im, x, y, s, deg=0):
    p = Pen(im, x, y, s, deg)
    p.oval(0, 5, 40, 14, (29,78,216)); p.oval(0, 0, 40, 13, (59,130,246)); p.oval(0, -8, 18, 11, (191,219,254,166))
    p.oval(0, -26, 9, 10, (134,239,172))
    for e in (-3, 3): p.oval(e, -27, 2.2, 2.2, (20,83,45))

def finish(im, size, path, safe):
    im = im.resize(size, Image.LANCZOS).convert("RGB"); os.makedirs(os.path.dirname(path), exist_ok=True); im.save(path, optimize=True)
    if "--guides" in sys.argv:
        x, y, w, h = safe; ImageDraw.Draw(im).rectangle((x, y, x+w, y+h), outline="red", width=8)
        g = f"{out}/guides"; os.makedirs(g, exist_ok=True); im.resize((1600, 1600*size[1]//size[0])).save(g+"/"+path[len(out)+1:].replace("/", "-")[:-3]+"jpg")

# Header, 21:9
W, H = 3840, 1646
im = background(W, H, 4, [(.22,.85,1100,(88,40,130),.75), (.80,.15,1000,(20,95,125),.7), (.5,.5,650,(35,60,120),.6)])
for a in [(330,330,190,20,8),(820,1180,150,50,7),(640,640,80,10,7),(1330,220,110,70,8),(2560,1390,200,15,8),(3010,330,130,40,7),(3560,1180,230,65,8),(2080,1500,75,5,7),(150,1420,170,33,7)]: rock(im, *a)
ufo(im, 3260, 760, 5.6, -8)
for i, (x, y) in enumerate([(2240,625),(2440,590),(2640,625)]): sun(im, x, y, 62, i*13)
sun(im, 1130, 420, 48, 9); sun(im, 420, 930, 56, 20); sun(im, 2960, 1230, 52, 5)
rocket(im, 1830, 800, 10.5, 66)
finish(im, (W, H), f"{out}/header.png", (1097,493,1646,661))

# Search results, 3:2
W, H = 3840, 2560
for loc, lines in {"en-GB": ("Dodge asteroids.", "Collect suns!"), "no": ("Unngå asteroider.", "Samle soler!")}.items():
    im = background(W, H, 7, [(.15,.9,1500,(88,40,130),.8), (.85,.1,1400,(20,95,125),.7), (.6,.5,900,(35,60,120),.6)])
    for a in [(420,420,300,20,8),(1250,330,150,55,7),(560,2060,260,50,7),(1480,2140,170,10,8),(2380,2180,230,35,7),(3420,1960,330,65,8),(3480,1010,150,5,7),(2130,520,120,40,8),(240,1240,140,33,7)]: rock(im, *a)
    ufo(im, 3010, 480, 8.5, -8)
    for i, (x, y) in enumerate([(2960,960),(3230,1330),(2020,1850)]): sun(im, x, y, 84, i*13)
    sun(im, 980, 1800, 84, 20); sun(im, 1690, 480, 70, 5)
    rocket(im, 2640, 1370, 12.5, 38)
    f = ImageFont.truetype("/System/Library/Fonts/SFNSRounded.ttf", 176*SS)
    f.set_variation_by_axes([800 if a["name"] in (b"Weight","Weight") else a["default"] for a in f.get_variation_axes()])
    d = ImageDraw.Draw(im)
    for i, t in enumerate(lines):
        assert d.textlength(t, font=f)/SS < 1520, (loc, t, d.textlength(t, font=f)/SS)
        d.text((850*SS, (1165+i*230)*SS), t, font=f, fill=("white", (253,224,71))[i], anchor="lm")
    finish(im, (W, H), f"{out}/{loc}/search.png", (836,765,2168,1030))
