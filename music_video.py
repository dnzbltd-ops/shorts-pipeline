"""No-voiceover music video: AI images + synthesized classical music."""
import json
import re
import time
from pathlib import Path

from cfai import CloudflareAI, sniff_image_ext
from genmusic import generate as gen_music
from render import render_music_video
from upload import YouTubeUploader

HERE = Path(__file__).resolve().parent

TITLE = "Mountain Dawn"
THEME = "A serene sunrise over quiet mountains and misty lakes"
IMAGES = [
    "a serene sunrise over misty mountain ridges, soft golden light, ultra detailed",
    "a still mountain lake perfectly reflecting a pink and gold dawn sky",
    "layered blue mountain peaks emerging from morning mist",
    "a quiet pine forest at dawn with soft fog and gentle sunbeams",
    "a calm alpine lake with gentle ripples and warm sunrise light",
    "distant snow-capped peaks glowing pink in early sunlight above clouds",
    "a peaceful green valley with soft morning haze and a winding river",
    "a tranquil shoreline with mirrored reflections at sunrise",
]
TAGS = ["classical", "relaxing", "nature", "ambient", "peaceful"]
DESC = (
    "A quiet classical piece over a serene mountain sunrise. Best with headphones. "
    "#classical #relaxing #nature #ambient #peaceful"
)


def slugify(text):
    return re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()[:60] or "short"


def main():
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    ai = CloudflareAI(cfg["account_id"], cfg["wrangler_config"], cfg["models"])
    run_dir = HERE / cfg["output_dir"] / f"{time.strftime('%Y%m%d-%H%M%S')}-{slugify(TITLE)}"
    (run_dir / "work").mkdir(parents=True, exist_ok=True)

    paths = []
    for i, prompt in enumerate(IMAGES):
        print(f"[1/3] Image {i + 1}/{len(IMAGES)}...")
        img = ai.image(prompt)
        p = run_dir / f"image_{i}{sniff_image_ext(img)}"
        p.write_bytes(img)
        paths.append(str(p))

    print("[2/3] Synthesizing classical music...")
    music = run_dir / "classical.wav"
    gen_music(str(music), duration=6.0 * len(paths) + 4.0)

    print("[3/3] Rendering...")
    final = render_music_video(paths, str(music), run_dir / "final.mp4",
                               per_image=6.0, fps=cfg["video"]["fps"],
                               width=cfg["video"]["width"], height=cfg["video"]["height"])

    meta = {"title": TITLE, "theme": THEME, "images": IMAGES, "music": str(music), "final": final}
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    up = YouTubeUploader(HERE / "secrets")
    result = up.upload(final, TITLE + " #classical #relaxing", DESC, tags=TAGS, privacy="public")
    meta["uploaded"] = result
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("Uploaded ->", result["url"])


if __name__ == "__main__":
    main()
