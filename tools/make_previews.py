"""Write small previews of the review renders into docs/previews/, for the README and for reviewing changes.

  python tools/make_previews.py

Each PNG render under terminal/out/ becomes a JPEG 1280 px wide; the day-cycle GIF becomes a 640 px GIF with
every second frame. The full-size files are not in version control; they are attached to releases.
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "terminal" / "out"
DST = ROOT / "docs" / "previews"
DST.mkdir(parents=True, exist_ok=True)
count = 0
for path in sorted(OUT.glob("kpbg-terminal-*.png")):
    image = Image.open(path).convert("RGB")
    image.thumbnail((1280, 1280))
    image.save(DST / (path.stem + ".jpg"), quality=86, optimize=True)
    count += 1
gif = OUT / "kpbg-terminal-daycycle.gif"
if gif.exists():
    source = Image.open(gif)
    frames = []
    for index in range(0, source.n_frames, 2):
        source.seek(index)
        frames.append(source.convert("RGB").resize((640, 360)).quantize(colors=128, method=Image.Quantize.MEDIANCUT))
    frames[0].save(DST / "kpbg-terminal-daycycle.gif", save_all=True, append_images=frames[1:], duration=100, loop=0, optimize=True)
print(count, "render previews;", "day-cycle preview written" if gif.exists() else "no day-cycle GIF found")
