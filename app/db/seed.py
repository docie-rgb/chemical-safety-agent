"""Load the FICTIONAL workplace seed (seed/fictional_workplace.json). Idempotent per workspace."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from app.rules_engine.facts import ProductFacts

from .models import InventoryItem, Location, Product, ProductComponent, User, Workspace

SEED_PATH = Path(__file__).resolve().parents[2] / "seed" / "fictional_workplace.json"


def load_seed_json(path: Path = SEED_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def product_facts(entry: dict) -> ProductFacts:
    f = dict(entry["facts"])
    f["product_key"] = entry["product_key"]
    f["fictional"] = True
    return ProductFacts.model_validate(f)


def seed(session: Session, path: Path = SEED_PATH) -> dict:
    d = load_seed_json(path)
    ws = d["workspace"]
    if session.get(Workspace, ws["id"]):
        return {"status": "exists", "workspace_id": ws["id"]}
    if not ws.get("fictional"):
        raise ValueError("seed must be marked fictional")
    session.add(Workspace(id=ws["id"], name=ws["name"], fictional=True))
    session.flush()
    for u in d["users"]:
        session.add(User(workspace_id=ws["id"], **u))
    for loc in d["locations"]:
        session.add(Location(workspace_id=ws["id"], recognition_distance_m=Decimal(str(loc.pop("recognition_distance_m"))), **loc))
    session.flush()
    for i, e in enumerate(d["products"]):
        pf = product_facts(e)
        pid = f"prd-{e['product_key'].lower()}"
        prod = Product(id=pid, workspace_id=ws["id"], product_key=e["product_key"], name=pf.name,
                       facts_json=json.loads(pf.model_dump_json()), fictional=True)
        for c in pf.components:
            prod.components.append(ProductComponent(workspace_id=ws["id"], name=c.name, cas=c.cas,
                                                    conc_min=c.conc.lo if c.conc else None, conc_max=c.conc.hi if c.conc else None,
                                                    conc_unit=c.conc_unit, confidential=c.confidential))
        session.add(prod)
        session.flush()
        q = e["qty"]
        session.add(InventoryItem(id=f"inv-{i:03d}", workspace_id=ws["id"], product_id=pid, location_id=e["location"],
                                  per_container=Decimal(str(q["per_container"])), unit=q["unit"], container_count=q["count"],
                                  hazmat_item_id=e.get("hazmat_item_id"), hazmat_dq_variant=e.get("hazmat_dq_variant")))
    session.commit()
    return {"status": "created", "workspace_id": ws["id"], "locations": len(d["locations"]), "products": len(d["products"])}
