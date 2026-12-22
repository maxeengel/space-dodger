#!/usr/bin/env python3
"""App Store Connect uploader for Astro Dodger Maxe. Standard library + openssl only.

  asc.py check                     read-only: test key, show app, version, builds, localizations
  asc.py metadata    [--apply]     name, subtitle, description, keywords, URLs (no + en-GB)
  asc.py screenshots [--apply] [--replace]
  asc.py creative    [--apply] [--replace]   product page header + search results image

Without --apply nothing is changed. Never submits for review.
Config (keep OUTSIDE the repo): ~/.appstoreconnect/astro-dodger.json
  {"key_id": "...", "issuer_id": "...", "key_path": "/path/AuthKey_XXXX.p8"}
"""
import argparse, base64, json, os, struct, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

APP_ID, BUNDLE_ID = "6820643965", "com.mortenpunnerud.iosapp"
HOST = "https://api.appstoreconnect.apple.com"
HERE = Path(__file__).resolve().parent
CONFIG = Path.home() / ".appstoreconnect/astro-dodger.json"
LOCALES = ("en-GB", "no")
EDITABLE = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "INVALID_BINARY"}
_tok = (None, 0)


def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def der_to_raw(der):
    """ECDSA DER signature -> 64 byte r||s, as JWT ES256 needs."""
    i, out = 2, b""
    for _ in range(2):
        assert der[i] == 2
        n = der[i + 1]
        out += der[i + 2:i + 2 + n].lstrip(b"\0").rjust(32, b"\0")
        i += 2 + n
    return out


def make_token(cfg):
    now = int(time.time())
    msg = ".".join(b64(json.dumps(p).encode()) for p in (
        {"alg": "ES256", "kid": cfg["key_id"], "typ": "JWT"},
        {"iss": cfg["issuer_id"], "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"}))
    sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", os.path.expanduser(cfg["key_path"])],
                         input=msg.encode(), capture_output=True, check=True).stdout
    return msg + "." + b64(der_to_raw(sig))


def token():
    global _tok
    if time.time() > _tok[1]:
        if not CONFIG.exists(): sys.exit(f"Missing {CONFIG}\n{__doc__}")
        _tok = (make_token(json.loads(CONFIG.read_text())), time.time() + 600)
    return _tok[0]


def api(method, path, body=None):
    url = path if path.startswith(HOST + "/") else HOST + path
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + token(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
            return json.loads(data) if data else {}
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {url} -> {e.code}\n{e.read().decode()}")


def get_all(path):
    out = []
    while path:
        r = api("GET", path)
        out += r["data"]
        path = r.get("links", {}).get("next")
    return out


def put_chunk(op, blob):
    req = urllib.request.Request(op["url"], method=op["method"], data=blob[op["offset"]:op["offset"] + op["length"]],
                                 headers={h["name"]: h["value"] for h in op["requestHeaders"]})
    with urllib.request.urlopen(req, timeout=300): pass


def res(type_, id_=None, attrs=None, **rels):
    d = {"type": type_}
    if id_: d["id"] = id_
    if attrs: d["attributes"] = attrs
    if rels: d["relationships"] = {k: {"data": v} for k, v in rels.items()}
    return {"data": d}


def ref(type_, id_): return {"type": type_, "id": id_}
def state(o): return o["attributes"].get("appVersionState") or o["attributes"].get("state") or o["attributes"].get("appStoreState")


def editable(items, what):
    for i in items:
        if state(i) in EDITABLE: return i
    sys.exit(f"No editable {what}. States: {[state(i) for i in items]}")


def version(): return editable(get_all(f"/v1/apps/{APP_ID}/appStoreVersions?filter[platform]=IOS"), "iOS version")


def by_locale(path): return {x["attributes"]["locale"]: x for x in get_all(path)}


def meta(loc):
    d = HERE / "metadata" / loc
    m = {f.stem: f.read_text().strip() for f in d.glob("*.txt")}
    for k, lim in dict(name=30, subtitle=30, keywords=100, promotional_text=170, description=4000).items():
        if not 0 < len(m[k]) <= lim: sys.exit(f"{loc}/{k}: {len(m[k])} characters, limit {lim}")
    return m


def cmd_check(_):
    app = api("GET", f"/v1/apps/{APP_ID}")["data"]["attributes"]
    print(f"App: {app['name']} ({app['bundleId']}), primary language {app['primaryLocale']}")
    if app["bundleId"] != BUNDLE_ID: sys.exit("Unexpected bundle id")
    for v in get_all(f"/v1/apps/{APP_ID}/appStoreVersions"):
        locs = by_locale(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations")
        print(f"Version {v['attributes']['versionString']} {v['attributes']['platform']}: {state(v)}, languages {sorted(locs)}")
    for b in api("GET", f"/v1/builds?filter[app]={APP_ID}&sort=-uploadedDate&limit=5")["data"]:
        print(f"Build {b['attributes']['version']}: {b['attributes']['processingState']}, uploaded {b['attributes']['uploadedDate']}")


def sync(type_, existing, loc, want, parent, apply):
    cur = existing.get(loc)
    diff = {k: v for k, v in want.items() if not cur or cur["attributes"].get(k) != v}
    print(f"  {type_} {loc}: " + (("update " if cur else "create ") + ", ".join(diff) if diff else "unchanged"))
    if not (diff and apply): return
    if cur: api("PATCH", f"/v1/{type_}/{cur['id']}", res(type_, cur["id"], diff))
    else: api("POST", f"/v1/{type_}", res(type_, None, {"locale": loc, **want}, **parent))


def cmd_metadata(a):
    v = version()
    info = editable(get_all(f"/v1/apps/{APP_ID}/appInfos"), "app info")
    # Localizations of either kind may be created together by Apple, so re-read before each write.
    for loc in LOCALES:
        m = meta(loc)
        sync("appInfoLocalizations", by_locale(f"/v1/appInfos/{info['id']}/appInfoLocalizations"), loc,
             {"name": m["name"], "subtitle": m["subtitle"], "privacyPolicyUrl": m["privacy_url"]},
             {"appInfo": ref("appInfos", info["id"])}, a.apply)
        sync("appStoreVersionLocalizations", by_locale(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations"), loc,
             {"description": m["description"], "keywords": m["keywords"], "promotionalText": m["promotional_text"],
              "supportUrl": m["support_url"], "marketingUrl": m["marketing_url"]},
             {"appStoreVersion": ref("appStoreVersions", v["id"])}, a.apply)


def png_size(p): return struct.unpack(">II", p.read_bytes()[16:24])


def strings(o):
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for k, v in o.items(): yield k; yield from strings(v)
    elif isinstance(o, list):
        for v in o: yield from strings(v)


def find_group(cat, dev, size):
    """Placement group that accepts this exact size, read from Apple's live catalog."""
    specs = {s["specId"] for s in cat["imageSpecs"]
             if (s["dimensions"]["maxWidth"], s["dimensions"]["maxHeight"]) == size}
    known = set(strings(cat["placementProfileGroups"]))
    pt = next(p for p in cat["placementTypes"] if "APP_SCREENSHOT" in p.values())
    maps = pt["specMappings"]
    maps = [{k: v} for k, v in maps.items()] if isinstance(maps, dict) else maps
    hits = set()
    for m in maps:
        s = set(strings(m))
        if s & specs: hits |= {g for g in s & known if g.startswith(dev.upper())}
    if len(hits) != 1:
        sys.exit(f"{dev} {size}: expected one placement group, found {sorted(hits)}. Pass --{dev}-group.")
    return hits.pop()


def upload(lib, p, loc, category="APP_SCREENSHOTS_AND_PREVIEWS"):
    blob = p.read_bytes()
    r = api("POST", "/v1/appAssetLibraryImages", res("appAssetLibraryImages", None, {
        "fileName": f"{loc}-{p.parent.name}-{p.name}", "fileSize": len(blob), "category": category},
        assetLibrary=ref("appAssetLibraries", lib)))["data"]
    for op in r["attributes"]["uploadOperations"]: put_chunk(op, blob)
    api("PATCH", f"/v1/appAssetLibraryImages/{r['id']}", res("appAssetLibraryImages", r["id"], {"uploaded": True}))
    return r["id"]


def wait_ready(id_):
    for _ in range(60):
        a = api("GET", f"/v1/appAssetLibraryImages/{id_}")["data"]["attributes"]
        if a["state"] == "FAILED": sys.exit(f"Image {id_} failed: {a.get('stateDetails')}")
        if a["state"] not in ("AWAITING_UPLOAD", "UPLOAD_COMPLETE"): return
        time.sleep(3)
    sys.exit(f"Image {id_} is still processing")


def cmd_screenshots(a):
    locs = by_locale(f"/v1/appStoreVersions/{version()['id']}/appStoreVersionLocalizations")
    missing = [l for l in LOCALES if l not in locs]
    if missing: sys.exit(f"Missing languages {missing}: run 'metadata --apply' first")
    cat = api("GET", "/v1/appAssetLibraryRefData")["data"]
    cat = (cat[0] if isinstance(cat, list) else cat)["attributes"]
    lib = api("GET", f"/v1/apps/{APP_ID}/assetLibrary")["data"]["id"]
    for loc in LOCALES:
        for dev in ("iphone", "ipad"):
            files = sorted((HERE / "screenshots" / loc / dev).glob("*.png"))
            sizes = {png_size(f) for f in files}
            if not 1 <= len(files) <= 10 or len(sizes) != 1: sys.exit(f"{loc}/{dev}: {len(files)} files, sizes {sizes}")
            group = getattr(a, dev + "_group") or find_group(cat, dev, sizes.pop())
            lid = locs[loc]["id"]
            old = get_all(f"/v1/appStoreVersionLocalizations/{lid}/placements?filter[placementType]=APP_SCREENSHOT&filter[placementGroup]={urllib.parse.quote(group)}")
            print(f"  {loc} {dev}: {len(files)} images -> {group} ({len(old)} there now)")
            if old and not a.replace:
                print("    skipped, already has screenshots (use --replace)"); continue
            if not a.apply: continue
            # Upload everything before touching what is live on the page.
            imgs = [upload(lib, f, loc) for f in files]
            for i in imgs: wait_ready(i)
            for o in old: api("DELETE", f"/v1/appAssetLibraryPlacements/{o['id']}")
            surface = ref("appStoreVersionLocalizations", lid)
            placed = [api("POST", "/v1/appAssetLibraryPlacements", res("appAssetLibraryPlacements", None,
                          {"placementType": "APP_SCREENSHOT", "placementGroup": group},
                          image=ref("appAssetLibraryImages", i), appStoreVersionLocalization=surface))["data"]["id"] for i in imgs]
            api("POST", "/v1/appAssetLibraryPlacementOrderingRequests", res("appAssetLibraryPlacementOrderingRequests", None,
                {"placementGroup": group}, orderedPlacements=[ref("appAssetLibraryPlacements", p) for p in placed],
                appStoreVersionLocalization=surface))
            print("    uploaded and ordered")


def cmd_creative(a):
    locs = by_locale(f"/v1/appStoreVersions/{version()['id']}/appStoreVersionLocalizations")
    lib = api("GET", f"/v1/apps/{APP_ID}/assetLibrary")["data"]["id"]
    d, group = HERE / "creative", "DEFAULT_PROFILE"
    for loc in LOCALES:
        for kind, f, size in (("PRODUCT_PAGE_HEADER_ASSET", d / "header.png", (3840, 1646)),
                              ("APP_STORE_SEARCH_RESULTS_ASSET", d / loc / "search.png", (3840, 2560))):
            if png_size(f) != size: sys.exit(f"{f}: {png_size(f)}, expected {size}")
            lid = locs[loc]["id"]
            old = get_all(f"/v1/appStoreVersionLocalizations/{lid}/placements?filter[placementType]={kind}&filter[placementGroup]={group}")
            print(f"  {loc} {kind}: {f.relative_to(HERE)} ({len(old)} there now)")
            if old and not a.replace:
                print("    skipped, already has one (use --replace)"); continue
            if not a.apply: continue
            img = upload(lib, f, loc, "CREATIVE_ASSETS"); wait_ready(img)
            for o in old: api("DELETE", f"/v1/appAssetLibraryPlacements/{o['id']}")
            api("POST", "/v1/appAssetLibraryPlacements", res("appAssetLibraryPlacements", None,
                {"placementType": kind, "placementGroup": group}, image=ref("appAssetLibraryImages", img),
                appStoreVersionLocalization=ref("appStoreVersionLocalizations", lid)))
            print("    uploaded and placed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("check", "metadata", "screenshots", "creative"))
    p.add_argument("--apply", action="store_true"); p.add_argument("--replace", action="store_true")
    p.add_argument("--iphone-group"); p.add_argument("--ipad-group")
    args = p.parse_args()
    globals()["cmd_" + args.command](args)
    if args.command != "check" and not args.apply: print("Dry run. Add --apply to write.")
