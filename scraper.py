BASE_URL = "https://bloxfruitsvalues.com"
BADGE_NAMES = {"overpaid", "stable", "declining", "hype", "underpaid", "fair"}


def normalize_url(src: str | None) -> str | None:
    if not src:
        return None
    if src.startswith("http://") or src.startswith("https://"):
        return src
    if src.startswith("/"):
        return f"{BASE_URL}{src}"
    return f"{BASE_URL}/{src}"


def extract_mode_items(page, mode: str):
    switch_mode(page, mode)

    # Sasarkan pautan/kad item yang ada nilai K/M/B dan bukan badge trend
    candidates = page.locator("a[href*='/value-list/']")
    results = []
    seen_slugs = set()

    for i in range(candidates.count()):
        card = candidates.nth(i)
        href = card.get_attribute("href") or ""
        if href.rstrip("/").endswith("/value-list"):
            continue

        lines = [ln.strip() for ln in card.inner_text().splitlines() if ln.strip()]
        if not lines:
            continue

        # Cari baris nama yang bukan badge trend/nilai/demand
        name = None
        for ln in lines:
            low = ln.lower()
            if low in BADGE_NAMES or re.search(r"\b\d+(?:\.\d+)?\s*[KMB]\b", ln, re.I) or "/10" in ln:
                continue
            if low.startswith("updated ") or "want" in low or "have" in low:
                continue
            name = ln
            break

        if not name:
            continue

        slug = slugify(name)
        if slug in seen_slugs:
            continue
        seen_slugs.add(slug)

        text_blob = "\n".join(lines)
        val_match = re.search(r"\b([0-9]+(?:\.[0-9]+)?\s*[KMB])\b", text_blob, re.I)
        display_val = val_match.group(1).upper() if val_match else None
        value_num = parse_value(display_val) if display_val else None

        trend_found = next((b.title() for b in BADGE_NAMES if re.search(rf"\b{b}\b", text_blob, re.I)), None)
        demand_match = re.search(r"(\d{1,2})\s*/\s*10", text_blob)
        demand_score = int(demand_match.group(1)) if demand_match else None

        img = card.locator("img").first
        img_src = normalize_url(img.get_attribute("src") if img.count() > 0 else None)

        results.append({
            "id": f"{slug}-{mode}",
            "slug": slug,
            "name": f"{name} (Permanent)" if mode == "permanent" else name,
            "mode": mode,
            "rarity": None,
            "category": "Fruits",
            "value": value_num,
            "displayValue": display_val,
            "demandScore": demand_score,
            "demandLabel": None,
            "trend": trend_found,
            "change7d": None,
            "wantCount": None,
            "haveCount": None,
            "updatedAt": None,
            "imageUrl": img_src,
        })

    return results
