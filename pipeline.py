"""End-to-end Shorts pipeline: trend -> script -> TTS + images -> render -> (optional) upload."""
import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

from cfai import CloudflareAI, sniff_audio_ext, sniff_image_ext
from content import get_topic, generate_script, normalize_for_tts
from render import render
from upload import YouTubeUploader

HERE = Path(__file__).resolve().parent


def load_config():
    return json.loads((HERE / "config.json").read_text(encoding="utf-8"))


def slugify(text):
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:60] or "short"


def main():
    ap = argparse.ArgumentParser(description="Faceless explainer Shorts pipeline")
    ap.add_argument("--topic", help="Override the trending topic")
    ap.add_argument("--geo", default=None, help="Google Trends geo (default from config)")
    ap.add_argument("--upload", action="store_true", help="Upload to YouTube after render")
    ap.add_argument("--authorize", action="store_true", help="Authorize YouTube upload (one-time)")
    ap.add_argument("--privacy", default="public", help="public | unlisted | private")
    ap.add_argument("--style", default="explainer", help="explainer | motivational")
    ap.add_argument("--mode", default=None, help="evergreen | trends | mixed (topic source)")
    ap.add_argument("--out", default=None, help="Output directory")
    args = ap.parse_args()

    cfg = load_config()

    if args.authorize:
        YouTubeUploader(HERE / "secrets").authorize()
        print("Authorized. Token saved to secrets/token.json")
        return

    ai = CloudflareAI(cfg["account_id"], cfg["wrangler_config"], cfg["models"])

    if args.topic:
        topic = {"source": "manual", "topic": args.topic}
    else:
        topic = get_topic(args.geo or cfg["trends"]["geo"], args.mode or cfg.get("topics", {}).get("mode", "evergreen"))
    print(f"[1/5] Topic ({topic['source']}): {topic['topic']}")

    script = generate_script(ai, topic["topic"], args.style)
    print(f"[2/5] Script ready: {script['title']} ({len(script['beats'])} beats)")

    out_dir = Path(args.out) if args.out else HERE / cfg["output_dir"]
    run_dir = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{slugify(script['title'])}"
    (run_dir / "work").mkdir(parents=True, exist_ok=True)

    beats = []
    for i, b in enumerate(script["beats"]):
        text = b["text"].strip()
        print(f"[3/5] Beat {i + 1}: voiceover + image...")
        audio = ai.tts(normalize_for_tts(text), cfg["tts"].get("speaker", "helios"))
        audio_path = run_dir / f"audio_{i}{sniff_audio_ext(audio)}"
        audio_path.write_bytes(audio)

        image = ai.image(b["image_prompt"])
        image_path = run_dir / f"image_{i}{sniff_image_ext(image)}"
        image_path.write_bytes(image)

        beats.append({"text": text, "image": str(image_path), "audio": str(audio_path)})

    print("[4/5] Rendering...")
    music_cfg = cfg.get("music", {})
    music_tracks = [t for t in music_cfg.get("tracks", []) if Path(t).exists()]
    music = random.choice(music_tracks) if music_tracks else None
    final = render(beats, run_dir / "work", run_dir / "final.mp4",
                   fps=cfg["video"]["fps"], width=cfg["video"]["width"], height=cfg["video"]["height"],
                   music=music,
                   music_volume=music_cfg.get("volume", 0.08),
                   fade_in=music_cfg.get("fade_in", 1.0),
                   fade_out=music_cfg.get("fade_out", 1.5),
                   lowpass=music_cfg.get("lowpass", 5000),
                   duck=music_cfg.get("duck", True),
                   speed=cfg["tts"].get("speed", 1.0))

    hashtags = [h.strip().lstrip("#") for h in script.get("hashtags", []) if h and h.strip()][:5]
    if not hashtags:
        hashtags = cfg["channel"].get("tags", [])

    body = " ".join(b["text"] for b in script["beats"]).strip()
    description = f"{script['title']} | {' '.join('#' + h for h in hashtags)}\n\n{body}".strip()

    meta = {
        "topic": topic,
        "title": script["title"],
        "hashtags": hashtags,
        "beats": [{"text": b["text"], "image_prompt": b["image_prompt"]} for b in script["beats"]],
        "description": description,
        "music": music,
        "final": final,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"[5/5] Done -> {final}")

    if args.upload:
        title = f"{script['title']} {' '.join('#' + h for h in hashtags[:3])}".strip()
        try:
            up = YouTubeUploader(HERE / "secrets")
            result = up.upload(final, title, description, tags=hashtags, privacy=args.privacy)
            print(f"Uploaded -> {result['url']}")
            meta["uploaded"] = result
            (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        except Exception as e:
            print(f"Upload skipped: {e}")


if __name__ == "__main__":
    sys.exit(main())
