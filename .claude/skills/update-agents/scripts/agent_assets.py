#!/usr/bin/env python3
"""Look up a Zenless Zone Zero agent on the Fandom wiki and build this repo's image set for it.

    agent_assets.py info  <wiki page>                      facts, ids and the images available
    agent_assets.py fetch <wiki page> --id N [options]     download and convert the images
    agent_assets.py grid  --id N --portrait K              preview with a grid, to choose a crop
    agent_assets.py crop  --id N --portrait K --x X --y Y  write the 384x384 profile image
    agent_assets.py faction <name> [--source hoyowiki]     download or replace one faction icon
    agent_assets.py check                                  validate List.json and every image

Run it from anywhere with `python3 -I`. Needs Pillow, cwebp and gif2webp (`brew install webp`).
"""

import argparse
import json
import re
import shutil
import site
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# `-I` hides packages installed for the current user, which is where Pillow often is.
sys.path.append(site.getusersitepackages())

REPO = Path(__file__).resolve().parents[4]
LIST = REPO / "Api/Agent/List.json"
ASSET = REPO / "Asset"
WORK = Path(tempfile.gettempdir()) / "zzz-agent-assets"
FANDOM = "https://zenless-zone-zero.fandom.com/api.php"
HOYOWIKI = "https://sg-wiki-api.hoyolab.com/hoyowiki/zzz/wapi/"
IMAGE_HOSTS = ("static.wikia.nocookie.net", ".hoyoverse.com")
PROFILE_SIZE = 384

# Fandom name -> id used by List.json and Asset/. Add a line here whenever a new id is created.
FACTIONS = {
    "Unknown Realm": 0,  # 未明界域: collaboration agents, which this repo lists without a faction
    "Cunning Hares": 1,
    "Victoria Housekeeping Co.": 2,
    "Belobog Heavy Industries": 3,
    "Obol Squad": 4,
    "Hollow Special Operations Section 6": 5,
    "Criminal Investigation Special Response Team": 6,
    "Sons of Calydon": 7,
    "Stars of Lyra": 8,
    "Defense Force - Silver Squad": 9,
    "Mockingbird": 10,
    "Yunkui Summit": 11,
    "Spook Shack": 12,
    "Krampus Compliance Authority": 13,
    "Angels of Delusion": 14,
    "Metropolitan Order Division": 15,
    "Phaethon": 16,
    "External Strategy Department": 17,
    "Covenant of Dayat": 18,
    "Airspace Patrol Department": 19,
    "Flint Workshop": 20,
    "Roscaelifer": 21,
}
WEEKLY_MATERIALS = {
    "Ferocious Grip": 100,
    "Living Drive": 101,
    "Finale Dance Shoes": 102,
    "Scarlet Engine": 103,
    "Sycophant's Refinement": 104,
    "Exuvia of Refinement": 105,
    "Crimson Miasma Spike": 106,
    "Clouded Crystalline Substance": 107,
    "Marrow-Draining Thorn": 108,
    "Timeworn Husk": 109,
    "Counterfeit Nucleus": 110,
    "Doomsday Blade": 111,
}
HDD = "Higher Dimensional Data: "
MATERIALS = {
    "Murderous Obituary": 150,
    "Crimson Awe": 151,
    "Ethereal Pursuit": 152,
    "Steel Malice": 153,
    "Destructive Advance": 154,
    "Falling Fist": 155,
    "Stealth Phantom": 156,
    "Thunderous Dragon": 157,
    "Mortal Cleave": 158,
    "Miasmic Elytron": 159,
    "Toxic Edge": 160,
    "Corrupted Dreamsteel": 161,
    "Spiked Corruption Core": 162,
    "Bloodstained Miasma Feather": 163,
    "Deep Erosion Circuit": 165,
    "Imitation Core": 166,
    "Tattered Dreamveil": 167,
}
# Wiki page -> id, for agents whose zh-tw name on the wiki is missing or is not the short name in
# List.json. Everyone else is matched by name.
KNOWN_IDS = {
    "Nekomiya Mana": 3,
    "Soldier 11": 11,
    "Alexandrina Sebastiane": 13,
    "Von Lycaon": 15,
    "Luciana de Montefio": 18,
    "Asaba Harumasa": 27,
    "Hoshimi Miyabi": 28,
    "Soldier 0 - Anby": 32,
    "Seed": 41,
    "Orphie Magnusson & Magus": 42,
    "Starlight - Billy Kid": 55,
    "Remielle Dan": 59,
}
# I-Rank is the wiki's own label for Pyrois, whom the app shows as an S-Rank agent.
RARITIES = {"S-Rank Agents": 5, "A-Rank Agents": 4, "I-Rank Agents": 5}
# The skill chip gives the base attribute even when the agent has a variant of it (Genesis Flare
# is Fire, Frost is Ice), and the base attribute is what the app understands.
CHIPS = {"Burn": "fire", "Freeze": "ice", "Shock": "electric", "Ether": "ether",
         "Physical": "physical", "Windbite": "wind", "Lumiflux": "lumiflux"}
SPECIALTIES = {"attack", "stun", "anomaly", "support", "defense", "rupture", "armorer"}


def request(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "Mozilla/5.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()


def fandom(**params):
    params.update(action="query", format="json", formatversion=2, redirects=1)
    return json.loads(request(FANDOM + "?" + urllib.parse.urlencode(params)))["query"]


def wiki_page(title):
    page = fandom(prop="revisions|categories", rvprop="content", rvslots="main", cllimit=500, titles=title)["pages"][0]
    if "revisions" not in page:
        sys.exit(f"ERROR: Fandom has no page named {title!r}")
    text = page["revisions"][0]["slots"]["main"]["content"]
    return page["title"], text, [c["title"].removeprefix("Category:") for c in page.get("categories", [])]


def field(text, name):
    match = re.search(rf"^\|\s*{re.escape(name)}\s*=[ \t]*(.*)$", text, re.M)
    return re.sub(r"<.*", "", match[1]).strip() if match else ""


def image_info(names):
    """File name -> {url, width, height, size}, or None for a file that does not exist."""
    query = fandom(prop="imageinfo", iiprop="size|url", titles="|".join("File:" + n for n in names))
    moved = {r["from"]: r["to"] for r in query.get("redirects", [])}
    found = {p["title"]: (p.get("imageinfo") or [None])[0] for p in query["pages"]}
    return {n: found.get(moved.get("File:" + n, "File:" + n)) for n in names}


def portraits(title, text):
    """Default art first, then its other forms, then each outfit in the same form order."""
    images = fandom(list="allimages", ailimit=200, aiprefix="Agent " + title + " ", aiprop="size|url")["allimages"]
    forms = [""] + re.findall(rf"Agent {re.escape(title)} \((.+?)\) Portrait", text)
    result = []
    for image in images:
        name = image["name"].replace("_", " ")
        match = re.fullmatch(rf"Agent {re.escape(title)} (?:\((.+?)\) )?(?:(.+) )?Portrait\.png", name)
        if match:
            form, outfit = match[1] or "", match[2] or ""
            order = forms.index(form) if form in forms else len(forms)
            result.append(((outfit, order, form), name, image))
    return [(name, image) for _, name, image in sorted(result, key=lambda r: r[0])]


def mindscapes(title, variant):
    """The two Mindscape files, plus the variants to choose from when the agent has several sets."""
    files = {key: f"Mindscape {title} {key.split('_')[1].title()}.png" for key in ("mindscape_partial", "mindscape_full")}
    if image_info(list(files.values()))[files["mindscape_full"]]:
        return files, []
    images = fandom(list="allimages", ailimit=50, aiprefix=f"Mindscape {title} (")["allimages"]
    names = [i["name"].replace("_", " ") for i in images]
    variants = [m[1] for n in names if (m := re.fullmatch(rf"Mindscape {re.escape(title)} \((.+)\) Full\.png", n))]
    if variants:
        if variant and variant not in variants:
            sys.exit(f"ERROR: --mindscape must be one of {variants}")
        chosen = variant or variants[0]
        files = {key: name.replace(title, f"{title} ({chosen})", 1) for key, name in files.items()}
    return files, variants


def lookup(page, mindscape=None):
    title, text, categories = wiki_page(page)
    enhanced = [c.removeprefix("Skills Enhanced with ") for c in categories if c.startswith("Skills Enhanced with ")]
    chips = {CHIPS[m[1]] for c in enhanced if (m := re.fullmatch(r"Basic (\w+) Chip", c)) and m[1] in CHIPS}
    special = [c for c in enhanced if not re.search(r"Denny|Chip$|Hamster Cage Pass", c)]
    material = next((c.removeprefix(HDD) for c in special if c.startswith(HDD)), None)
    weekly = next((c for c in special if not c.startswith(HDD)), None)
    specialty = next((m[1].lower() for c in categories if (m := re.fullmatch(r"(\w+) Specialty Agents", c))), None)
    engine = field(text, "w-engine")
    fixed, variants = mindscapes(title, mindscape)
    fixed["w_engine"] = f"W-Engine {engine} Signal Search.png"
    plain_engine = f"W-Engine {engine}.png"
    info = image_info([*fixed.values(), plain_engine])
    if not info[fixed["w_engine"]] and info[plain_engine]:  # most early and A-Rank W-Engines
        fixed["w_engine"] = plain_engine
    return {
        "title": title,
        "zht": field(text, "zht"),
        "release": field(text, "releaseDate"),
        "rarity": next((RARITIES[c] for c in categories if c in RARITIES), None),
        "specialty": specialty if specialty in SPECIALTIES else None,
        "attribute": chips.pop() if len(chips) == 1 else None,
        "wiki_attribute": [c for c in categories if c.endswith("Attribute Agents")],
        "faction": re.sub(r"\s*\(.*\)$", "", field(text, "faction")),
        "w_engine": engine,
        "material": material,
        "weekly_material": weekly,
        "portraits": portraits(title, text),
        "mindscape_variants": variants,
        "fixed": {key: (name, info[name]) for key, name in fixed.items()},
    }


def short_name(name):
    """The wiki's full zh-tw name as List.json shortens it: given name only, one spelling of 里."""
    return re.split(r"[・·]", name)[0].replace("裡", "里")


def load_agents():
    return json.loads(LIST.read_text(encoding="utf-8"))["agents"]


def listed(agent):
    """The agent's entry in List.json, or None."""
    agents, known, zht = load_agents(), KNOWN_IDS.get(agent["title"]), agent["zht"]
    if known:
        return next(a for a in agents if a["id"] == known)
    return next((a for a in agents if zht and a["name"] in (zht, short_name(zht))), None)


def describe_id(name, table):
    if not name:
        return "NOT FOUND on the wiki page"
    if name in table:
        return f"{table[name]}  ({name})"
    return f"NEW -> {max(table.values()) + 1}  ({name}) - add it to this script's table"


def cmd_info(args):
    agent = lookup(args.page)
    entry = listed(agent)
    print(f"{agent['title']} / {agent['zht'] or 'no zh-tw name on the wiki'}  released {agent['release']}")
    if entry:
        print(f"id               {entry['id']} (listed as {entry['name']})")
    else:
        print(f"id               NEW -> {max(a['id'] for a in load_agents()) + 1}")
        close = [f"{a['id']} {a['name']}" for a in load_agents() if short_name(a["name"]) in short_name(agent["zht"])]
        if close or not agent["zht"]:
            print("                 CHECK that it is really new:", ", ".join(close) or "the wiki has no zh-tw name to compare")
    for key in ("rarity", "specialty", "attribute"):
        print(f"{key:<16}", agent[key] or "NOT FOUND on the wiki page")
    print("wiki attribute  ", ", ".join(agent["wiki_attribute"]))
    print("faction_id      ", describe_id(agent["faction"], FACTIONS))
    print("material        ", describe_id(agent["material"], MATERIALS))
    print("weekly_material ", describe_id(agent["weekly_material"], WEEKLY_MATERIALS))
    print("w-engine        ", agent["w_engine"])
    print(f"portrait_count   {len(agent['portraits'])}")
    if entry:
        wiki = {**{k: agent[k] for k in ("rarity", "specialty", "attribute")},
                "faction_id": FACTIONS.get(agent["faction"]), "material": MATERIALS.get(agent["material"]),
                "weekly_material": WEEKLY_MATERIALS.get(agent["weekly_material"]),
                "portrait_count": len(agent["portraits"])}
        for key, value in wiki.items():
            if value != entry[key]:
                print(f"DIFFERENT        {key}: wiki {value}, List.json {entry[key]}")
    total = 0
    for index, (name, image) in enumerate(agent["portraits"]):
        total += image["size"]
        print(f"  portrait {index}: {name}  {image['width']}x{image['height']}  {image['size'] / 1e6:.1f} MB")
    for key, (name, image) in agent["fixed"].items():
        total += image["size"] if image else 0
        print(f"  {key}: {name}  " + (f"{image['width']}x{image['height']}  {image['size'] / 1e6:.1f} MB" if image else "MISSING"))
    if agent["mindscape_variants"]:
        print(f"CHOOSE           --mindscape, one of {agent['mindscape_variants']}")
    print(f"download size    {total / 1e6:.1f} MB")


def download(url, path):
    host = urllib.parse.urlparse(url).hostname or ""
    if not url.startswith("https://") or not (host == IMAGE_HOSTS[0] or host.endswith(IMAGE_HOSTS[1])):
        sys.exit(f"ERROR: refusing to download from {url}")
    if "wikia" in host:  # without this the CDN may answer with a re-compressed WebP
        url += "&format=original" if "?" in url else "?format=original"
    data = request(url)
    if not data.startswith((b"\x89PNG", b"GIF8")):
        sys.exit(f"ERROR: {url} is not a PNG or GIF")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def encode(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.read_bytes()[:3] == b"GIF":
        command = ["gif2webp", "-quiet", "-lossy", "-q", "90", "-mt", source, "-o", target]
    else:
        command = ["cwebp", "-quiet", "-q", "95", "-mt", source, "-o", target]
    subprocess.run(command, check=True)


def hoyowiki(path, language="zh-tw", body=None):
    headers = {"x-rpc-language": language, "x-rpc-wiki_app": "zzz", "Content-Type": "application/json",
               "Origin": "https://wiki.hoyolab.com", "Referer": "https://wiki.hoyolab.com/"}
    return json.loads(request(HOYOWIKI + path, json.dumps(body).encode() if body else None, headers))["data"]


def hoyowiki_icon(menu_id, zht):
    """Icon of the entry with this zh-tw name; menu 14 is materials, 22 is factions.

    Matched in zh-tw because new entries can be missing from the English list for weeks.
    """
    for number in range(1, 6):
        body = {"filters": [], "menu_id": menu_id, "page_num": number, "page_size": 50, "use_es": True}
        entries = hoyowiki("get_entry_page_list", body=body)["list"]
        for entry in entries:
            if zht and entry["name"] == zht:
                return entry["icon_url"]
        if len(entries) < 50:
            break
    return None


def official_faction_names(name):
    """The four names the app needs, from HoYoWiki's agent filter, or {} when it is not there."""
    names, value_id = {}, None
    for language in ("en-us", "zh-tw", "zh-cn", "ja-jp"):
        filters = hoyowiki("get_menu_filters?menu_id=8", language)["filters"]
        values = next(f["values"] for f in filters if f["key"] == "agent_faction")
        if language == "en-us":  # "Public Security: Metropolitan Order Division" and the like
            value_id = next((v["id"] for v in values if v["value"].split(": ")[-1] == name), None)
        names.update({language: v["value"] for v in values if value_id and v["id"] == value_id})
    return names


def material_url(name):
    """The animated icon: Fandom's GIF, or HoYoWiki's while Fandom does not have one yet."""
    filename = "Item " + name.replace(":", "") + ".gif"
    image = image_info([filename])[filename]
    if image:
        return image["url"]
    url = hoyowiki_icon("14", field(wiki_page(name)[1], "zht"))
    if not url:
        sys.exit(f"ERROR: no animated icon for {name} on Fandom or HoYoWiki")
    print(f"NOTE {name}: Fandom has no GIF yet, using HoYoWiki's, which may show a device frame")
    return url


def cmd_faction(args):
    if args.name not in FACTIONS:
        sys.exit(f"ERROR: {args.name!r} is not in FACTIONS, add it first")
    names = official_faction_names(args.name)
    print("official names:", names or "not on HoYoWiki")
    if args.source == "hoyowiki":
        url = hoyowiki_icon("22", names.get("zh-tw"))
    else:
        filename = f"Faction {args.name} Icon.png"
        url = (image_info([filename])[filename] or {}).get("url")
    if not url:
        sys.exit(f"ERROR: {args.source} has no icon for {args.name}")
    number = FACTIONS[args.name]
    source, target = WORK / f"faction-{number}.png", ASSET / f"Agent/Faction/Icon/{number}.webp"
    download(url, source)
    encode(source, target)
    print(target.relative_to(REPO), url)


def cmd_fetch(args):
    agent = lookup(args.page, args.mindscape)
    if agent["mindscape_variants"] and not args.mindscape:
        sys.exit(f"ERROR: pass --mindscape, one of {agent['mindscape_variants']}")
    entry = listed(agent)
    if entry and entry["id"] != args.id:
        sys.exit(f"ERROR: {agent['title']} is already listed as {entry['id']} {entry['name']}, not {args.id}")
    number, work = args.id, WORK / str(args.id)
    shutil.rmtree(work, ignore_errors=True)
    if not agent["portraits"]:
        sys.exit("ERROR: the wiki has no portrait yet")
    chosen = args.portraits if args.portraits is not None else range(len(agent["portraits"]))
    jobs = []
    for index, choice in enumerate(chosen):
        name = f"{number}.webp" if index == 0 else f"{number}-{index}.webp"
        jobs.append((agent["portraits"][choice][1]["url"], work / f"portrait-{index}.png", ASSET / "Agent/Portrait" / name))
    targets = {"mindscape_partial": "Agent/Mindscape/Partial", "mindscape_full": "Agent/Mindscape/Full",
               "w_engine": "W-Engine/Match-Agent"}
    missing = []
    for key, (name, image) in agent["fixed"].items():
        if image:
            jobs.append((image["url"], work / f"{key}.png", ASSET / targets[key] / f"{number}.webp"))
        else:
            missing.append(name)

    faction = FACTIONS.get(agent["faction"])
    icon = ASSET / f"Agent/Faction/Icon/{faction}.webp"
    if faction is not None and not icon.exists():
        name = f"Faction {agent['faction']} Icon.png"
        image = image_info([name])[name]
        if image:
            jobs.append((image["url"], work / "faction.png", icon))
        else:
            missing.append(name)
    for name, table, prefix in ((agent["material"], MATERIALS, HDD), (agent["weekly_material"], WEEKLY_MATERIALS, "")):
        target = ASSET / f"Material/{table.get(name)}.webp"
        if name in table and not target.exists():
            jobs.append((material_url(prefix + name), work / f"material-{table[name]}.gif", target))

    existing = [str(t.relative_to(REPO)) for _, _, t in jobs if t.exists()]
    if existing and not args.overwrite:
        sys.exit("ERROR: these already exist, pass --overwrite to replace them:\n  " + "\n  ".join(existing))
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda job: download(job[0], job[1]), jobs))
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda job: encode(job[1], job[2]), jobs))
    for _, source, target in jobs:
        print(f"{target.relative_to(REPO)}  {source.stat().st_size / 1e6:.2f} -> {target.stat().st_size / 1e6:.2f} MB")
    print(f"portrait_count = {len(chosen)}; originals kept in {work}")
    for name, table in ((agent["faction"], FACTIONS), (agent["material"], MATERIALS), (agent["weekly_material"], WEEKLY_MATERIALS)):
        if name not in table:
            missing.append(f"{name}: no id in this script's tables, so its image was skipped")
    for name in missing:
        print("MISSING", name)
    return 1 if missing else 0


def open_portrait(args):
    from PIL import Image

    path = WORK / str(args.id) / f"portrait-{args.portrait}.png"
    if not path.exists():
        name = f"{args.id}-{args.portrait}" if args.portrait else str(args.id)
        path = ASSET / f"Agent/Portrait/{name}.webp"
    return Image.open(path).convert("RGBA")


def cmd_grid(args):
    from PIL import Image, ImageDraw

    art = open_portrait(args)
    height = min(art.height, round(art.width * 0.9))
    canvas = Image.new("RGBA", (art.width, height), (90, 110, 140, 255))
    canvas.alpha_composite(art.crop((0, 0, art.width, height)))
    draw = ImageDraw.Draw(canvas)
    for step in range(0, max(canvas.size), 100):
        color = (255, 255, 0, 255) if step % 500 == 0 else (255, 255, 255, 110)
        draw.line([(step, 0), (step, height)], fill=color, width=2)
        draw.line([(0, step), (art.width, step)], fill=color, width=2)
        draw.text((step + 4, 4), str(step), fill="yellow", font_size=30)
        draw.text((4, step + 4), str(step), fill="yellow", font_size=30)
    output = WORK / str(args.id) / "grid.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output)
    print(output, f"{art.width}x{art.height}")


def cmd_crop(args):
    from PIL import Image

    art = open_portrait(args)
    if min(args.x, args.y) < 0 or args.x + args.size > art.width or args.y + args.size > art.height:
        sys.exit(f"ERROR: the crop leaves the {art.width}x{art.height} portrait")
    face = art.crop((args.x, args.y, args.x + args.size, args.y + args.size))
    if args.size != PROFILE_SIZE:
        face = face.resize((PROFILE_SIZE, PROFILE_SIZE), Image.LANCZOS)
    source = WORK / str(args.id) / "profile.png"
    source.parent.mkdir(parents=True, exist_ok=True)
    face.save(source)
    target = ASSET / f"Agent/Profile/{args.id}.webp"
    encode(source, target)
    print(target.relative_to(REPO))


def cmd_check(_):
    from PIL import Image

    raw = LIST.read_text(encoding="utf-8")
    data = json.loads(raw)
    agents, errors, warnings = data["agents"], [], []
    if json.dumps(data, ensure_ascii=False, indent=2) != raw.rstrip("\n"):
        errors.append("List.json is not 2-space indented UTF-8 like the rest of the file")
    ids = [a["id"] for a in agents]
    errors += [f"id {i} is used twice" for i in sorted({i for i in ids if ids.count(i) > 1})]
    keys = {"id", "name", "is_highlight", "rarity", "specialty", "attribute", "faction_id", "material",
            "weekly_material", "portrait_count"}
    for agent in agents:
        label = f"{agent.get('id')} {agent.get('name')}"
        if set(agent) != keys:
            errors.append(f"{label}: unexpected or missing keys {sorted(set(agent) ^ keys)}")
            continue
        number, count = agent["id"], agent["portrait_count"]
        if agent["specialty"] not in SPECIALTIES:
            errors.append(f"{label}: unknown specialty {agent['specialty']}")
        if agent["attribute"] not in CHIPS.values():
            errors.append(f"{label}: unknown attribute {agent['attribute']}")
        files = [f"Agent/Portrait/{number}"] + [f"Agent/Portrait/{number}-{k}" for k in range(1, count)]
        files += [f"Agent/Profile/{number}", f"Material/{agent['material']}", f"Material/{agent['weekly_material']}"]
        files += [f"Agent/Mindscape/{kind}/{number}" for kind in ("Partial", "Full")] + [f"W-Engine/Match-Agent/{number}"]
        files.append(f"Agent/Faction/Icon/{agent['faction_id']}")
        errors += [f"{label}: Asset/{f}.webp is missing" for f in files if not (ASSET / f"{f}.webp").exists()]
        if (ASSET / f"Agent/Portrait/{number}-{count}.webp").exists():
            errors.append(f"{label}: there are more portraits than portrait_count = {count}")
        profile = ASSET / f"Agent/Profile/{number}.webp"
        if profile.exists() and Image.open(profile).size != (PROFILE_SIZE, PROFILE_SIZE):
            warnings.append(f"{label}: the profile image is {Image.open(profile).size}, not 384x384")
    for line in warnings:
        print("WARN ", line)
    for line in errors:
        print("ERROR", line)
    print(f"{len(agents)} agents, {len(errors)} errors, highlighted: {[a['name'] for a in agents if a.get('is_highlight')]}")
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    info = commands.add_parser("info")
    info.add_argument("page")
    fetch = commands.add_parser("fetch")
    fetch.add_argument("page")
    fetch.add_argument("--id", type=int, required=True)
    fetch.add_argument("--portraits", type=lambda v: [int(i) for i in v.split(",")],
                       help="indexes from `info`, in the order to save them, e.g. 0,2,1 (default: all)")
    fetch.add_argument("--mindscape", help="which Mindscape set to use when `info` lists several")
    fetch.add_argument("--overwrite", action="store_true")
    for name in ("grid", "crop"):
        command = commands.add_parser(name)
        command.add_argument("--id", type=int, required=True)
        command.add_argument("--portrait", type=int, default=0, help="0 is <id>.webp, 1 is <id>-1.webp, ...")
        if name == "crop":
            command.add_argument("--x", type=int, required=True)
            command.add_argument("--y", type=int, required=True)
            command.add_argument("--size", type=int, default=PROFILE_SIZE)
    faction = commands.add_parser("faction")
    faction.add_argument("name", help="the English name, as in FACTIONS")
    faction.add_argument("--source", choices=("fandom", "hoyowiki"), default="fandom")
    commands.add_parser("check")
    args = parser.parse_args()
    return {"info": cmd_info, "fetch": cmd_fetch, "grid": cmd_grid, "crop": cmd_crop, "faction": cmd_faction,
            "check": cmd_check}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
