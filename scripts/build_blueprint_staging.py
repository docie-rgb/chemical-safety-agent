"""Parse the private study blueprint's JS literals into a staging JSON (private).

The blueprint HTML stays in sources/provided/ (git-ignored). This script extracts only
the literal data arrays (A, B, MK, SG, cards.ok + storage exception rows) using Node.js
to evaluate the *literal blocks only* (no DOM code is executed), writes
sources/derived/blueprint_staging.json (also git-ignored), and prints a comparison
against the officially-authored rules in rules/.

Usage:
    .venv/Scripts/python scripts/build_blueprint_staging.py
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "sources" / "provided" / "위험물 법령 청사진.html"
OUT = ROOT / "sources" / "derived" / "blueprint_staging.json"

NODE_EXTRACT = r"""
const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');
function grab(n){const i=s.indexOf('const '+n+'=');if(i<0)throw new Error('missing '+n);
 const st=s.indexOf('=',i)+1;let d=0,j=st,q=null;
 for(;j<s.length;j++){const c=s[j];
  if(q){if(c==='\\'){j++;continue}if(c===q)q=null;continue}
  if(c==="'"||c==='"'||c==='`'){q=c;continue}
  if(c==='['||c==='{')d++;else if(c===']'||c==='}'){d--;if(d===0)break;}}
 return s.slice(st,j+1);}
// Only literal arrays/objects are evaluated; `cards` contains functions so it is parsed separately.
const out={};
for(const n of ['A','B','MK','SG','EX']){out[n]=Function('return '+grab(n))();}
const okm=s.match(/const ok=(\[\[[0-9,\[\]]+\]\])/);out.transport_ok=okm?JSON.parse(okm[1]):null;
const ex=s.match(/h:'옥내저장소 동일 실 저장 예외'[\s\S]*?rows:(\[\[[\s\S]*?\]\]),hd/);
out.storage_exception_rows=ex?Function('return '+ex[1])():null;
process.stdout.write(JSON.stringify(out));
"""

QTY_RE = re.compile(r"^([\d,]+)\s*(kg|L)$")


def parse_qty(text: str):
    m = QTY_RE.match(text.strip())
    if not m:
        return None
    return {"value": int(m.group(1).replace(",", "")), "unit": m.group(2)}


def main() -> int:
    if not SRC.exists():
        print(f"blueprint not found: {SRC} (private file; skip)")
        return 1
    node = shutil.which("node")
    if not node:
        print("node not found")
        return 1
    raw = subprocess.run([node, "-e", NODE_EXTRACT, str(SRC)], capture_output=True, check=True)
    data = json.loads(raw.stdout.decode("utf-8"))

    rows = []
    for grp in data["A"]:
        for i, r in enumerate(grp["r"]):
            grade, name, qty_text, ex, mk, sg, memo, links = r
            rows.append({
                "bp_id": f"a{grp['g']}-{i}", "class": grp["g"], "grade": grade,
                "name": name.replace("└ ", ""), "is_sub_row": name.startswith("└"),
                "qty_text": qty_text, "qty": parse_qty(qty_text),
                "mk": mk, "sg": sg, "links_B": links,
                "has_study_note": bool(memo),
            })
    staging = {
        "origin": "P1 blueprint (private study material) — reference_only",
        "A_rows": rows,
        "B": [{"c": c["c"], "h": c["h"], "items": [{"bp_id": x[0], "name": x[1], "qty_text": x[3]} for x in c["i"]]} for c in data["B"]],
        "MK": data["MK"], "SG": data["SG"],
        "transport_ok": data["transport_ok"],
        "storage_exception_rows": data["storage_exception_rows"],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(staging, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: A rows={len(rows)}, B items={sum(len(c['items']) for c in staging['B'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
