import json
import os
import re
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

URL = "https://bloxfruitsvalues.com/value-list"
BASE_URL = "https://bloxfruitsvalues.com"
TREND_WORDS = {"overpaid", "stable", "declining", "hype", "underpaid", "fair"}


def normalize_url(src: str | None) -> str | None:
    if not src:
        return None
    if src.startswith("http"):
        return src
    return f"{BASE_URL}{src}" if src.startswith("/") else f"{BASE_URL}/{src}"


def parse_value(text: str):
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([KMB])", text.upper().replace(",", ""))
    if not m:
        return None
    mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[m.group(2)]
    return float(m.group(1)) * mult


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def scroll_page(page):
    for _ in range(8):
        page.mouse.wheel(0, 1400)
        page.wait_for_timeout(500)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(500)


def switch_mode(page, mode: str):
    loc = page.locator(f'[data-testid="browse-variant"][data-choice="{mode}"]').first
    if loc.count() > 0:
        if loc.get_attribute("aria-current") != "true":
            loc.evaluate("el => el.click()")
            page.wait_for_timeout(2000)
            scroll_page(page)


def debug_dom(page, mode: str):
    info = page.evaluate(
        """() => {
            const anchors = [...document.querySelectorAll('a')].map(a => ({
                href: a.getAttribute('href') || '',
                text: (a.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 90)
            })).filter(x => x.href.includes('value') || x.href.includes('fruit') || x.href.includes('item'));
            return {
                title: document.title,
                url: location.href,
                matchCount: anchors.length,
                sample: anchors.slice(0, 15)
            };
        }"""
    )
    print(f"DEBUG [{mode}]: {json.dumps(info, ensure_ascii=False)}")


def extract_mode_items(page, mode: str):
    switch_mode(page, mode)
    debug_dom(page, mode)

    anchors = page.locator("a[href*='/value-list/']")
    items = []
    seen = set()

    for i in range(anchors.count()):
        el = anchors.nth(i)
        href = (el.get_attribute("href") or "").strip()
        if not href or href.rstrip("/").endswith("/value-list"):
            continue

        lines = [ln.strip() for ln in el.inner_text().splitlines() if ln.strip()]
        if not lines:
            continue

        name = next(
            (
                ln for ln in lines
                if ln.lower() not in TREND_WORDS
                and not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?\s*[KMB]", ln.strip(), re.I)
                and "/10" not in ln
            ),
            None,
        )
        if not name:
            continue

        slug = slugify(name)
        item_id = f"{slug}-{mode}"
        if item_id in seen:
            continue
        seen.add(item_id)

        blob = " ".join(lines)
        val_match = re.search(r"([0-9]+(?:\.[0-9]+)?\s*[KMB])", blob, re.I)
        disp = val_match.group(1).upper() if val_match else None
        img = el.locator("img").first
        img_url = normalize_url(img.get_attribute("src") if img.count() > 0 else None)

        items.append({
            "id": item_id,
            "slug": slug,
            "name": f"{name} (Permanent)" if mode == "permanent" else name,
            "mode": mode,
            "rarity": None,
            "category": "Fruits",
            "value": parse_value(disp) if disp else None,
            "displayValue": disp,
            "demandScore": int(m.group(1)) if (m := re.search(r"(\d{1,2})\s*/\s*10", blob)) else None,
            "demandLabel": None,
            "trend": next((w.title() for w in TREND_WORDS if re.search(rf"\b{w}\b", blob, re.I)), None),
            "change7d": None,
            "wantCount": None,
            "haveCount": None,
            "updatedAt": None,
            "imageUrl": img_url,
        })

    return items


def main():
    headless = os.getenv("HEADLESS", "true").lower() != "false"
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(5000)
        scroll_page(page)

        reg = extract_mode_items(page, "regular")
        perm = extract_mode_items(page, "permanent")
        browser.close()

    merged = {x["id"]: x for x in (reg + perm)}
    items = list(merged.values())
    reg_c = sum(1 for x in items if x["mode"] == "regular")
    perm_c = sum(1 for x in items if x["mode"] == "permanent")
    print(f"Gate check -> total={len(items)}, regular={reg_c}, permanent={perm_c}")

    if len(items) < 10:
        raise RuntimeError(f"Too few items scraped ({len(items)}); check DEBUG logs above.")

    payload = {
        "source": URL,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "counts": {"total": len(items), "regular": reg_c, "permanent": perm_c},
        "items": items,
    }
    with open("values.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
