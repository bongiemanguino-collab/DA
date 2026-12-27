"""WhatsApp Cloud API webhook server (stdlib only).

Run:  python3 -m bot.webhook
Env:  WHATSAPP_VERIFY_TOKEN, COACH_NUMBER (admin who approves orders),
      plus the sender/inventory env vars from bot/whatsapp.py and
      bot/inventory.py. PORT defaults to 8080.

Flow:
  Customer -> "ORDER 8"          bot validates pack size, order pending,
                                  coach is asked to approve.
  Coach    -> "APPROVE <id>"     one spot deducted in the Sheet, then the
                                  confirmation is sent to the customer.
  Coach    -> "REJECT <id>"      no deduction, no confirmation.
  Customer -> "ORDER 5"          rejected: packs are 4, 8, or 12 only.
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from .core import OrderingBot
from .inventory import GoogleSheetsInventory
from .whatsapp import sender_from_env

COACH_NUMBER = os.environ.get("COACH_NUMBER", "")
bot = OrderingBot(GoogleSheetsInventory(), sender_from_env())


def handle_message(from_number: str, text: str, name: str | None = None) -> None:
    text = (text or "").strip()
    upper = text.upper()
    if from_number == COACH_NUMBER.lstrip("+") and upper.startswith(
        ("APPROVE ", "REJECT ")
    ):
        action, order_id = upper.split(maxsplit=1)
        try:
            if action == "APPROVE":
                order = bot.approve_order(order_id.lower())
                bot.sender.send_text(
                    COACH_NUMBER,
                    f"Approved {order.order_id}: {order.pack_size}-class pack, "
                    f"{order.spots_remaining_after} spots remaining. "
                    f"Confirmation sent to {order.customer_number}.",
                )
            else:
                bot.reject_order(order_id.lower())
                bot.sender.send_text(COACH_NUMBER, f"Rejected {order_id.lower()}.")
        except (KeyError, ValueError) as exc:
            bot.sender.send_text(COACH_NUMBER, f"Could not {action.lower()}: {exc}")
        return

    result = bot.handle_order_message(from_number, text, customer_name=name)
    bot.sender.send_text(from_number, result.reply_text)
    if result.accepted and result.order is not None and COACH_NUMBER:
        order = result.order
        bot.sender.send_text(
            COACH_NUMBER,
            f"New order {order.order_id}: {order.pack_size}-class pack "
            f"(${order.price}) for {order.customer_number}. "
            f"Reply 'APPROVE {order.order_id}' to deduct one spot and send "
            f"the confirmation, or 'REJECT {order.order_id}'.",
        )


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # webhook verification
        params = parse_qs(urlparse(self.path).query)
        if (
            params.get("hub.mode") == ["subscribe"]
            and params.get("hub.verify_token")
            == [os.environ.get("WHATSAPP_VERIFY_TOKEN", "")]
        ):
            body = params.get("hub.challenge", [""])[0].encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(403)
            self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                contacts = {
                    c.get("wa_id"): c.get("profile", {}).get("name")
                    for c in value.get("contacts", [])
                }
                for message in value.get("messages", []):
                    if message.get("type") == "text":
                        handle_message(
                            message["from"],
                            message["text"]["body"],
                            name=contacts.get(message["from"]),
                        )
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):  # keep logs quiet
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"WhatsApp bot webhook listening on :{port}")
    HTTPServer(("", port), Handler).serve_forever()
