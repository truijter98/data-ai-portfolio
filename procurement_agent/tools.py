from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from forecasting.inventory import min_max
from forecasting.models import seasonal_naive
from shared import pharmadistrib

APPROVAL_THRESHOLD_EUR = 5000.0
SERVICE_LEVEL = 0.97
WEIGHTS = {"price": 0.5, "lead_time": 0.3, "reliability": 0.2}


@dataclass
class PurchaseOrder:
    po_id: str
    sku: str
    supplier_id: str
    qty: int
    unit_price_eur: float
    reason: str
    status: str = "draft"

    @property
    def value_eur(self) -> float:
        return round(self.qty * self.unit_price_eur, 2)


@dataclass
class Workspace:
    dataset: pharmadistrib.Dataset = field(default_factory=pharmadistrib.load)
    orders: list[PurchaseOrder] = field(default_factory=list)
    log_path: Path = Path(__file__).parent / "output" / "audit_log.jsonl"

    def log(self, event: str, **data) -> None:
        self.log_path.parent.mkdir(exist_ok=True)
        entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **data}
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, default=str) + "\n")

    def _product(self, sku: str):
        p = self.dataset.products[self.dataset.products.sku == sku]
        if p.empty:
            raise KeyError(f"Unknown SKU {sku}")
        return p.iloc[0]

    def list_reorder_candidates(self) -> list[dict]:
        out = []
        for sku in self.dataset.products.sku:
            status = self.stock_status(sku)
            if status["position"] <= status["reorder_point"]:
                out.append(status)
        return sorted(out, key=lambda s: s["weeks_of_cover"])

    def stock_status(self, sku: str) -> dict:
        p = self._product(sku)
        inv = self.dataset.inventory.set_index("sku").loc[sku]
        hist = self.dataset.sales[self.dataset.sales.sku == sku].sort_values("week").units
        forecast = float(np.mean(seasonal_naive(hist, 4)) * 0.5 + hist.iloc[-8:].mean() * 0.5)
        error = float(hist.diff().abs().iloc[-26:].mean())
        lead = int(self.dataset.suppliers.set_index("supplier_id").lead_time_days[p.supplier_id])
        position = int(inv.on_hand + inv.on_order)
        mm = min_max(sku, forecast, error, lead, 1, position, int(p.moq_units), SERVICE_LEVEL)
        return {
            "sku": sku,
            "name": p["name"],
            "on_hand": int(inv.on_hand),
            "on_order": int(inv.on_order),
            "position": position,
            "forecast_per_week": round(forecast),
            "reorder_point": round(mm.reorder_point),
            "max_level": round(mm.max_level),
            "suggested_qty": mm.order_qty,
            "weeks_of_cover": round(inv.on_hand / max(forecast, 1), 1),
            "moq_units": int(p.moq_units),
            "storage": p.storage,
        }

    def compare_quotes(self, sku: str) -> list[dict]:
        q = self.dataset.quotes[self.dataset.quotes.sku == sku].merge(self.dataset.suppliers[["supplier_id", "name", "on_time_rate"]], on="supplier_id")
        price = q.unit_price_eur.min() / q.unit_price_eur
        lead = q.lead_time_days.min() / q.lead_time_days
        q = q.assign(score=(WEIGHTS["price"] * price + WEIGHTS["lead_time"] * lead + WEIGHTS["reliability"] * q.on_time_rate).round(3))
        return q.sort_values("score", ascending=False)[["supplier_id", "name", "unit_price_eur", "lead_time_days", "on_time_rate", "score"]].to_dict("records")

    def draft_purchase_order(self, sku: str, supplier_id: str, qty: int, reason: str) -> dict:
        status = self.stock_status(sku)
        quotes = {q["supplier_id"]: q for q in self.compare_quotes(sku)}
        problems = []
        if supplier_id not in quotes:
            problems.append(f"supplier {supplier_id} has no valid quote for {sku}")
        if qty % status["moq_units"]:
            problems.append(f"qty {qty} is not a multiple of MOQ {status['moq_units']}")
        if status["position"] + qty > status["max_level"] * 1.5:
            problems.append(f"qty would bring position to {status['position'] + qty}, far above max level {status['max_level']}")
        if problems:
            self.log("po_rejected_by_guardrail", sku=sku, supplier_id=supplier_id, qty=qty, problems=problems)
            return {"ok": False, "problems": problems}
        po = PurchaseOrder(f"PO-{len(self.orders) + 1:04d}", sku, supplier_id, qty, quotes[supplier_id]["unit_price_eur"], reason)
        po.status = "awaiting_approval"
        self.orders.append(po)
        self.log("po_drafted", **po.__dict__, value_eur=po.value_eur)
        needs = "manager" if po.value_eur > APPROVAL_THRESHOLD_EUR else "buyer"
        return {"ok": True, "po_id": po.po_id, "value_eur": po.value_eur, "approval_needed_from": needs, "status": po.status}

    def draft_supplier_email(self, po_id: str) -> dict:
        po = next(o for o in self.orders if o.po_id == po_id)
        supplier = self.dataset.suppliers.set_index("supplier_id").loc[po.supplier_id]
        product = self._product(po.sku)
        body = (
            f"Dear {supplier['name']} team,\n\n"
            f"Please find our purchase order {po.po_id} for {po.qty} units of {product['name']} ({po.sku}, GTIN {product.gtin}) "
            f"at EUR {po.unit_price_eur:.2f} per unit, as per your current quote.\n"
            + ("Please note: this is a 2-8C product and must be shipped under controlled temperature.\n" if product.storage == "2-8C" else "")
            + "Could you confirm the delivery date?\n\nKind regards,\nPurchasing, PharmaDistrib"
        )
        self.log("email_drafted", po_id=po_id)
        return {"po_id": po_id, "to": supplier["name"], "subject": f"Purchase order {po.po_id}", "body": body, "status": "draft_not_sent"}

    def approve(self, po_id: str, approver: str) -> PurchaseOrder:
        po = next(o for o in self.orders if o.po_id == po_id)
        po.status = "approved"
        self.log("po_approved", po_id=po_id, approver=approver, value_eur=po.value_eur)
        return po


TOOL_SCHEMAS = [
    {
        "name": "list_reorder_candidates",
        "description": "List SKUs whose stock position is at or below the reorder point, most urgent first.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "stock_status",
        "description": "Stock, forecast, reorder point, max level and suggested order quantity for one SKU.",
        "input_schema": {"type": "object", "properties": {"sku": {"type": "string"}}, "required": ["sku"]},
    },
    {
        "name": "compare_quotes",
        "description": "Valid supplier quotes for a SKU, scored on price (50%), lead time (30%) and on-time delivery (20%).",
        "input_schema": {"type": "object", "properties": {"sku": {"type": "string"}}, "required": ["sku"]},
    },
    {
        "name": "draft_purchase_order",
        "description": "Create a purchase order draft that waits for human approval. Never sends anything.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sku": {"type": "string"},
                "supplier_id": {"type": "string"},
                "qty": {"type": "integer"},
                "reason": {"type": "string", "description": "One sentence explaining the choice of supplier and quantity."},
            },
            "required": ["sku", "supplier_id", "qty", "reason"],
        },
    },
    {
        "name": "draft_supplier_email",
        "description": "Draft (not send) the order email to the supplier for an existing PO draft.",
        "input_schema": {"type": "object", "properties": {"po_id": {"type": "string"}}, "required": ["po_id"]},
    },
]
