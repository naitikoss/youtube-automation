"""Step 5: build one 1920x1080 picture per scene from your art. Missing art becomes a placeholder."""
import json, re
from PIL import Image, ImageDraw, ImageFont, ImageOps
from s1_topic import ROOT

W, H = 1920, 1080

def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")

def label(draw, xy, text):
    draw.text(xy, text, fill="white", font=ImageFont.load_default(size=40), anchor="mm")

def background(name, missing):
    path = ROOT / "assets/backgrounds" / f"{slug(name)}.png"
    if path.exists():
        return ImageOps.fit(Image.open(path).convert("RGBA"), (W, H))
    missing.add(f"assets/backgrounds/{slug(name)}.png")
    img = Image.new("RGBA", (W, H), (40, 50, 80, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 800, W, H), fill=(30, 35, 55))
    label(d, (W // 2, 100), f"BACKGROUND: {name}")
    return img

def character(name, emotion, missing):
    folder = ROOT / "assets/characters"
    for path in (folder / f"{slug(name)}_{emotion}.png", folder / f"{slug(name)}.png"):
        if path.exists():
            img = Image.open(path).convert("RGBA")
            img = img.crop(img.getbbox())               # drop empty edges
            return ImageOps.contain(img, (600, 750))
    missing.add(f"assets/characters/{slug(name)}.png")
    img = Image.new("RGBA", (320, 650))
    d = ImageDraw.Draw(img)
    d.ellipse((80, 0, 240, 160), fill=(230, 180, 120))
    d.rounded_rectangle((20, 170, 300, 650), 60, fill=(180, 90, 90))
    label(d, (160, 330), str(name))
    return img

def main():
    folders = sorted(p for p in (ROOT / "videos").iterdir()
                     if (p / "scenes.json").exists() and (p / "scenes.json").stat().st_size)
    if not folders:
        return print("No scenes.json found. Run step 3 first.")
    folder = folders[-1]
    scenes = json.loads((folder / "scenes.json").read_text(encoding="utf-8-sig"))
    (folder / "images").mkdir(exist_ok=True)

    missing = set()
    for s in scenes:                                    # always redrawn, so new art shows up
        page = background(s.get("background") or "plain", missing)
        names = s.get("characters", [])[:3]             # kept near the center for vertical shorts
        for i, name in enumerate(names):
            img = character(name, s.get("emotion", "calm"), missing)
            if len(names) > 1:
                img = ImageOps.contain(img, (380, 700))
            x = W // 2 + int((i - (len(names) - 1) / 2) * 390) - img.width // 2
            page.alpha_composite(img, (x, H - 80 - img.height))
        page.convert("RGB").save(folder / "images" / f"scene_{s['id']:03d}.png")

    print(f"Made {len(scenes)} pictures in {folder / 'images'}")
    if missing:
        print("\nArt still needed:")
        print("\n".join("  " + m for m in sorted(missing)))

if __name__ == "__main__":
    main()