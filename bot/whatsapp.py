"""WhatsApp senders.

Production uses the WhatsApp Cloud API (Meta):
  WHATSAPP_TOKEN            permanent/system-user access token
  WHATSAPP_PHONE_NUMBER_ID  the bot's WhatsApp phone number id

DryRunSender records messages instead of sending; it is what tests and
local simulation use, and it never claims a live send happened.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import List, Tuple


class DryRunSender:
    def __init__(self):
        self.sent: List[Tuple[str, str]] = []

    def send_text(self, to_number: str, text: str) -> str:
        self.sent.append((to_number, text))
        print(f"[dry-run WhatsApp] to {to_number}: {text}")
        return f"dry-run-{len(self.sent)}"


class WhatsAppCloudSender:
    def __init__(
        self,
        token: str | None = None,
        phone_number_id: str | None = None,
    ):
        self.token = token or os.environ["WHATSAPP_TOKEN"]
        self.phone_number_id = phone_number_id or os.environ[
            "WHATSAPP_PHONE_NUMBER_ID"
        ]

    def send_text(self, to_number: str, text: str) -> str:
        url = (
            f"https://graph.facebook.com/v21.0/{self.phone_number_id}/messages"
        )
        payload = json.dumps(
            {
                "messaging_product": "whatsapp",
                "to": to_number.lstrip("+"),
                "type": "text",
                "text": {"body": text},
            }
        ).encode()
        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(request) as response:
            body = json.loads(response.read())
        return body["messages"][0]["id"]


def sender_from_env():
    if os.environ.get("WHATSAPP_TOKEN") and os.environ.get(
        "WHATSAPP_PHONE_NUMBER_ID"
    ):
        return WhatsAppCloudSender()
    return DryRunSender()
