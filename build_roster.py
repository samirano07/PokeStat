"""Build static/roster.json: every Pokémon form the site can show.

Merges the project's training catalog (labels + the exact stats the model was trained on)
with PokéAPI's open CSV data (sprite ids, types, generations, Gen VII-IX Pokémon).
Usage: python build_roster.py <dir-with-pokeapi-csvs>
"""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CSV = Path(sys.argv[1] if len(sys.argv) > 1 else "pokeapi_csv")
read = lambda n: list(csv.DictReader((CSV / f"{n}.csv").open(encoding="utf-8")))

DROP = re.compile(r"gmax|totem|-cap$|cosplay|rock-star|belle|pop-star|phd|libre|starter|eternamax|battle-bond|"
                  r"power-construct|-female|^minior-(?!red-meteor)|^oricorio-(?!baile)|squawkabilly-|tatsugiri-|"
                  r"koraidon-|miraidon-|dudunsparce-|basculin-|maushold-|palafin-|ogerpon-|gimmighoul-roaming|-original-mega|^pikachu-")
KEEP_PIKACHU = {"pikachu"}
SPECIAL = {"nidoran-f": "Nidoran♀", "nidoran-m": "Nidoran♂", "mr-mime": "Mr. Mime", "mime-jr": "Mime Jr.",
           "mr-rime": "Mr. Rime", "farfetchd": "Farfetch'd", "sirfetchd": "Sirfetch'd", "ho-oh": "Ho-Oh",
           "porygon-z": "Porygon-Z", "type-null": "Type: Null", "jangmo-o": "Jangmo-o", "hakamo-o": "Hakamo-o",
           "kommo-o": "Kommo-o", "wo-chien": "Wo-Chien", "chien-pao": "Chien-Pao", "ting-lu": "Ting-Lu",
           "chi-yu": "Chi-Yu", "flabebe": "Flabébé", "mr-mime-galar": "Galarian Mr. Mime"}
REGION = {"alola": "Alolan", "galar": "Galarian", "hisui": "Hisuian", "paldea": "Paldean"}

species = {int(r["id"]): r for r in read("pokemon_species")}
types = {r["id"]: r["identifier"] for r in read("types")}
stats, ptypes = {}, {}
for r in read("pokemon_stats"):
    stats.setdefault(int(r["pokemon_id"]), {})[int(r["stat_id"])] = int(r["base_stat"])
for r in sorted(read("pokemon_types"), key=lambda r: int(r["slot"])):
    ptypes.setdefault(int(r["pokemon_id"]), []).append(types[r["type_id"]])

def pretty(ident, sid):
    if ident in SPECIAL: return SPECIAL[ident]
    base = species[sid]["identifier"]
    if ident == base: return SPECIAL.get(base) or base.replace("-", " ").title()
    sname = SPECIAL.get(base) or base.replace("-", " ").title()
    suffix = ident[len(base) + 1:].split("-")
    if "mega" in suffix:
        rest = [s.upper() if len(s) == 1 else s.title() for s in suffix if s != "mega"]
        return " ".join(["Mega", sname] + rest)
    if suffix[0] in REGION:
        rest = [s.title() for s in suffix[1:]]
        return f"{REGION[suffix[0]]} {sname}" + (f" ({' '.join(rest)})" if rest else "")
    if suffix == ["primal"]: return f"Primal {sname}"
    return f"{sname} ({' '.join(s.title() for s in suffix)})"

pool = []
for r in read("pokemon"):
    pid, sid, ident = int(r["id"]), int(r["species_id"]), r["identifier"]
    if sid > 1025 or pid not in stats or len(stats[pid]) < 6: continue
    if r["is_default"] == "0" and DROP.search(ident) and ident not in {"pikachu"}: continue
    if ident.startswith("pikachu-") : continue
    sp = species[sid]
    pool.append(dict(id=pid, dex=sid, ident=ident, n=pretty(ident, sid),
                     s=[stats[pid][i] for i in range(1, 7)], t=ptypes.get(pid, []), g=int(sp["generation_id"]),
                     o=1 if (sp["is_legendary"] == "1" or sp["is_mythical"] == "1") else 0, default=r["is_default"] == "1"))

# --- attach dataset labels + the stats the model was trained on --------------------------
catalog = json.loads((ROOT / "artifacts/pokemon_catalog.json").read_text(encoding="utf-8"))
STATS = ["HP", "Attack", "Defense", "Sp. Atk", "Sp. Def", "Speed"]
by_species = {}
for p in pool: by_species.setdefault(p["dex"], []).append(p)
used, unmatched = set(), []
for c in catalog:
    cands = [p for p in by_species.get(c["dex"], []) if p["id"] not in used]
    cs = [c["stats"][k] for k in STATS]
    base = species[c["dex"]]["identifier"].replace("-", "").lower()
    rem = re.sub(r"[^a-z ]", " ", re.sub(r"^" + re.escape(c["name"][:len(c["name"])]), c["name"], c["name"]).lower())
    cname = c["name"].lower()
    toks = set(re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", c["name"]).lower())) - set(re.findall(r"[a-z]+", species[c["dex"]]["identifier"].replace("-", " ")))
    def score(p):
        suf = set(p["ident"][len(species[p["dex"]]["identifier"]) + 1:].split("-")) - {""}
        sc = len(suf & toks) * 3 - len(suf - toks) * 3 - len(toks - suf) * 0.5
        if p["s"] == cs: sc += 2
        if p["default"] and not toks - {"normal", "forme", "form", "standard", "land", "incarnate", "confined", "average", "plant", "cloak", "50", "ordinary", "aria", "shield", "solo", "red", "meteor"}: sc += 4
        return sc
    if not cands: unmatched.append(c["name"]); continue
    best = max(cands, key=score)
    best["ds"] = True; best["a"] = c["actual"]; best["s"] = cs; used.add(best["id"])
for p in pool:
    p.pop("ident"); p.pop("default")
    p.setdefault("a", None)
    p["ds"] = p.get("ds", False)
    p["s"] = p["s"]
pool.sort(key=lambda p: (p["dex"], p["id"]))
out = ROOT / "static/roster.json"
out.write_text(json.dumps(pool, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
print(len(pool), "forms;", sum(p["ds"] for p in pool), "matched to dataset;", "unmatched:", unmatched)
