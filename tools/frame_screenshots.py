# frame.py <repo> <font woff2> <bg1> <bg2> <accent> then caption lines from captions file
import sys, json, subprocess, pathlib, html
repo, font, bg1, bg2, accent, capfile = sys.argv[1:7]
caps = json.load(open(capfile))
out = pathlib.Path(repo) / "appstore" / "screenshots"
raw = pathlib.Path(repo) / "appstore" / "raw"
raw.mkdir(exist_ok=True)
for name, (head, sub) in caps.items():
    for dev, W, H in (("iphone", 1206, 2622), ("ipad", 2064, 2752)):
        src = raw / f"{dev}-{name}.png"
        if not src.exists():
            (out / f"{dev}-{name}.png").rename(src)
        k = W / 1206 if dev == "iphone" else 1.35
        shot_w = int(W * (0.80 if dev == "iphone" else 0.72))
        page = f"""<!doctype html><html><head><style>
@font-face {{ font-family: H; src: url('{pathlib.Path(font).resolve().as_uri()}'); font-weight: 700; }}
body {{ margin:0; width:{W}px; height:{H}px; overflow:hidden; background: linear-gradient(170deg,{bg1},{bg2}); font-family: H, Inter, sans-serif; color:#fff; }}
.cap {{ position:absolute; top:{int(120*k)}px; left:0; right:0; text-align:center; padding:0 {int(70*k)}px; }}
h1 {{ text-wrap:balance; margin:0; font-size:{int(118*k)}px; line-height:1.04; letter-spacing:.5px; }}
p {{ margin:{int(30*k)}px 0 0; font-family: Inter, sans-serif; font-weight:600; font-size:{int(50*k)}px; line-height:1.25; color:{accent}; }}
img {{ position:absolute; left:{(W-shot_w)//2}px; top:{int(560*k)}px; width:{shot_w}px; border-radius:{int(54*k)}px; box-shadow:0 {int(30*k)}px {int(80*k)}px rgba(0,0,0,.55); outline:{int(10*k)}px solid rgba(255,255,255,.14); }}
</style></head><body><div class="cap"><h1>{html.escape(head)}</h1><p>{html.escape(sub)}</p></div><img src="{src.resolve().as_uri()}"></body></html>"""
        hp = pathlib.Path(f"/tmp/frame-{dev}-{name}.html"); hp.write_text(page)
        subprocess.run(["python3", "render.py", str(hp), str(out / f"{dev}-{name}.png"), str(W), str(H)], check=True)
        print("made", dev, name)
