import hashlib
import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

# Declassified, FOIA, intelligence archive, quantum physics, and archaeology RSS feeds
RSS_FEEDS = [
    ("BLACK VAULTS & SECRET BASES", "GLOBAL / ORBITAL", "https://www.theblackvault.com/documentarchive/feed/"),
    ("UAPs, APOLLO & OFF-WORLD", "AMERICAS", "https://www.theblackvault.com/casefiles/feed/"),
    ("BLACK OPS, MIND CONTROL & SOCIETIES", "AMERICAS", "https://nsarchive.gwu.edu/rss.xml"),
    ("BLACK OPS, MIND CONTROL & SOCIETIES", "EUROPE", "https://www.declassifieduk.org/feed/"),
    ("BLACK VAULTS & SECRET BASES", "AMERICAS", "https://www.muckrock.com/news/feed/"),
    ("PHYSICS, CERN & TEMPORAL ANOMALIES", "EUROPE", "https://phys.org/rss-feed/physics-news/quantum-physics/"),
    ("ANCIENT MYSTERIES & LOST ORIGINS", "GLOBAL / ORBITAL", "https://www.sciencedaily.com/rss/fossils_ruins/archaeology.xml"),
    ("EARTH PARADIGMS & COSMOLOGY", "GLOBAL / ORBITAL", "https://phys.org/rss-feed/earth-news/"),
]

VALID_SUBJECTS = {
    "BLACK VAULTS & SECRET BASES",
    "UAPs, APOLLO & OFF-WORLD",
    "ANCIENT MYSTERIES & LOST ORIGINS",
    "BLACK OPS, MIND CONTROL & SOCIETIES",
    "PHYSICS, CERN & TEMPORAL ANOMALIES",
    "EARTH PARADIGMS & COSMOLOGY",
}

GEMINI_MODELS = [
    "gemini-3-flash-preview",
    "gemini-2.5-flash-latest",
    "gemini-flash-latest",
    "gemini-2.5-pro",
]


def extract_media_url(item):
    for elem in item.iter():
        tag = elem.tag.lower()
        if tag.endswith("thumbnail") or tag.endswith("content") or tag.endswith("enclosure"):
            url = elem.attrib.get("url", "").strip()
            media_type = elem.attrib.get("type", "").lower()
            if url and (media_type.startswith("image/") or re.search(r"\.(jpg|jpeg|png|webp)(\?.*)?$", url, re.I)):
                return url
    return None


def load_existing_items():
    if not os.path.exists("daily_feed.json"):
        return []
    try:
        with open("daily_feed.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("items", []) if isinstance(data, dict) else []
        # Keep only items matching the new archive vault categories
        return [i for i in items if i.get("subject") in VALID_SUBJECTS]
    except Exception:
        return []


def fetch_headlines(limit_per_feed=3):
    collected = []
    headers = {"User-Agent": "Mozilla/5.0 (SomethingFishyArchiveBot/2.0)"}
    for category, region, url in RSS_FEEDS:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            items = root.findall(".//item")[:limit_per_feed]
            for item in items:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or url).strip()
                desc = re.sub(r"<[^>]+>", "", (item.findtext("description") or "")).strip()
                media_url = extract_media_url(item)
                if title:
                    collected.append({
                        "category": category,
                        "region": region,
                        "title": title,
                        "link": link,
                        "mediaUrl": media_url,
                        "summary": desc[:350],
                    })
        except Exception as e:
            print(f"Skipped {url}: {e}")
    return collected


def generate_fishy_dossiers(headlines):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    today_str = datetime.now(timezone.utc).strftime("%b %d, %Y").upper()

    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY in GitHub Secrets.")

    existing_items = load_existing_items()
    existing_urls = {item.get("sourceUrl", "").strip() for item in existing_items if item.get("sourceUrl")}

    fresh_headlines = [h for h in headlines if h["link"].strip() not in existing_urls]
    if not fresh_headlines:
        fresh_headlines = headlines

    url_to_category = {h["link"].strip(): h["category"] for h in headlines if h.get("link")}

    prompt = f"""
You are the senior investigative archivist for 'SOMETHING FISHY — Declassified & Forbidden Archive Dossier'.
Review these real FOIA releases, intelligence archive dispatches, quantum physics anomalies, and archaeological findings from today ({today_str}), and select the 6 most intriguing, unexplained, or paradigm-challenging entries.

CRITICAL RULE: Each item's "subject" MUST match the exact "category" assigned to its item in the input list.

Return ONLY a valid JSON array (no markdown fences) where each object has:
- "id": unique string
- "date": "{today_str}"
- "region": one of ["ASIA-PACIFIC", "MIDDLE EAST & AFRICA", "EUROPE", "AMERICAS", "GLOBAL / ORBITAL"]
- "location": uppercase city, base, or institution string
- "subject": exact "category" from the matched input item
- "coincidenceLevel": integer between 70 and 97
- "breakdown": {{"deviation": int, "timing": int, "multiSource": int, "opacity": int}}
- "evidenceGrade": one of ["Declassified Gov File", "Peer-Reviewed DOI", "Primary Literature & Archive", "Telemetry / Sensor Log", "Historical Press & Field Log"]
- "citationSource": archive, agency, or journal name + date
- "sourceUrl": exact link from the input item
- "mediaType": "image"
- "mediaUrl": exact mediaUrl from input item if non-null, otherwise null
- "mediaCredit": source attribution string if mediaUrl is present, otherwise null
- "headline": punchy, non-clickbait investigative dossier headline
- "plainEnglish": 1-2 simple everyday sentences explaining what was found or released in plain language (zero jargon)
- "publicRecord": 2-3 factual sentences summarizing the official FOIA release, archival filing, or scientific report (The Press Release)
- "altHypothesis": 1-2 punchy sentences spelling out the deeper contradiction, missing records, or suppressed-history angle (Why It's Fishy? — do NOT start with the literal words "So what?")

DISPATCHES:
{json.dumps(fresh_headlines, indent=2)}
"""

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }).encode("utf-8")

    result = None
    last_error = None
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            print(f"Connected using model: {model}")
            break
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            print(f"Model {model} returned HTTP {e.code}: {err_body}")
            last_error = e
            if e.code == 404:
                continue
            raise

    if result is None:
        raise last_error or RuntimeError("All Gemini models returned 404.")

    raw_text = result["candidates"][0]["content"]["parts"][0]["text"]
    new_items = json.loads(raw_text)

    for idx, item in enumerate(new_items):
        src_url = (item.get("sourceUrl") or "").strip()
        locked_subject = url_to_category.get(src_url)
        if locked_subject:
            item["subject"] = locked_subject
        elif item.get("subject") not in VALID_SUBJECTS:
            item["subject"] = "BLACK VAULTS & SECRET BASES"

        digest = hashlib.sha1((src_url + item.get("headline", "")).encode("utf-8")).hexdigest()[:10]
        item["id"] = f"auto-{digest}-{idx}"

    merged = []
    seen_urls = set()
    for item in new_items + existing_items:
        src = (item.get("sourceUrl") or item.get("headline") or "").strip()
        if src and src in seen_urls:
            continue
        if src:
            seen_urls.add(src)
        merged.append(item)

    merged = merged[:24]

    output = {
        "updatedAt": datetime.now(timezone.utc).strftime("%b %d, %Y %H:%M UTC"),
        "items": merged,
    }

    with open("daily_feed.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"Successfully updated daily_feed.json ({len(new_items)} new, {len(merged)} total stored).")


if __name__ == "__main__":
    raw_headlines = fetch_headlines(limit_per_feed=3)
    if raw_headlines:
        generate_fishy_dossiers(raw_headlines)
