import json
import os
import re
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

URL = "https://bloxfruitsvalues.com/value-list"


def parse_value(text: str):
    cleaned = text.upper().replace(",", "")
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([KMB])?", cleaned)
    if not m:
        return None
    num = float(m.group(1))
    mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}.get(m.group(2) or "", 1)
    return num * mult


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def switch_mode(page, mode: str):
    variant = page.locator(f'[data-testid="browse-variant"][data-choice="{mode}"]').first
    if variant.count() > 0:
        is_current = variant.get_attribute("aria-current")
        if is_current != "true":
            variant.evaluate("el => el.click()")
            page.wait_for_timeout(1500)
        return

    btn = page.get_by_role("button", name=re.compile(rf"^{mode}$", re.I)).first
    if btn.count() > 0:
        btn.click(force=True, timeout=10000)
        page.wait_for_timeout(1500)


def extract_mode_items(page, mode: str):
    switch_mode(page, mode)

    cards = page.locator("a[href*='/value-list/'], [class*='card']")
    results = []

    for i in range(cards.count()):
        card = cards.nth(i)
        lines = [ln.strip() for ln in card.inner_text().splitlines() if ln.strip()]
        if len(lines) < 2:
            continue

        name = lines[0]
        slug = slugify(name)
        val_line = next(
            (ln for ln in lines[1:] if re.search(r"\d+(?:\.\d+)?\s*[KMB]", ln, re.I)),
            None,
        )
        value_num = parse_value(val_line) if val_line else None

        if mode == "permanent" and val_line is None:
            value_num = None

        demand_match = re.search(r"(\d{1,2})\s*/\s*10", "\n".join(lines))
        demand_score = int(demand_match.group(1)) if demand_match else None

        img = card.locator("img").first
        img_src = img.get_attribute("src") if img.count() > 0 else None

        results.append({
            "id": f"{slug}-{mode}",
            "slug": slug,
            "name": f"{name} (Permanent)" if mode == "permanent" else name,
            "mode": mode,
            "rarity": None,
            "category": "Fruits",
            "value": value_num,
            "displayValue": val_line if value_num is not None else None,
            "demandScore": demand_score,
            "demandLabel": None,
            "trend": None,
            "change7d": None,
            "wantCount": None,
            "haveCount": None,
            "updatedAt": None,
            "imageUrl": img_src,
        })
    return results


def validate_and_merge(regular_items, permanent_items):
    merged = {}
    for item in regular_items + permanent_items:
        item_id = item["id"]
        if item_id in merged:
            continue
        merged[item_id] = item

    items = list(merged.values())
    reg_count = sum(1 for x in items if x["mode"] == "regular")
    perm_count = sum(1 for x in items if x["mode"] == "permanent")
    perm_null = sum(1 for x in items if x["mode"] == "permanent" and x["value"] is None)

    print(
        f"Gate check -> total={len(items)}, regular={reg_count}, "
        f"permanent={perm_count}, permanent_null={perm_null}"
    )
    return items, reg_count, perm_count


def main():
    headless = os.getenv("HEADLESS", "true").lower() != "false"
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(4000)

        regular_items = extract_mode_items(page, "regular")
        permanent_items = extract_mode_items(page, "permanent")
        browser.close()

    items, reg_count, perm_count = validate_and_merge(regular_items, permanent_items)
    payload = {
        "source": URL,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "total": len(items),
            "regular": reg_count,
            "permanent": perm_count,
        },
        "items": items,
    }

    with open("values.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
