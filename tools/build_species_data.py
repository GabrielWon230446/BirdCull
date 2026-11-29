"""Build BirdCull's species data folder (data/species) from public sources.

  class_map.json   BirdTrace output index -> species id (-1: not mapped to an eBird species)
  species.sqlite   species(id, ebird_code, scientific, name_en, name_zh), meta
  regions.sqlite   regions(code, parent, name_en, name_zh), region_species(region, species_id),
                   boundaries(region, level, min_lat, max_lat, min_lon, max_lon, is_hole, coords), meta

Sources, downloaded once into build/species_src/ and reused on later runs (--refresh fetches again):
  models/birdtrace_classes.json   BirdTrace's class names (`python -m birdcull setup` downloads it)
  eBird API 2.0                   taxonomy with English and Simplified Chinese names, the country and
                                  province lists, and each region's species list (eBird, Cornell Lab of
                                  Ornithology; eBird API Terms of Use apply). Needs an eBird API key in
                                  the EBIRD_API_KEY environment variable.
  iNaturalist API                 scientific names for the BirdTrace classes whose English name is not
                                  an eBird name (one search per name, about 150)
  Natural Earth v5.1.2            country, territory and province borders and their Chinese names
                                  (public domain), checked against the SHA-256 below

BirdTrace names its classes by English common name only ("Abbotts_Babbler"), and the names follow
iNaturalist ("Black Sawwing", "Dollarbird") rather than eBird. Matching, in order:
  1 the eBird name: apostrophes and accents dropped, underscores read as spaces, case ignored
  2 the same with hyphens and spaces dropped too, when that is unique in eBird ("Sawwing" = "Saw-wing")
  3 iNaturalist: the species whose preferred English name is this name (else the one species this name
    matched as another name: iNaturalist renamed some since), then its scientific name in eBird.
    A name from before a split ("Marsh Wren") goes to the species iNaturalist keeps it for.
  NAME_FIXES: two names from before a split, mapped by hand (see there).
Hybrids and names found nowhere stay unmapped (-1).

  python -I tools/build_species_data.py [--provinces US,CN,AU] [--refresh] [--out DIR]
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from contextlib import closing
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "build" / "species_src"
OUT = ROOT / "data" / "species"
CLASSES = ROOT / "models" / "birdtrace_classes.json"
BUILDER_VERSION = 1

API = "https://api.ebird.org/v2/"
NE_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
NE_FILES = {  # SHA-256 of the v5.1.2 release files
    "ne_10m_admin_0_map_units.geojson": "57da82be755f4afccd8f3b14251bb2752f5df1395f47d2d86f817470c4a48862",
    "ne_10m_admin_0_countries.geojson": "239eec57ac17f100a11e2536cffc56752c318b50ae765b0918ff7aab4ce8f255",
    "ne_10m_admin_1_states_provinces.geojson": "22d0e3ad85eb3e27f17cabf8ba2d50e554fbc27a87796ff891d958185da62fb5",
}
PROVINCES = ("US", "CN", "AU")  # countries whose provinces / states get their own species lists
INAT = "https://api.inaturalist.org/v1/taxa?"
INAT_BIRDS = 3                  # iNaturalist taxon id of Aves

# eBird codes Chinese provinces by the numeric GB/T 2260 codes, Natural Earth by the letter codes ISO 3166-2
# has used since 2017.
CN_LETTERS = {
    "11": "BJ", "12": "TJ", "13": "HE", "14": "SX", "15": "NM", "21": "LN", "22": "JL", "23": "HL",
    "31": "SH", "32": "JS", "33": "ZJ", "34": "AH", "35": "FJ", "36": "JX", "37": "SD", "41": "HA",
    "42": "HB", "43": "HN", "44": "GD", "45": "GX", "46": "HI", "50": "CQ", "51": "SC", "52": "GZ",
    "53": "YN", "54": "XZ", "61": "SN", "62": "GS", "63": "QH", "64": "NX", "65": "XJ",
}
# BirdTrace classes named before a split that neither eBird nor iNaturalist resolves: scientific name of the
# eBird species they are mapped to. Both are common in China; the Chinese form is used.
NAME_FIXES = {
    "Blue_Whistling-Thrush": "Myophonus caeruleus",   # eBird 2026: Chinese Whistling-Thrush (紫啸鸫)
    "White-crowned_Forktail": "Enicurus sinensis",    # eBird 2026: Northern Forktail (白冠燕尾)
}
# Natural Earth gives a few countries their formal names; the interface uses the short ones eBird uses
SHORT_ZH = {"CN": "中国", "TW": "台湾", "KR": "韩国", "KP": "朝鲜"}
# regions Natural Earth names in traditional characters, or has no code for
NAME_ZH_FIXES = {"US-NE": "内布拉斯加州", "US-WV": "西弗吉尼亚州", "CX": "圣诞岛", "AC": "阿什莫尔和卡捷群岛",
                 "CP": "克利珀顿岛", "CS": "珊瑚海群岛", "XX": "公海"}


def log(*a):
    print(*a, flush=True)


# ---------- downloads ----------

def api_key():
    k = os.environ.get("EBIRD_API_KEY")
    if not k and os.name == "nt":  # set for the user but this process started before: read it there
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
                k = winreg.QueryValueEx(h, "EBIRD_API_KEY")[0]
        except OSError:
            k = None
    if not k or not k.strip():
        raise SystemExit("EBIRD_API_KEY is not set (get a key at https://ebird.org/api/keygen)")
    return k.strip()


def _get(url, headers=None, tries=4):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "BirdCull-species-builder", **(headers or {})})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or n == tries - 1:
                raise
        except urllib.error.URLError:
            if n == tries - 1:
                raise
        time.sleep(2 ** n)


class Source:
    """Cached downloads in build/species_src (one file per request)."""

    def __init__(self, refresh):
        self.refresh = refresh
        self._key = None
        SRC.mkdir(parents=True, exist_ok=True)

    def ebird(self, path, name):
        f = SRC / name
        if f.exists() and not self.refresh:
            return json.loads(f.read_text(encoding="utf-8"))
        if self._key is None:
            self._key = api_key()
        data = json.loads(_get(API + path, {"X-eBirdApiToken": self._key}).decode("utf-8"))
        f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        time.sleep(0.2)  # be gentle with the API
        return data

    def inat(self, query):
        """iNaturalist species search (birds only), cached by query; at most one request a second."""
        d = SRC / "inat"
        d.mkdir(exist_ok=True)
        f = d / (hashlib.sha1(query.encode("utf-8")).hexdigest()[:16] + ".json")
        if f.exists() and not self.refresh:
            return json.loads(f.read_text(encoding="utf-8"))
        q = urllib.parse.urlencode({"q": query, "taxon_id": INAT_BIRDS, "rank": "species", "per_page": 10})
        data = json.loads(_get(INAT + q).decode("utf-8"))
        f.write_text(json.dumps({"query": query, "results": data.get("results", [])}, ensure_ascii=False),
                     encoding="utf-8")
        time.sleep(1.1)  # iNaturalist asks for at most about one request a second
        return json.loads(f.read_text(encoding="utf-8"))

    def natural_earth(self, name):
        f = SRC / name
        if not f.exists() or self.refresh:
            log(f"downloading {NE_URL + name}")
            f.write_bytes(_get(NE_URL + name))
        got = hashlib.sha256(f.read_bytes()).hexdigest()
        if got != NE_FILES[name]:
            raise SystemExit(f"{name}: SHA-256 {got} is not the v5.1.2 release's")
        return json.loads(f.read_text(encoding="utf-8"))


# ---------- species ----------

def norm(name):
    """Name key: accents, apostrophes and case dropped, underscores read as spaces."""
    s = unicodedata.normalize("NFKD", name.replace("_", " "))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).replace("'", "").replace("\u2019", "")
    return " ".join(s.lower().split())


def compact(name):
    return "".join(ch for ch in norm(name) if ch.isalnum())


def to_species(taxon, by_code):
    """The species a taxon counts as (subspecies groups and forms report as their species), or None."""
    if taxon.get("category") == "species":
        return taxon["speciesCode"]
    rep = taxon.get("reportAs")
    if rep and by_code.get(rep, {}).get("category") == "species":
        return rep
    return None


def inat_queries(name):
    """Search texts for iNaturalist, most literal first: as given, hyphens as spaces, and with the
    possessive apostrophes BirdTrace dropped put back ("Humes Warbler" -> "Hume's Warbler")."""
    words = name.replace("_", " ").split()
    out = [" ".join(words), " ".join(words).replace("-", " ")]
    poss = [w[:-1] + "'s" if i < len(words) - 1 and w[:1].isupper() and w.endswith("s") and len(w) > 3 else w
            for i, w in enumerate(words)]
    out.append(" ".join(poss))
    return list(dict.fromkeys(out))


def map_classes(classes, tax, src):
    """[eBird species code or None] per BirdTrace output, how each was found, and the classes not found."""
    by_code = {t["speciesCode"]: t for t in tax}
    by_sci = {t["sciName"]: t["speciesCode"] for t in tax if t.get("category") == "species"}
    by_name, by_compact = {}, {}
    for t in tax:
        sp = to_species(t, by_code)
        if sp:
            by_name.setdefault(norm(t["comName"]), sp)
            by_compact.setdefault(compact(t["comName"]), set()).add(sp)
    out, how, missing = [], {}, []
    for c in classes:
        name = c["species_name"]
        sp, h = by_name.get(norm(name)), "eBird name"
        if sp is None and name in NAME_FIXES:
            sp, h = by_sci.get(NAME_FIXES[name]), f"fixed {NAME_FIXES[name]}"
        if sp is None and len(by_compact.get(compact(name), ())) == 1:
            sp, h = next(iter(by_compact[compact(name)])), "eBird name without hyphens"
        if sp is None and " x " not in norm(name):  # hybrids are not one species
            for query in inat_queries(name):
                res = [x for x in src.inat(query)["results"] if x.get("rank") == "species"]
                # its preferred English name, else the one species the name matched as another (often older) name
                hit = [x for x in res if compact(x.get("preferred_common_name") or "") == compact(name)]
                hit = hit or [x for x in res if compact(x.get("matched_term") or "") == compact(name)]
                if len(hit) == 1 and hit[0]["name"] in by_sci:
                    sp, h = by_sci[hit[0]["name"]], f"iNaturalist {hit[0]['name']}"
                if res:
                    break
        out.append(sp)
        if sp:
            how[c["index"]] = h
        else:
            missing.append(c)
    return out, how, missing


# ---------- regions and borders ----------

def _rings(geom):
    """(ring as N x 2 [lon, lat], is_hole) for a GeoJSON Polygon / MultiPolygon."""
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    for poly in polys:
        for k, ring in enumerate(poly):
            yield np.asarray(ring, np.float64)[:, :2], k > 0


def encode_ring(pts):
    """int32 lon*100, lat*100 (about 1 km), consecutive repeats dropped; None if fewer than 3 points."""
    q = np.round(pts * 100).astype("<i4")
    keep = np.any(q != np.roll(q, 1, axis=0), axis=1)
    q = q[keep]
    if len(q) < 3:
        return None
    return q


def border_rows(region, level, features):
    rows = []
    for f in features:
        for pts, hole in _rings(f["geometry"]):
            q = encode_ring(pts)
            if q is None:
                continue
            lon, lat = q[:, 0] / 100.0, q[:, 1] / 100.0
            rows.append((region, level, float(lat.min()), float(lat.max()), float(lon.min()), float(lon.max()),
                         int(hole), zlib.compress(q.tobytes(), 9)))
    return rows


def _iso(p):
    return {v for v in (p.get("ISO_A2"), p.get("ISO_A2_EH")) if v and v != "-99"}


def build(provinces, out_dir, refresh):
    src = Source(refresh)
    classes = json.loads(CLASSES.read_text(encoding="utf-8"))
    assert [c["index"] for c in classes] == list(range(len(classes))), "classes.json is not in output order"

    log("eBird taxonomy")
    tax = src.ebird("ref/taxonomy/ebird?fmt=json&locale=en", "taxonomy_en.json")
    tax_zh = src.ebird("ref/taxonomy/ebird?fmt=json&locale=zh_SIM", "taxonomy_zh_SIM.json")
    versions = src.ebird("ref/taxonomy/versions", "taxonomy_versions.json")
    tax_version = next((v["authorityVer"] for v in versions if v.get("latest")), None)
    codes, how, missing = map_classes(classes, tax, src)
    per_species = {}
    for i, c in enumerate(codes):
        if c:
            per_species.setdefault(c, []).append(classes[i]["species_name"])
    shared = {c: n for c, n in per_species.items() if len(n) > 1}  # outputs merged into one species
    found = {}
    for h in how.values():
        k = h.split()[0] if h.startswith(("iNaturalist", "fixed")) else h
        found[k] = found.get(k, 0) + 1
    log(f"  {len(classes)} BirdTrace classes: {sum(c is not None for c in codes)} mapped {found}, "
        f"{len(missing)} not found; {len(shared)} species get more than one output")

    by_code = {t["speciesCode"]: t for t in tax}
    zh = {t["speciesCode"]: t["comName"] for t in tax_zh}
    used = sorted({c for c in codes if c}, key=lambda c: by_code[c]["taxonOrder"])
    sid = {c: i for i, c in enumerate(used)}
    no_zh = [c for c in used if not zh.get(c) or zh[c] == by_code[c]["comName"]]
    log(f"  {len(used)} species; {len(no_zh)} without a Chinese name (English used)")

    log("eBird regions")
    countries = src.ebird("ref/region/list/country/world?fmt=json", "regions_countries.json")
    regions = [(r["code"], None, r["name"]) for r in countries]
    for cc in provinces:
        subs = src.ebird(f"ref/region/list/subnational1/{cc}?fmt=json", f"regions_sub1_{cc}.json")
        regions += [(r["code"], cc, r["name"]) for r in subs]
    lists = {}
    for n, (code, _, _) in enumerate(regions, 1):
        lists[code] = src.ebird(f"product/spplist/{code}", f"spplist_{code}.json")
        if n % 50 == 0:
            log(f"  species lists {n}/{len(regions)}")

    log("Natural Earth borders")
    units = src.natural_earth("ne_10m_admin_0_map_units.geojson")["features"]
    countries_ne = src.natural_earth("ne_10m_admin_0_countries.geojson")["features"]
    admin1 = src.natural_earth("ne_10m_admin_1_states_provinces.geojson")["features"]
    border, name_zh, no_border = [], {}, []
    for code, parent, name_en in regions:
        if parent is None:
            # borders from the map units (territories apart from their country, as eBird has them);
            # the name from the whole country where Natural Earth has one with this exact code
            fs = [f for f in units if code in _iso(f["properties"])]
            fs = fs or [f for f in countries_ne if code in _iso(f["properties"])]
            named = ([f for f in countries_ne if f["properties"].get("ISO_A2") == code]
                     or [f for f in countries_ne if f["properties"].get("ISO_A2_EH") == code] or fs)
            if named:
                main = max(named, key=lambda f: len(json.dumps(f["geometry"]["coordinates"])))
                name_zh[code] = main["properties"].get("NAME_ZH") or name_en
            level = 0
        else:
            ne_code = f"CN-{CN_LETTERS.get(code[3:], code[3:])}" if parent == "CN" else code
            fs = [f for f in admin1 if f["properties"].get("iso_3166_2") == ne_code]
            if fs:
                main = max(fs, key=lambda f: len(json.dumps(f["geometry"]["coordinates"])))
                name_zh[code] = main["properties"].get("name_zh") or name_en
            level = 1
        name_zh[code] = SHORT_ZH.get(code) or NAME_ZH_FIXES.get(code) or name_zh.get(code, name_en)
        if not fs:
            no_border.append(code)
            continue
        border += border_rows(code, level, fs)
    log(f"  {len(regions)} regions, {len(border)} border rings; no border for {len(no_border)}: {no_border}")

    # ---------- write ----------
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = {n: out_dir / (n + ".tmp") for n in ("class_map.json", "species.sqlite", "regions.sqlite")}
    for f in tmp.values():
        if f.exists():
            f.unlink()
    meta = {
        "builder_version": BUILDER_VERSION, "built": date.today().isoformat(),
        "taxonomy": f"eBird taxonomy {tax_version}", "classes": len(classes),
        "mapped": sum(c is not None for c in codes), "species": len(used),
        "attribution": "eBird, Cornell Lab of Ornithology (eBird API 2.0; eBird API Terms of Use apply); "
                       "borders and Chinese region names: Natural Earth v5.1.2 (public domain)",
    }
    tmp["class_map.json"].write_text(json.dumps(
        {"meta": meta, "class_map": [sid[c] if c else -1 for c in codes]}), encoding="utf-8")

    with closing(sqlite3.connect(tmp["species.sqlite"])) as db, db:  # closed, so Windows can rename it
        db.execute("create table species (id integer primary key, ebird_code text not null, "
                   "scientific text not null, name_en text not null, name_zh text not null)")
        db.executemany("insert into species values (?, ?, ?, ?, ?)",
                       [(sid[c], c, by_code[c]["sciName"], by_code[c]["comName"], zh.get(c) or by_code[c]["comName"])
                        for c in used])
        db.execute("create table meta (key text primary key, value text)")
        db.executemany("insert into meta values (?, ?)", [(k, str(v)) for k, v in meta.items()])

    with closing(sqlite3.connect(tmp["regions.sqlite"])) as db, db:  # closed, so Windows can rename it
        db.execute("create table regions (code text primary key, parent text, name_en text not null, "
                   "name_zh text not null)")
        db.executemany("insert into regions values (?, ?, ?, ?)",
                       [(c, p, n, name_zh.get(c, n)) for c, p, n in regions])
        db.execute("create table region_species (region text not null, species_id integer not null, "
                   "primary key (region, species_id)) without rowid")
        rs = set()
        for code, taxa in lists.items():
            for t in taxa:
                sp = to_species(by_code[t], by_code) if t in by_code else None
                if sp in sid:
                    rs.add((code, sid[sp]))
        db.executemany("insert into region_species values (?, ?)", sorted(rs))
        db.execute("create table boundaries (region text not null, level integer not null, min_lat real, "
                   "max_lat real, min_lon real, max_lon real, is_hole integer not null, coords blob not null)")
        db.executemany("insert into boundaries values (?, ?, ?, ?, ?, ?, ?, ?)", border)
        db.execute("create table meta (key text primary key, value text)")
        db.executemany("insert into meta values (?, ?)", [(k, str(v)) for k, v in
                                                          {**meta, "provinces": ",".join(provinces)}.items()])
    for n, f in tmp.items():
        f.replace(out_dir / n)

    report = {"meta": meta, "not_found": [c["species_name"] for c in missing],
              "not_by_exact_name": {classes[i]["species_name"]: h for i, h in how.items() if h != "eBird name"},
              "species_with_several_outputs": shared, "no_chinese_name": no_zh, "regions_without_border": no_border}
    (SRC / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"written to {out_dir}; details in {SRC / 'build_report.json'}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--provinces", default=",".join(PROVINCES),
                    help="countries whose provinces / states get their own species lists (eBird codes)")
    ap.add_argument("--refresh", action="store_true", help="download everything again")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    if not CLASSES.exists():
        raise SystemExit(f"{CLASSES} is missing: run `python -m birdcull setup` first")
    build(tuple(p.strip().upper() for p in a.provinces.split(",") if p.strip()), a.out, a.refresh)


if __name__ == "__main__":
    sys.exit(main())
