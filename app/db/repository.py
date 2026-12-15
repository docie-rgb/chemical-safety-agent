"""Workspace-scoped data access. The workspace_id is fixed at construction and applied to
every query; callers cannot pass another workspace's id."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import InventoryItem, Location, Product


class WorkspaceRepository:
    def __init__(self, session: Session, workspace_id: str):
        if not workspace_id:
            raise ValueError("workspace_id required")
        self._s = session
        self._ws = workspace_id

    @property
    def workspace_id(self) -> str:
        return self._ws

    def locations(self) -> list[Location]:
        return list(self._s.scalars(select(Location).where(Location.workspace_id == self._ws).order_by(Location.code)))

    def location(self, location_id: str) -> Optional[Location]:
        return self._s.scalar(select(Location).where(Location.workspace_id == self._ws, Location.id == location_id))

    def product(self, product_id: str) -> Optional[Product]:
        return self._s.scalar(select(Product).where(Product.workspace_id == self._ws, Product.id == product_id))

    def product_by_key(self, key: str) -> Optional[Product]:
        return self._s.scalar(select(Product).where(Product.workspace_id == self._ws, Product.product_key == key))

    def inventory_at(self, location_id: str) -> list[tuple[InventoryItem, Product]]:
        q = (select(InventoryItem, Product).join(Product, Product.id == InventoryItem.product_id)
             .where(InventoryItem.workspace_id == self._ws, Product.workspace_id == self._ws,
                    InventoryItem.location_id == location_id, InventoryItem.status == "active"))
        return [(i, p) for i, p in self._s.execute(q)]
