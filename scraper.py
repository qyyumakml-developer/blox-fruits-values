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
    for _ in range(10):
        page.mouse.wheel(0, 1600)
        page.wait_for_timeout(450)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(500)


def switch_mode(page, mode: str):
    loc = page.locator(f'[data-testid="browse-variant"][data-choice="{mode}"]').first
    if loc.count() > 0:
        if loc.get_attribute("aria-current") != "true":
            loc.evaluate("el => el.click()")
            page.wait_for_timeout(2000)
            scroll_page(page)


def extract_mode_items(page, mode: str):
    switch_mode(page, mode)

    raw_cards = page.evaluate(
        """() => {
            const links = [...document.querySelectorAll('a[href*="/items/"]')];
            return links.map(a => {
                const href = a.getAttribute('href') || '';
                const card = a.closest('[class*="card"], article, li') || a.parentElement || a;
                const img = card.querySelector('img');
                const src = img ? (img.getAttribute('src') || img.getAttribute('data-src') || '') : '';
                const alt = img ? (img.getAttribute('alt') || '') : '';
                const text = (card.innerText || a.innerText || '').trim();
                return { href, text, src, alt };
            });
        }"""
    )

    items = []
    seen = set()

    for row in raw_cards:
        href = (row.get("href") or "").strip()
        m_slug = re.search(r"/items/([a-z0-9-]+)", href, re.I)
        if not m_slug:
            continue

        slug = slugify(m_slug.group(1))
        item_id = f"{slug}-{mode}"
        if item_id in seen:
            continue

        lines = [ln.strip() for ln in (row.get("text") or "").splitlines() if ln.strip()]
        name = next(
            (
                ln for ln in lines
                if ln.lower() not in TREND_WORDS
                and not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?\s*[KMB]", ln, re.I)
                and "/10" not in ln
                and not ln.lower().startswith("updated ")
            ),
            None,
        )
        if not name:
            alt = (row.get("alt") or "").strip()
            name = alt if alt else slug.replace("-", " ").title()

        blob = " ".join(lines)
        val_match = re.search(r"([0-9]+(?:\.[0-9]+)?\s*[KMB])", blob, re.I)
        disp = val_match.group(1).upper() if val_match else None
        demand_match = re.search(r"(\d{1,2})\s*/\s*10", blob)

        seen.add(item_id)
        items.append({
            "id": item_id,
            "slug": slug,
            "name": f"{name} (Permanent)" if mode == "permanent" else name,
            "mode": mode,
            "rarity": None,
            "category": "Fruits",
            "value": parse_value(disp) if disp else None,
            "displayValue": disp,
            "demandScore": int(demand_match.group(1)) if demand_match else None,
            "demandLabel": None,
            "trend": next((w.title() for w in TREND_WORDS if re.search(rf"\b{w}\b", blob, re.I)), None),
            "change7d": None,
            "wantCount": None,
            "haveCount": None,
            "updatedAt": None,
            "imageUrl": normalize_url(row.get("src")),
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
        raise RuntimeError(f"Too few items scraped ({len(items)}); selector still needs tuning.")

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
