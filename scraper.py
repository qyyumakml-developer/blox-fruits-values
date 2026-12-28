import json
import re
from datetime import datetime, timezone
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

URL = "https://fruityblox.com/blox-fruits-value-list"
OUTPUT_FILE = "values.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

NON_TRADABLE = {"ADDS", "DRAGON TOKEN", "ECLIPSE"}

GAMEPASSES = {
    "FRUIT NOTIFIER",
    "DARK BLADE",
    "MYTHICAL SCROLL",
    "2X MASTERY",
    "2X MONEY",
    "LEGENDARY SCROLL",
    "FRUIT STORAGE",
    "2X BOSS DROPS",
    "FAST BOATS",
}

def parse_value(raw: str) -> int:
    cleaned = re.sub(r"[^0-9.]", "", raw.strip())
    return int(float(cleaned)) if cleaned else 0

def format_short(value: int) -> str:
    if value <= 0:
        return "0"
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f}".rstrip("0").rstrip(".") + "B"
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f}".rstrip("0").rstrip(".") + "M"
    if value >= 1_000:
        return f"{value / 1_000:.2f}".rstrip("0").rstrip(".") + "K"
    return str(value)

def detect_category(name: str, value: int) -> str:
    upper = name.upper()
    if upper in NON_TRADABLE or value == 0:
        return "non-tradable"
    if upper in GAMEPASSES:
        return "gamepass"
    if "PERM" in upper:
        return "permanent"
    if any(k in upper for k in ("LIGHTNING", "PAIN", "EAGLE", "BOMB", "DIAMOND", "PARROT")):
        return "variant"
    return "fruit"

def extract_img_url(anchor, base_url: str):
    img = anchor.find("img") or (anchor.parent.find("img") if anchor.parent else None)
    if not img:
        return None
    for attr in ("src", "data-src", "data-lazy-src"):
        val = img.get(attr)
        if val and not val.startswith("data:image"):
            return urljoin(base_url, val.strip())
    srcset = img.get("srcset")
    if srcset:
        first = srcset.split(",")[0].strip().split(" ")[0]
        if first:
            return urljoin(base_url, first)
    return None

def main():
    res = requests.get(URL, headers=HEADERS, timeout=20)
    res.raise_for_status()
    soup = BeautifulSoup(res.text, "html.parser")

    items = []
    seen = set()

    for a in soup.find_all("a", href=re.compile(r"^/items/")):
        lines = [t.strip() for t in a.get_text("\n").split("\n") if t.strip()]
        if len(lines) < 2:
            continue

        name = lines[0].upper()
        if name in seen:
            continue
        seen.add(name)

        value = parse_value(lines[-1])
        tradable = value > 0 and name not in NON_TRADABLE
        img_url = extract_img_url(a, URL)

        items.append({
            "id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
            "name": name,
            "value": value,
            "displayValue": "Non-Tradable" if not tradable else format_short(value),
            "category": detect_category(name, value),
            "tradable": tradable,
            "imageUrl": img_url,
        })

    if not items:
        raise RuntimeError("Tiada item diekstrak; values.json tidak ditimpa.")

    payload = {
        "source": URL,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "totalItems": len(items),
        "items": items,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

if __name__ == "__main__":
    main()
