"""Illustrative property photos.

The dataset has no photographs, so each listing is shown with a licensed
photo stored locally in public/static/img/properties/ (served at
/static/img/properties/...). The license, author and source of every photo
are listed in data/image_credits.json and shown on the /credits page.

credits.json lives in data/, not public/, because the app reads it on every
page to assign photos: on Vercel, public/ is served by the CDN, while data/
is bundled with the Python function.

Matching rule: listings are grouped by property type and sorted by ID;
the first listing of a type gets that type's first photo, the second
gets the second, and so on. With at least as many photos as listings of
each type, no two listings share a photo. A listing always gets the same
photo, so the card and the analysis page match.
"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CREDITS_FILE = PROJECT_ROOT / "data" / "image_credits.json"
PHOTO_FOLDER = "img/properties"   # relative to the static folder (public/static)
PLACEHOLDER = "img/placeholder.svg"


def _type_key(value):
    """'Single Family' -> 'single-family' (the prefix used in photo file names)."""
    return str(value or "").strip().lower().replace(" ", "-")


def load_credits(path=CREDITS_FILE):
    path = Path(path)
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError):
        return []  # pages fall back to the placeholder image


def assign_photos(properties, credits):
    """Return {listing ID: static path of its photo}."""
    pools = {}
    for credit in credits:
        pools.setdefault(credit["property_type"], []).append(f"{PHOTO_FOLDER}/{credit['file']}")
    every_photo = [photo for pool in pools.values() for photo in pool]

    groups = {}
    for prop in properties:
        groups.setdefault(_type_key(prop.get("property_type")), []).append(prop)

    photos = {}
    for type_key, props in groups.items():
        pool = pools.get(type_key) or every_photo  # unknown type: use any photo
        for i, prop in enumerate(sorted(props, key=lambda p: str(p.get("id") or ""))):
            photos[str(prop.get("id") or "")] = pool[i % len(pool)] if pool else PLACEHOLDER
    return photos


# ----------------------------------------------------------------------
# License summary (always counted from credits.json, never typed by hand)
# ----------------------------------------------------------------------

def license_family(name):
    """'CC BY-SA 4.0' -> 'CC BY-SA' (the license without its version number)."""
    parts = str(name).split()
    if parts and parts[-1].replace(".", "").isdigit():
        parts = parts[:-1]
    return " ".join(parts)


def license_counts(credits):
    """[(license family, number of photos)], most common first."""
    counts = {}
    for credit in credits:
        family = license_family(credit.get("license", ""))
        counts[family] = counts.get(family, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def license_summary(credits):
    """'30 photos: 25 CC BY-SA, 3 CC0, 1 CC BY, 1 Public domain'"""
    parts = ", ".join(f"{n} {family}" for family, n in license_counts(credits))
    return f"{len(credits)} photos: {parts}"


def credits_markdown(credits):
    """The text of docs/IMAGE_CREDITS.md, generated from credits.json.

    Regenerate the file after changing photos:
        python -c "from app.images import write_credits_doc; write_credits_doc()"
    """
    lines = [
        "# Image credits", "",
        "The listings in `data/properties.json` are synthetic and contain no photographs.",
        "BrickWise shows each listing with an **illustrative** photo of a similar type of home.",
        "The photos do not show the listed properties.", "",
        f"**{license_summary(credits)}.** All come from [Wikimedia Commons](https://commons.wikimedia.org/)",
        "and were chosen only if their license allows reuse (CC0, public domain, CC BY or CC BY-SA).",
        "Each was resized to 960 px wide and recompressed for the web, and is displayed cropped.",
        "Photos under CC BY-SA remain under the same license.", "",
        "This file is generated from `data/image_credits.json`; the app shows the same list at `/credits`.",
        "The photos are in `public/static/img/properties/` and are served at `/static/img/properties/`.",
        "If a photo cannot load, `public/static/img/placeholder.svg` is shown instead.", "",
        "| File | Original | Author | License |", "|---|---|---|---|",
    ]
    for c in credits:
        license_text = f"[{c['license']}]({c['license_url']})" if c.get("license_url") else c["license"]
        title, author = c["title"].replace("|", "/"), c["author"].replace("|", "/")
        lines.append(f"| {c['file']} | [{title}]({c['source_url']}) | {author} | {license_text} |")
    return "\n".join(lines) + "\n"


def write_credits_doc():
    credits = load_credits()
    (PROJECT_ROOT / "docs" / "IMAGE_CREDITS.md").write_text(credits_markdown(credits), encoding="utf-8")
