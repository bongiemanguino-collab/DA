# Boxing Bootcamp WhatsApp Ordering Bot

WhatsApp ordering bot for boxing bootcamp class packs. It enforces the
required pack sizes, keeps the Google Sheet inventory ("spots remaining")
up to date, and only sends an order confirmation after the coach approves
the order.

## Rules

- Packs are sold in **4, 8, or 12 classes only** ($80 / $140 / $180).
  Any other size (e.g. "5 classes") is rejected; nothing is deducted.
- A valid order (e.g. `ORDER 8`) becomes **pending approval**. No
  confirmation is sent and no spot is deducted yet.
- The coach approves (`APPROVE <order-id>`): exactly **one spot** is
  deducted from that pack's row in the inventory Sheet, then the
  confirmation message is sent to the customer.
- The coach rejects (`REJECT <order-id>`): no deduction, no confirmation.
- Sold-out packs (0 spots remaining) are rejected.

## Inventory Sheet

Google Sheet "Boxing Bootcamp Inventory", tab `Sheet1`:

| Pack | Required pack size | Price | Spots remaining |
| --- | --- | --- | --- |
| 4-class pack | 4 | 80 | 20 |
| 8-class pack | 8 | 140 | 15 |
| 12-class pack | 12 | 180 | 10 |

## Layout

- `bot/core.py` — pack-size enforcement, pending/approve/reject flow,
  confirmation text.
- `bot/inventory.py` — in-memory (tests), Google Sheets service-account,
  and Muse Sheets-connector backends.
- `bot/whatsapp.py` — WhatsApp Cloud API sender; dry-run sender when no
  Cloud API credentials are configured (records messages, sends nothing).
- `bot/webhook.py` — WhatsApp Cloud API webhook server (stdlib only).
- `bot/cli.py` — local simulation and live Sheet test order.
- `tests/test_bot.py` — unit tests.

## Test it locally

```bash
python3 -m unittest discover -s tests -v
python3 -m bot.cli simulate --number +14155550123
```

Simulation shows: a 5-class order rejected with spots unchanged, an
8-class order held pending approval with nothing sent or deducted, then
approval deducting one spot (15 → 14) and sending the confirmation
(dry-run unless WhatsApp Cloud API credentials are set).

## Run it for real

1. Create a Meta app with WhatsApp, get a phone number id and a
   permanent access token, and point the webhook at `bot/webhook.py`
   (`python3 -m bot.webhook`, behind HTTPS).
2. Create a Google service account, share the inventory Sheet with it as
   editor, and download its key.
3. Copy `.env.example` to `.env` and fill in the values, then export them
   in your shell / process manager.

Without `WHATSAPP_TOKEN` / `WHATSAPP_PHONE_NUMBER_ID` the bot runs in
dry-run mode and logs the confirmation it would send instead of sending
it live.
