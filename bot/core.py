"""Core ordering logic for the boxing bootcamp WhatsApp bot.

Rules enforced here:
- Class packs are sold only in sizes of 4, 8, or 12 classes.
  Any other size (e.g. 5 classes) is rejected and nothing is deducted.
- A valid order becomes *pending*. No confirmation is sent and no spot
  is deducted until the coach approves the order.
- On approval, exactly one spot is deducted from that pack's
  "Spots remaining" in inventory, then the confirmation is sent.
- On rejection, nothing is deducted and no confirmation is sent.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Dict, Optional, Protocol


PACK_PRICES = {4: 80, 8: 140, 12: 180}
VALID_PACK_SIZES = tuple(sorted(PACK_PRICES))


class Inventory(Protocol):
    """Inventory backend: spots remaining per pack size."""

    def spots_remaining(self, pack_size: int) -> int: ...

    def deduct_one_spot(self, pack_size: int) -> int:
        """Deduct one spot and return the new spots-remaining count."""
        ...


class Sender(Protocol):
    """Message sender (WhatsApp Cloud API in production, dry-run in tests)."""

    def send_text(self, to_number: str, text: str) -> str:
        """Send a text message; return a message/provider id."""
        ...


@dataclass
class Order:
    customer_number: str
    pack_size: int
    price: int
    customer_name: Optional[str] = None
    order_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    status: str = "pending_approval"  # pending_approval | confirmed | rejected
    spots_remaining_after: Optional[int] = None

    def confirmation_text(self) -> str:
        name = self.customer_name or "there"
        spots = self.spots_remaining_after
        spots_line = (
            f" Spots remaining for the {self.pack_size}-class pack: {spots}."
            if spots is not None
            else ""
        )
        return (
            f"Hi {name}, your boxing bootcamp order is confirmed: "
            f"{self.pack_size}-class pack (${self.price}).{spots_line} "
            f"Reply here if you need to reschedule. Thanks!"
        )


@dataclass
class OrderResult:
    accepted: bool
    reply_text: str
    order: Optional[Order] = None


_NUMBER_RE = re.compile(r"\b(\d{1,3})\b")


def parse_pack_size(message: str) -> Optional[int]:
    """Extract the requested number of classes from an order message.

    Accepts forms like "ORDER 8", "8-class pack", "I want 12 classes",
    "sign me up for the 4 pack". Returns None if no number is present.
    """
    if not message:
        return None
    match = _NUMBER_RE.search(message)
    if not match:
        return None
    return int(match.group(1))


def rejection_text(requested: Optional[int]) -> str:
    sizes = ", ".join(str(s) for s in VALID_PACK_SIZES)
    if requested is None:
        return (
            f"Sorry, I couldn't tell which pack you want. "
            f"Boxing bootcamp packs come in {sizes} classes. "
            f"Reply e.g. 'ORDER 8' to book the 8-class pack."
        )
    return (
        f"Sorry, we don't sell a {requested}-class pack. "
        f"Boxing bootcamp packs come in {sizes} classes only. "
        f"Reply e.g. 'ORDER 8' to book the 8-class pack."
    )


class OrderingBot:
    def __init__(self, inventory: Inventory, sender: Sender):
        self.inventory = inventory
        self.sender = sender
        self.pending: Dict[str, Order] = {}

    def handle_order_message(
        self,
        customer_number: str,
        message: str,
        customer_name: Optional[str] = None,
    ) -> OrderResult:
        """Validate an incoming order. Valid orders wait for approval."""
        requested = parse_pack_size(message)
        if requested not in PACK_PRICES:
            return OrderResult(False, rejection_text(requested))

        if self.inventory.spots_remaining(requested) <= 0:
            return OrderResult(
                False,
                f"Sorry, the {requested}-class pack is sold out. "
                f"Reply with another pack size (4, 8, or 12) and I'll check spots.",
            )

        order = Order(
            customer_number=customer_number,
            pack_size=requested,
            price=PACK_PRICES[requested],
            customer_name=customer_name,
        )
        self.pending[order.order_id] = order
        return OrderResult(
            True,
            (
                f"Order {order.order_id} received: {requested}-class pack "
                f"(${order.price}). Waiting for coach approval before "
                f"confirmation is sent."
            ),
            order,
        )

    def approve_order(self, order_id: str) -> Order:
        """Approve a pending order: deduct one spot, then send confirmation."""
        order = self.pending.pop(order_id, None)
        if order is None:
            raise KeyError(f"No pending order with id {order_id!r}")
        if self.inventory.spots_remaining(order.pack_size) <= 0:
            order.status = "rejected"
            raise ValueError(f"{order.pack_size}-class pack sold out before approval")
        order.spots_remaining_after = self.inventory.deduct_one_spot(order.pack_size)
        order.status = "confirmed"
        self.sender.send_text(order.customer_number, order.confirmation_text())
        return order

    def reject_order(self, order_id: str) -> Order:
        """Reject a pending order: no deduction, no confirmation."""
        order = self.pending.pop(order_id, None)
        if order is None:
            raise KeyError(f"No pending order with id {order_id!r}")
        order.status = "rejected"
        return order
