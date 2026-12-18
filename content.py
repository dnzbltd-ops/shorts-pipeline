"""Trend discovery + short-form script generation."""
import json
import random
import re
import xml.etree.ElementTree as ET

import requests

GOOGLE_TRENDS_URL = "https://trends.google.com/trending/rss?geo={geo}"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

EVERGREEN_TOPICS = [
    "Why does the sky turn orange at sunset",
    "How does wireless charging actually work",
    "Why do we dream and what do dreams mean",
    "How noise cancelling headphones work",
    "Why is the ocean salty but rivers are not",
    "How does a microwave heat food",
    "Why do we get goosebumps",
    "How does the internet travel under the ocean",
    "Why do cats always land on their feet",
    "How does a touchscreen know it's a finger",
    "Why does metal spark in the microwave",
    "How does GPS work without internet",
    "Why do we yawn and is it contagious",
    "How does a plane stay in the air",
    "Why does cold water taste different",
    "How does a credit card stripe work",
    "Why do we hiccup",
    "How does dry ice work",
    "Why does popcorn pop",
    "How does a 3D printer actually work",
    "Why is the sky blue",
    "Why does the moon look bigger near the horizon",
    "Why do we get déjà vu",
    "Why does time feel faster as you get older",
    "Why do we crave sugar and junk food",
    "How does a rainbow form",
    "How do black holes actually work",
    "What is quantum entanglement",
    "How does AI actually learn",
    "Why is the universe expanding",
    "How do vaccines train your immune system",
    "What causes earthquakes",
    "How did the dinosaurs really die",
    "What is dark matter",
    "How do self-driving cars see the world",
    "Why do we forget things",
]

SCRIPT_SYSTEM = (
    "You are a viral short-form video scriptwriter. You write punchy, fact-packed explainers "
    "for vertical YouTube Shorts (9:16, under 60 seconds). Voiceover is read aloud by a TTS voice, "
    "so write for the ear: grammatically correct, fluent, conversational English that a calm, "
    "soothing narrator would speak naturally. No bullet points, no emojis, no fragments."
)

SCRIPT_PROMPT = """Topic: {topic}

Write a punchy explainer for a 45-55 second YouTube Short. Rules:
- Return exactly 6 beats. Each beat must be 25-35 words, written as 2-3 COMPLETE grammatical sentences (every sentence needs a clear subject and verb). No fragments, and no sentence starting with "Which", "Because", or "Leaving". Every sentence must read correctly when spoken aloud.
- Beat 1 is the HOOK: a provocative question or bold surprising claim that stops the scroll in the first 2 seconds. NEVER start with "let me explain", "here's why", or a greeting.
- Beats 2-5 deliver the most interesting facts.
- Beat 6 is a call to action plus a curiosity question that invites comments and replays (e.g. "Which fact surprised you most? Follow for more.").
- Write for a calm, soothing narrator: use natural punctuation (commas and periods) to create a measured, easy-to-follow pace. Avoid run-on sentences and awkward phrasing.
- "image_prompt" per beat: a vivid visual description for a striking vertical AI-generated image. Make each image distinct. No text in the image.
- "title": a clickable, keyword-rich title, max 8 words, no hashtags, no clickbait.
- "hashtags": a list of exactly 5 relevant hashtags (no # symbol) matching the topic keywords.

Example beat: {{"text": "Your phone charges without touching a wire, and it is not magic. A hidden coil inside the pad creates a magnetic field that pushes electricity straight through the air.", "image_prompt": "an invisible magnetic field glowing around a floating smartphone"}}

Return ONLY valid JSON (no markdown fences) in this exact shape:
{{"title": "...", "hashtags": ["...", "..."], "beats": [{{"text": "...", "image_prompt": "..."}}]}}"""

MOTIVATIONAL_SYSTEM = (
    "You are a warm, deeply sincere short-form scriptwriter. You write gentle, emotionally intimate "
    "messages that feel like a quiet friend speaking directly to one person, for vertical YouTube "
    "Shorts. Voiceover is read aloud slowly by a calm, soothing narrator, so write for the ear: "
    "simple, grammatically correct, conversational English. Short sentences. Natural pauses. "
    "No bullet points, no emojis, no statistics, no hype, no corporate language, no lecturing. "
    "Never overstate. Let the truth carry itself."
)

MOTIVATIONAL_PROMPT = """Theme: {topic}

Write a warm, quietly moving 45-55 second YouTube Short that makes one viewer feel seen and gently inspired to lift others up. Rules:
- Return exactly 6 beats. Each beat is 2-3 COMPLETE grammatical sentences (22-32 words) in a soft, sincere, unhurried voice.
- Write as if speaking to one person, late at night, with nothing to prove.
- Beat 1 is the HOOK: name a quiet truth people feel but rarely say out loud, so they stop and breathe. Do NOT start with "let me explain" or "here's why".
- Beats 2-5 build slowly: the quiet power of support, giving without keeping score, the small acts no one sees, and what that does to a person.
- Beat 6 is a gentle closing thought plus a soft invitation to pass it on.
- Use natural pauses (commas, short sentences), a slower rhythm. No hype words ("crushing it", "level up", "grind"), no jargon, no statistics, no "studies show". Never scold.
- "image_prompt" per beat: a warm, cinematic, emotionally resonant vertical visual (people helping each other, reaching hands, soft light, community, a small kind act). No text in the image. Make each distinct.
- "title": a short, moving title, max 8 words, no hashtags.
- "hashtags": exactly 5 relevant hashtags (no # symbol).

Return ONLY valid JSON (no markdown fences): {{"title": "...", "hashtags": ["..."], "beats": [{{"text": "...", "image_prompt": "..."}}]}}"""


def fetch_google_trends(geo="US", limit=20):
    headers = {"User-Agent": USER_AGENT}
    resp = requests.get(GOOGLE_TRENDS_URL.format(geo=geo), headers=headers, timeout=30)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    items = []
    for item in root.iter("item"):
        title = item.findtext("title")
        if title:
            title = title.strip()
            if title and title not in items:
                items.append(title)
    return items[:limit]


def fetch_reddit(subreddits=("todayilearned", "explainlikeimfive", "Damnthatsinteresting"), limit=12):
    headers = {"User-Agent": "shorts-pipeline/1.0"}
    posts = []
    for sub in subreddits:
        try:
            resp = requests.get(
                f"https://www.reddit.com/r/{sub}/hot.json?limit={limit}",
                headers=headers,
                timeout=30,
            )
            resp.raise_for_status()
            for child in resp.json()["data"]["children"]:
                d = child["data"]
                if d.get("stickied") or d.get("over_18"):
                    continue
                posts.append(
                    {"title": d["title"], "subreddit": sub, "score": d.get("score", 0)}
                )
        except Exception:
            continue
    posts.sort(key=lambda p: p["score"], reverse=True)
    return posts[:20]


BLOCKED_TERMS = [
    "trump", "biden", "harris", "election", "vote", "war", "gaza", "israel",
    "iran", "ukraine", "russia", "politics", "senator", "congress", "president",
    " vs ", "score", "match", "game", "shooting", "death", "dead", "kill",
    "sex", "porn", "nude", "suicide",
]


def is_safe_topic(term):
    low = " " + term.lower() + " "
    return not any(b in low for b in BLOCKED_TERMS)


SCI_TECH_KEYWORDS = [
    "science", "scientist", "researcher", "research", "study", "discovery",
    "physics", "chemistry", "biology", "quantum", "atom", "particle",
    "space", "nasa", "spacex", "rocket", "satellite", "planet", "mars", "moon",
    "asteroid", "galaxy", "telescope", "astronomy", "cosmos", "universe",
    "black hole", "james webb", "webb",
    "ai", "artificial intelligence", "openai", "chatgpt", "gpt", "llm",
    "robot", "robotics", "technology", "tech", "chip", "semiconductor",
    "computer", "internet", "cyber", "hack", "battery", "solar", "electric",
    "fusion", "nuclear", "climate", "ocean", "deep sea", "volcano", "earthquake",
    "dinosaur", "fossil", "brain", "gene", "dna", "vaccine", "virus",
    "archaeology", "ancient", "mystery", "unexplained", "uap", "ufo",
    "self-driving", "self driving", "autonomous", "waymo", "tesla",
    "electric vehicle", "drone", "smartphone", "software", "algorithm",
]
_SCI_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k in SCI_TECH_KEYWORDS) + r")\b", re.IGNORECASE)


def is_curiosity_topic(term):
    """True when the topic matches sci/tech/curiosity keywords."""
    return bool(_SCI_RE.search(term))


def get_topic(geo="US", mode="evergreen"):
    use_trends = mode == "trends" or (mode == "mixed" and random.random() < 0.5)
    if use_trends:
        try:
            trends = [
                t for t in fetch_google_trends(geo)
                if is_safe_topic(t) and is_curiosity_topic(t)
            ]
            if trends:
                return {"source": "google-trends", "topic": random.choice(trends[:10])}
        except Exception:
            pass
    return {"source": "evergreen", "topic": random.choice(EVERGREEN_TOPICS)}


def extract_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON object found in response: {text[:200]}")
    return json.loads(text[start : end + 1])


_TTS_MAP = [
    (re.compile(r"\bUFOs\b", re.IGNORECASE), "U F O s"),
    (re.compile(r"\bUFO\b", re.IGNORECASE), "U F O"),
    (re.compile(r"\bUAPs\b", re.IGNORECASE), "U A P s"),
    (re.compile(r"\bUAP\b", re.IGNORECASE), "U A P"),
]


def normalize_for_tts(text):
    """Expand acronyms the TTS would otherwise pronounce as a single word."""
    for pattern, repl in _TTS_MAP:
        text = pattern.sub(repl, text)
    return text


def generate_script(cfai, topic, style="explainer"):
    if style == "motivational":
        system, prompt, temp = MOTIVATIONAL_SYSTEM, MOTIVATIONAL_PROMPT, 0.85
    else:
        system, prompt, temp = SCRIPT_SYSTEM, SCRIPT_PROMPT, 0.8
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": prompt.format(topic=topic)},
    ]
    raw = cfai.llm(messages, max_tokens=1200, temperature=temp)
    data = extract_json(raw)
    beats = data.get("beats", [])
    if not beats:
        raise ValueError(f"No beats in script: {data}")
    hashtags = [h.strip().lstrip("#") for h in data.get("hashtags", []) if h and h.strip()]
    full = {
        "title": data.get("title", topic),
        "hashtags": hashtags,
        "beats": beats,
    }
    return full
