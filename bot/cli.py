"""Local test / simulation CLI.

Examples:
  # Simulate an invalid then a valid order, in-memory inventory, dry-run send
  python3 -m bot.cli simulate --number +14155550123

  # Live Sheet test: valid order, print confirmation draft, wait for approval
  GOOGLE_SHEET_ID=... python3 -m bot.cli test-order \
      --number +14155550123 --name Bongie --pack 8 --backend hatch
"""

from __future__ import annotations

import argparse
import os
import sys

from .core import OrderingBot
from .inventory import (
    GoogleSheetsInventory,
    HatchCliSheetsInventory,
    InMemoryInventory,
)
from .whatsapp import DryRunSender, sender_from_env


def simulate(number: str) -> int:
    inventory = InMemoryInventory()
    sender = DryRunSender()
    bot = OrderingBot(inventory, sender)

    print(f"Spots before: {inventory.spots}")
    bad = bot.handle_order_message(number, "I want 5 classes")
    print(f"Invalid order (5 classes) accepted={bad.accepted}: {bad.reply_text}")
    print(f"Spots after invalid order: {inventory.spots} (unchanged)")

    good = bot.handle_order_message(number, "ORDER 8", customer_name="Bongie")
    print(f"Valid order accepted={good.accepted}: {good.reply_text}")
    print(f"Spots before approval: {inventory.spots} (not deducted yet)")
    print(f"Messages sent before approval: {len(sender.sent)} (none)")

    order = bot.approve_order(good.order.order_id)
    print(f"Approved. Spots after approval: {inventory.spots}")
    print(f"Confirmation sent to {order.customer_number}: "
          f"{order.confirmation_text()}")
    return 0


def test_order(number: str, name: str, pack: int, backend: str) -> int:
    if backend == "hatch":
        inventory = HatchCliSheetsInventory()
    elif backend == "google":
        inventory = GoogleSheetsInventory()
    else:
        inventory = InMemoryInventory()
    sender = sender_from_env()
    bot = OrderingBot(inventory, sender)

    bad = bot.handle_order_message(number, "I want 5 classes", customer_name=name)
    print(f"Invalid order (5 classes) accepted={bad.accepted}: {bad.reply_text}")

    before = inventory.spots_remaining(pack)
    print(f"{pack}-class spots before: {before}")
    result = bot.handle_order_message(
        number, f"ORDER {pack}", customer_name=name
    )
    print(f"Valid order accepted={result.accepted}: {result.reply_text}")
    if not result.accepted:
        return 1
    order = result.order
    print(f"Confirmation draft (not sent): {order.confirmation_text()}")
    print(f"On approval: spots {before} -> {before - 1}, confirmation sent "
          f"to {number}.")
    answer = input("Approve this order? [y/N] ").strip().lower()
    if answer != "y":
        bot.reject_order(order.order_id)
        print("Rejected. No deduction, no confirmation sent.")
        return 0
    approved = bot.approve_order(order.order_id)
    print(f"Approved. Spots now: {approved.spots_remaining_after}")
    print(f"Confirmation: {approved.confirmation_text()}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sim = sub.add_parser("simulate")
    sim.add_argument("--number", required=True)
    test = sub.add_parser("test-order")
    test.add_argument("--number", required=True)
    test.add_argument("--name", default="Bongie")
    test.add_argument("--pack", type=int, default=8)
    test.add_argument(
        "--backend", choices=["memory", "hatch", "google"], default="memory"
    )
    args = parser.parse_args(argv)
    if args.command == "simulate":
        return simulate(args.number)
    return test_order(args.number, args.name, args.pack, args.backend)


if __name__ == "__main__":
    sys.exit(main())
