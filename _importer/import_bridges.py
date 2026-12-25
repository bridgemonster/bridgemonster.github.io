#!/usr/bin/env python3
"""Turn new Instagram and Facebook posts into bridge posts for the site.

Reads posts through Meta's Graph API, works out the bridge and its location
from the caption, looks up similar bridges on Wikidata, and writes one Markdown
file per bridge to _posts/. Captions are used as written. See README.md.
"""

import argparse
import html
import io
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEEN_FILE = Path("_importer/seen.json")
GRAPH = "https://graph.facebook.com/v27.0"
USER_AGENT = "bridge-post-importer/1.0"
MAX_PHOTOS = 6
MAX_SUMMARY = 60000  # GitHub allows 65536 characters in a pull request description
SIMILAR_COUNT = 5

# Bridge types: label, Wikidata id. The first one named in a caption wins, so
# structural types come before what a bridge carries.
TYPES = {
    "suspension bridge": "Q12570",
    "cable-stayed bridge": "Q158555",
    "extradosed bridge": "Q1385169",
    "cantilever bridge": "Q1429218",
    "bascule bridge": "Q911663",
    "swing bridge": "Q950431",
    "covered bridge": "Q1825472",
    "arch bridge": "Q158438",
    "truss bridge": "Q158218",
    "box girder bridge": "Q1735471",
    "girder bridge": "Q1055465",
    "beam bridge": "Q158626",
    "viaduct": "Q181348",
    "footbridge": "Q1068842",
    "road bridge": "Q537127",
}

# Wikidata properties that give a reference link for one bridge.
REFERENCE_LINKS = {
    "P856": ("Official website", "{}"),
    "P454": ("Structurae entry", "https://structurae.net/structures/{}"),
    "P1216": ("Historic England listing", "https://historicengland.org.uk/listing/the-list/list-entry/{}"),
    "P649": ("US National Register of Historic Places", "https://npgallery.nps.gov/AssetDetail/NRIS/{}"),
    "P757": ("UNESCO World Heritage listing", "https://whc.unesco.org/en/list/{}"),
}

KIND = r"(?:Bridge|Footbridge|Viaduct|Aqueduct|Overpass|Flyover|Causeway)"
CAP = r"[A-ZÀ-ÖØ-Þ][\w'’\-]*"
NAME = re.compile(
    rf"\b{KIND} [A-Z]*\d+[A-Z]?\b"
    rf"|\b{CAP}(?: (?:{CAP}|\d+\w*|of|the|de|and|&)){{0,5}} {KIND}\b"
    rf"|\b(?:Pont|Ponte|Puente)(?: (?:{CAP}|de|du|des|la|le|di|del|dei|della)){{1,5}}"
)
POINT = re.compile(r"(-?\d{1,2}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})(?!\d)")
CREDIT = re.compile(r"(?:^\s*[📷📸🎥]\ufe0f?\s*(?=\w[^|\n]*\|)|photo credit:\s*)([^|\n]+)", re.I | re.M)
MONTHS = ("January February March April May June July August September "
          "October November December").split()


# --- HTTP -------------------------------------------------------------------

_last_call = {}


def fetch(url, params=None, token=None, raw=False):
    """GET a URL, at most one request a second per host, retrying when busy."""
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = "Bearer " + token
    host = urllib.parse.urlsplit(url).netloc
    for attempt in range(4):
        time.sleep(max(0, _last_call.get(host, 0) + 1.1 - time.monotonic()))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
                body = response.read()
            if raw:
                return body
            data = json.loads(body)
            if not (isinstance(data, dict) and "error" in data):
                return data
            if attempt == 3:  # Wikidata reports being busy as a normal reply with an error in it
                raise RuntimeError(f"{host} answered with an error: {str(data['error'])[:300]}")
            time.sleep(5 * (attempt + 1))
        except urllib.error.HTTPError as error:
            if error.code not in (429, 502, 503, 504) or attempt == 3:
                detail = error.read().decode("utf-8", "replace")[:300]
                raise RuntimeError(f"{host} answered {error.code}: {detail}") from None
            time.sleep(5 * (attempt + 1))
        finally:
            _last_call[host] = time.monotonic()


# --- Reading posts ----------------------------------------------------------

def graph_list(path, fields, token):
    params = {"fields": fields, "limit": 50}
    while True:
        page = fetch(f"{GRAPH}/{path}", params, token)
        yield from page.get("data", [])
        paging = page.get("paging", {})
        if "next" not in paging:
            return
        params["after"] = paging["cursors"]["after"]


def instagram_posts(page_id, token):
    account = fetch(f"{GRAPH}/{page_id}", {"fields": "instagram_business_account"}, token)
    if "instagram_business_account" not in account:
        print("::warning::No Business or Creator Instagram account is linked to the Facebook Page, "
              "so only Facebook posts were read.")
        return
    part = "media_type,media_url,thumbnail_url"
    fields = f"id,caption,permalink,timestamp,{part},children{{{part}}}"
    for item in graph_list(account["instagram_business_account"]["id"] + "/media", fields, token):
        media = item.get("children", {}).get("data") or [item]
        photos = [m.get("thumbnail_url") if m.get("media_type") == "VIDEO" else m.get("media_url") for m in media]
        shortcode = re.search(r"/(?:p|reel|tv)/([\w-]+)", item["permalink"]).group(1)
        yield {"key": "instagram:" + shortcode, "platform": "instagram", "url": item["permalink"],
               "time": item["timestamp"], "caption": item.get("caption", ""), "photos": [p for p in photos if p]}


def facebook_posts(page_id, token):
    fields = "id,message,created_time,permalink_url,full_picture,attachments{media,subattachments}"
    for item in graph_list(page_id + "/posts", fields, token):
        photos = []
        for attachment in item.get("attachments", {}).get("data", []):
            for part in attachment.get("subattachments", {}).get("data") or [attachment]:
                photos.append(part.get("media", {}).get("image", {}).get("src"))
        photos = [p for p in photos if p] or [p for p in [item.get("full_picture")] if p]
        if item.get("message"):
            yield {"key": "facebook:" + item["id"], "platform": "facebook", "url": item["permalink_url"],
                   "time": item["created_time"], "caption": item["message"], "photos": photos}


def all_posts(page_id, token):
    """Facebook posts, plus Instagram ones when the token is allowed to read them."""
    posts = list(facebook_posts(page_id, token))
    try:
        posts += instagram_posts(page_id, token)
    except RuntimeError as error:
        print(f"::warning::Instagram could not be read, so only Facebook posts were: {error}")
    return posts


# --- Understanding captions ---------------------------------------------------

def parse_caption(caption):
    """Split a caption into its text, tags and credit, and find the bridge."""
    lines, tags, credit, pin = [], [], None, None
    for line in unicodedata.normalize("NFC", caption).splitlines():
        line = line.strip()
        if re.fullmatch(r"(?:#\w+[\s,]*)+", line):
            tags += re.findall(r"#(\w+)", line)
        elif match := re.match(r"photos? by:?\s*(.+)", line, re.I):
            credit = match.group(1).rstrip(" .")
        elif line.startswith("📍"):
            pin = line.lstrip("📍\ufe0f ").rstrip(" .")
        else:
            lines.append(line)
    if not credit and (match := CREDIT.search(caption)):  # such as "📷 Ida Phang (@ida) | Feb 2025 | 📍 4.8862, 115.0835"
        credit = re.sub(r"\s*\(@[^)]*\)", "", match.group(1)).strip(" .") or None
    points = [(float(a), float(b)) for a, b in POINT.findall(caption) if abs(float(a)) <= 90 and abs(float(b)) <= 180]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

    name = native = place = None
    match = NAME.search(text)
    if match:
        name = re.sub(r"^(?:The|A|An|This) ", "", match.group())
        rest = text[match.end():]
        bracket = re.match(r"\s*[（(]([^()（）]*)[)）]", rest)
        if bracket:
            if re.search(r"[^\x00-\u024f]", bracket.group(1)):
                native = bracket.group(1).strip()
            rest = rest[bracket.end():]
        if after := re.match(rf",\s*({CAP}[^.;:!?\n]*)", rest):
            place = after.group(1).strip()
        else:
            for found in re.finditer(rf"\bin ((?:{CAP}(?:,? |\b))+)", rest):
                if found.group(1).split()[0] not in MONTHS:
                    place = found.group(1).strip(" ,")
                    break
    if pin:
        first, _, rest = pin.partition(",")
        if re.search(KIND, first) or NAME.search(first):
            name, place = first.strip(), rest.strip() or place
        else:
            place = pin

    squashed = re.sub(r"[\s-]", "", (caption + " " + (name or "")).lower())
    kind = next((t for t in TYPES if re.sub(r"[\s-]", "", t) in squashed), None)
    if not kind and "pedestrianbridge" in squashed:
        kind = "footbridge"
    title = name or re.split(r"[.!?\n]", text)[0][:70].strip() or "Bridge"
    return {"text": text, "tags": tags, "credit": credit, "name": name, "native": native,
            "place": place, "type": kind, "title": title, "point": points[-1] if points else None}


# --- Finding the bridge -------------------------------------------------------

def distance_km(a, b):
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def geocode(query):
    results = fetch("https://nominatim.openstreetmap.org/search",
                    {"q": query, "format": "jsonv2", "limit": 1, "addressdetails": 1, "accept-language": "en"})
    return describe(results[0]) if results else None


def reverse_geocode(point):
    result = fetch("https://nominatim.openstreetmap.org/reverse",
                   {"lat": point[0], "lon": point[1], "format": "jsonv2", "zoom": 12, "accept-language": "en"})
    return {**describe(result), "point": point}


def describe(result):
    address = result["address"]
    region = address.get("ISO3166-2-lvl3", "")
    country, code = address.get("country"), address.get("country_code")
    if region in ("CN-HK", "CN-MO"):
        country, code = {"CN-HK": ("Hong Kong", "hk"), "CN-MO": ("Macau", "mo")}[region]
    city = next((address[k] for k in ("city", "town", "village", "county", "state") if k in address), None)
    return {"point": (float(result["lat"]), float(result["lon"])), "city": city, "country": country, "code": code}


def locate(info):
    """Return (location, approximate). Coordinates in the caption win, then the bridge itself, then its town."""
    if info["point"]:
        try:
            return reverse_geocode(info["point"]), False
        except (RuntimeError, OSError, LookupError):  # still worth a pin without the name of the town
            return {"point": info["point"], "city": None, "country": None, "code": None}, False
    town = geocode(info["place"]) if info["place"] else None
    queries = [info["native"]]
    if info["name"] and info["place"]:
        queries.append(f"{info['name']}, {info['place']}")
    for query in filter(None, queries):
        found = geocode(query)
        if found and (not town or distance_km(found["point"], town["point"]) < 60):
            if town:  # a bridge's own address often names a district, not the city
                found["city"] = town["city"]
            return found, False
    return town, True


def claim_values(entity, prop):
    values = [c["mainsnak"].get("datavalue", {}).get("value") for c in entity.get("claims", {}).get(prop, [])]
    return [v["id"] if isinstance(v, dict) and "id" in v else v for v in values if v]


def find_on_wikidata(info, location, approximate):
    """Find the Wikidata entry for a bridge by name, checked against its location."""
    if not info["name"] or not location:
        return None
    ids = []
    for query in filter(None, (info["native"], info["name"])):
        found = fetch("https://www.wikidata.org/w/api.php", {"action": "wbsearchentities", "search": query,
                      "language": "en", "uselang": "en", "limit": 10, "format": "json"})
        ids += [r["id"] for r in found["search"] if r["id"] not in ids]
    if not ids:
        return None
    entities = fetch("https://www.wikidata.org/w/api.php", {
        "action": "wbgetentities", "ids": "|".join(ids[:20]), "format": "json",
        "props": "labels|descriptions|claims|sitelinks", "languages": "en", "sitefilter": "enwiki"})["entities"]
    best, best_km = None, 40 if approximate else 3
    for entity in entities.values():
        about = entity.get("descriptions", {}).get("en", {}).get("value", "").lower()
        is_bridge = set(claim_values(entity, "P31")) & {"Q12280", *TYPES.values()} or re.search(
            r"bridge|viaduct|aqueduct", about)
        for point in claim_values(entity, "P625"):
            km = distance_km(location["point"], (point["latitude"], point["longitude"]))
            if is_bridge and km < best_km:
                best, best_km = entity, km
    return best


# --- Similar bridges and references -------------------------------------------

def sparql(where, order):
    query = f"""SELECT ?b (SAMPLE(?label) AS ?name) (SAMPLE(?page) AS ?url) (MAX(?n) AS ?links)
      (GROUP_CONCAT(DISTINCT ?t) AS ?types) (MIN(?d) AS ?km) (SAMPLE(?by) AS ?designer) WHERE {{
      {where}
      ?b wdt:P31 ?t; wikibase:sitelinks ?n; rdfs:label ?label. FILTER(LANG(?label) = "en")
      ?page schema:about ?b; schema:isPartOf <https://en.wikipedia.org/>.
    }} GROUP BY ?b ORDER BY {order} LIMIT 25"""
    rows = fetch("https://query.wikidata.org/sparql", {"query": query, "format": "json"})["results"]["bindings"]
    return [{key: cell["value"] for key, cell in row.items()} for row in rows]


def similar_bridges(kind, location, entity, seed):
    """Pick a few bridges: same designer, then nearby, then well known of the same type."""
    own = entity["id"] if entity else None
    picks = []

    def add(rows, limit, why):
        for row in rows:
            qid = row["b"].rsplit("/", 1)[1]
            if limit and len(picks) < SIMILAR_COUNT and qid != own and qid not in [p["wikidata"] for p in picks]:
                picks.append({"name": row["name"], "wikidata": qid, "url": row["url"], "why": why(row)})
                limit -= 1

    designers = (claim_values(entity, "P631") + claim_values(entity, "P84")) if entity else []
    if designers:
        values = " ".join("wd:" + d for d in designers)
        add(sparql(f"""VALUES ?who {{ {values} }} ?b wdt:P84|wdt:P631 ?who; wdt:P31/wdt:P279* wd:Q12280.
                       ?who rdfs:label ?by. FILTER(LANG(?by) = "en")""", "DESC(?links)"),
            2, lambda row: "also by " + row["designer"])
    if location:
        lat, lng = location["point"]
        rows = sparql(f"""SERVICE wikibase:around {{ ?b wdt:P625 ?c.
              bd:serviceParam wikibase:center "Point({lng} {lat})"^^geo:wktLiteral;
              wikibase:radius "50"; wikibase:distance ?d. }}
            ?b wdt:P31/wdt:P279* wd:Q12280.""", "DESC(?links)")
        if kind:  # same type first; the sort keeps the best-known order within each group
            rows.sort(key=lambda row: TYPES[kind] not in [t.rsplit("/", 1)[1] for t in row["types"].split()])
        add(rows, 3, lambda row: f"{max(1, round(float(row['km'])))} km away")
    if kind:
        rows = sparql(f"?b wdt:P31 wd:{TYPES[kind]}. FILTER(?n > 7)", "DESC(?links)")
        # Start at a different place per bridge, so posts do not all list the same ones.
        start = zlib.crc32(seed.encode()) % max(1, len(rows))
        add(rows[start:] + rows[:start], SIMILAR_COUNT, lambda row: f"well-known {kind}")
    return picks


def bridge_references(entity):
    references = []
    if entity:
        if page := entity.get("sitelinks", {}).get("enwiki"):
            url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_"))
            references.append({"title": f"{page['title']} (Wikipedia)", "url": url})
        for prop, (title, pattern) in REFERENCE_LINKS.items():
            for value in claim_values(entity, prop)[:1]:
                references.append({"title": title, "url": pattern.format(value)})
    return references


# --- Writing posts --------------------------------------------------------------

def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-") or "bridge"


def caption_markdown(text):
    """Keep a caption as written: no Markdown, HTML or Liquid in it takes effect."""
    text = html.escape(text, quote=False)
    text = re.sub(r"([\\`*_\[\]#|~])", r"\\\1", text)
    text = text.replace("{", "&#123;").replace("}", "&#125;")
    text = re.sub(r"(?m)^(\d+)\.", r"\1\\.", text)
    text = re.sub(r"(?m)^([-+=:])", r"\\\1", text)
    return re.sub(r"(?<!\n)\n(?!\n)", "  \n", text)


def save_photos(urls, slug, root):
    from PIL import Image, ImageOps
    folder = root / "images/bridges"
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for number, url in enumerate(urls[:MAX_PHOTOS], 1):
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(fetch(url, raw=True)))).convert("RGB")
        image.thumbnail((1600, 1600))
        path = folder / f"{slug}-{number}.jpg"
        image.save(path, quality=82, optimize=True)
        paths.append("/" + path.relative_to(root).as_posix())
    return paths


def front_matter(fields):
    """YAML front matter. JSON values are valid YAML, one list item per line."""
    lines = ["---"]
    for key, value in fields.items():
        if isinstance(value, list) and value:
            lines.append(f"{key}:")
            lines += ["  - " + json.dumps(item, ensure_ascii=False) for item in value]
        elif isinstance(value, dict):
            lines.append(f"{key}:")
            lines += [f"  {k}: {json.dumps(v, ensure_ascii=False)}" for k, v in value.items() if v is not None]
        elif value is not None:
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    return "\n".join(lines + ["---", ""])


def post_files(root):
    return sorted((root / "_posts").glob("*.md"))


def opening(markdown):
    """The first letters of a caption, to recognise it again after its post was given a new title."""
    return re.sub(r"[\W_]+", "", markdown)[:80]


def same_bridge_file(post, slug, text, root):
    """An existing post from another platform within two weeks, with the same caption or else the same title."""
    day = datetime.fromisoformat(post["time"][:10])
    start, same_title = opening(caption_markdown(text)), None
    for path in post_files(root):
        if abs((datetime.fromisoformat(path.stem[:10]) - day).days) > 14:
            continue
        content = path.read_text(encoding="utf-8")
        if f'"platform": "{post["platform"]}"' in content:
            continue
        if len(start) >= 20 and opening(content.split("\n---\n", 1)[-1]) == start:
            return path
        if re.fullmatch(rf"{re.escape(slug)}(?:-\d+)?", path.stem[11:]):
            same_title = same_title or path
    return same_title


def fill_photos(path, post, root):
    """Add photos to a post that has none. Returns True if it changed."""
    text = path.read_text(encoding="utf-8")
    if "\nphotos: []\n" not in text or not post["photos"]:
        return False
    photos = save_photos(post["photos"], path.stem, root)
    lines = "\n".join("  - " + json.dumps(p) for p in photos)
    path.write_text(text.replace("\nphotos: []\n", f"\nphotos:\n{lines}\n", 1), encoding="utf-8")
    return True


def import_post(post, root):
    """Write or update the file for one post. Returns a line for the pull request."""
    info = parse_caption(post["caption"])
    slug = slugify(info["title"])
    source = {"platform": post["platform"], "url": post["url"]}

    if existing := same_bridge_file(post, slug, info["text"], root):
        text = existing.read_text(encoding="utf-8")
        line = "  - " + json.dumps(source, ensure_ascii=False)
        existing.write_text(text.replace("\nsources:\n", f"\nsources:\n{line}\n", 1), encoding="utf-8")
        fill_photos(existing, post, root)
        return f"- **{info['title']}**: added the {post['platform'].capitalize()} link to `{existing.name}`"

    notes = []
    location, approximate, entity, similar = None, True, None, []
    try:
        location, approximate = locate(info)
        entity = find_on_wikidata(info, location, approximate)
        if entity and approximate:
            point = claim_values(entity, "P625")[0]
            location["point"], approximate = (point["latitude"], point["longitude"]), False
        if entity and not info["type"]:
            kinds = claim_values(entity, "P31")
            info["type"] = next((t for t, qid in TYPES.items() if qid in kinds), None)
        similar = similar_bridges(info["type"], location, entity, slug)
    except (RuntimeError, OSError, ValueError, LookupError, TypeError) as error:
        # A lookup service is down or sent something unexpected: keep the post, flag it.
        notes.append(f"a lookup failed ({error!r:.200})")

    # The date is not part of a post's web address, so the rest of the name must be unique.
    taken = {path.stem[11:] for path in post_files(root)}
    unique, number = slug, 2
    while unique in taken:
        unique, number = f"{slug}-{number}", number + 1
    stem = f"{post['time'][:10]}-{unique}"

    bridge = {"name": info["name"], "native_name": info["native"], "type": info["type"]}
    if location:
        town = "" if info["point"] else (info["place"] or "").split(",")[0].strip()
        parts = [p for p in (town, location["city"], location["country"]) if p]
        bridge.update(place=", ".join(dict.fromkeys(parts)), country=location["country"],
                      country_code=location["code"], lat=round(location["point"][0], 6),
                      lng=round(location["point"][1], 6), approximate=approximate)
    if entity:
        bridge["wikidata"] = entity["id"]
    photos = []
    try:
        photos = save_photos(post["photos"], stem, root)
    except (RuntimeError, OSError) as error:
        notes.append(f"photo download failed ({error})")
    fields = {
        "layout": "bridge", "title": info["title"], "date": post["time"][:10], "categories": ["bridges"],
        "tags": info["tags"], "related": False, "read_time": False,
        "header": {"teaser": photos[0].removeprefix("/images/")} if photos else None,
        "bridge": bridge, "photo_credit": info["credit"], "photos": photos, "sources": [source],
        "similar": similar, "references": bridge_references(entity),
    }
    path = root / f"_posts/{stem}.md"
    path.parent.mkdir(exist_ok=True)
    path.write_text(front_matter(fields) + "\n" + caption_markdown(info["text"]) + "\n", encoding="utf-8")

    if not info["name"]:
        notes.append("no bridge name found in the caption, check the title")
    if not location:
        notes.append("**no location found**, so it is not on the map: add `lat` and `lng`")
    elif approximate:
        notes.append(f"location is only approximate ({bridge['place']}): correct `lat` and `lng`")
    if not photos:
        notes.append("no photo")
    return f"- **{info['title']}** (`{path.name}`): " + ("; ".join(notes) or f"pinned at {bridge['place']}")


def run(posts, root, limit):
    """Import unseen posts, oldest first, so a backlog arrives over several days."""
    seen_path = root / SEEN_FILE
    seen = json.loads(seen_path.read_text()) if seen_path.exists() else []
    report = []
    try:
        for post in sorted(posts, key=lambda p: p["time"]):
            if post["key"] in seen:
                continue
            if len(report) >= limit:
                break
            by_hand = next((p for p in post_files(root)
                            if post["key"].split(":")[1] in p.read_text(encoding="utf-8")), None)
            if by_hand:
                if fill_photos(by_hand, post, root):
                    report.append(f"- `{by_hand.name}`: added photos")
            else:
                try:
                    report.append(import_post(post, root))
                except Exception as error:  # one bad post must not lose the others; it is tried again next time
                    print(f"::warning::Skipped {post['url']}: {error!r}")
                    report.append(f"- **Skipped** {post['url']}: {error!r:.200}")
                    continue
            seen.append(post["key"])
    finally:
        seen_path.parent.mkdir(exist_ok=True)
        seen_path.write_text(json.dumps(seen, indent=0) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--summary", type=Path, help="write a summary for the pull request here")
    parser.add_argument("--limit", type=int, default=15, help="most posts to import in one run")
    parser.add_argument("--from-json", type=Path, help="read posts from a file instead of the API (for testing)")
    parser.add_argument("--root", type=Path, default=ROOT, help="site folder")
    args = parser.parse_args()

    if args.from_json:
        posts = json.loads(args.from_json.read_text(encoding="utf-8"))
    else:
        page_id, token = os.environ.get("META_PAGE_ID"), os.environ.get("META_PAGE_TOKEN")
        if not page_id or not token:
            sys.exit("Set META_PAGE_ID and META_PAGE_TOKEN. See _importer/README.md.")
        posts = all_posts(page_id, token)

    report = run(posts, args.root, args.limit)
    summary = "\n".join(report) or "No new posts."
    print(summary)
    if args.summary:
        if len(summary) > MAX_SUMMARY:
            summary = summary[:MAX_SUMMARY].rsplit("\n", 1)[0] + "\n\nThe rest of the list is in the workflow log."
        args.summary.write_text(summary + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
