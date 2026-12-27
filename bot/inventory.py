"""Inventory backends.

Sheet layout (Boxing Bootcamp Inventory, Sheet1):
    Pack            | Required pack size | Price | Spots remaining
    4-class pack    | 4                  | 80    | 20
    8-class pack    | 8                  | 140   | 15
    12-class pack   | 12                 | 180   | 10

One approved order deducts exactly one spot from that pack's row.
"""

from __future__ import annotations

import json
import os
import subprocess
from typing import Dict


class InMemoryInventory:
    """For tests and local simulation."""

    def __init__(self, spots: Dict[int, int] | None = None):
        self.spots = dict(spots or {4: 20, 8: 15, 12: 10})

    def spots_remaining(self, pack_size: int) -> int:
        return self.spots[pack_size]

    def deduct_one_spot(self, pack_size: int) -> int:
        if self.spots[pack_size] <= 0:
            raise ValueError(f"{pack_size}-class pack is sold out")
        self.spots[pack_size] -= 1
        return self.spots[pack_size]


# Row (1-based) of each pack size in Sheet1; column D is "Spots remaining".
PACK_ROWS = {4: 2, 8: 3, 12: 4}


class GoogleSheetsInventory:
    """Google Sheets backend using a service account.

    Env vars:
      GOOGLE_SHEET_ID               spreadsheet id
      GOOGLE_SERVICE_ACCOUNT_JSON   path to service-account key file
    Requires: pip install google-api-python-client google-auth
    Share the sheet with the service account's email as an editor.
    """

    def __init__(self, sheet_id: str | None = None, tab: str = "Sheet1"):
        self.sheet_id = sheet_id or os.environ["GOOGLE_SHEET_ID"]
        self.tab = tab
        self._service = None

    def _sheets(self):
        if self._service is None:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build

            creds = service_account.Credentials.from_service_account_file(
                os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"],
                scopes=["https://www.googleapis.com/auth/spreadsheets"],
            )
            self._service = build("sheets", "v4", credentials=creds)
        return self._service.spreadsheets()

    def _cell(self, pack_size: int) -> str:
        return f"{self.tab}!D{PACK_ROWS[pack_size]}"

    def spots_remaining(self, pack_size: int) -> int:
        result = (
            self._sheets()
            .values()
            .get(spreadsheetId=self.sheet_id, range=self._cell(pack_size))
            .execute()
        )
        return int(result["values"][0][0])

    def deduct_one_spot(self, pack_size: int) -> int:
        new_value = self.spots_remaining(pack_size) - 1
        if new_value < 0:
            raise ValueError(f"{pack_size}-class pack is sold out")
        (
            self._sheets()
            .values()
            .update(
                spreadsheetId=self.sheet_id,
                range=self._cell(pack_size),
                valueInputOption="RAW",
                body={"values": [[new_value]]},
            )
            .execute()
        )
        return new_value


class HatchCliSheetsInventory:
    """Sheets backend via the Muse Google Sheets connector CLI.

    Used for the live test in the Muse environment, where Sheets access
    goes through `hatch_gws_cli` instead of a service account.
    Env vars: GOOGLE_SHEET_ID, HATCH_GWS_CLI (default /opt/hatch/bin/hatch_gws_cli)
    """

    def __init__(self, sheet_id: str | None = None, tab: str = "Sheet1"):
        self.sheet_id = sheet_id or os.environ["GOOGLE_SHEET_ID"]
        self.tab = tab
        self.cli = os.environ.get("HATCH_GWS_CLI", "/opt/hatch/bin/hatch_gws_cli")

    def _run(self, *args: str) -> dict:
        out = subprocess.run(
            [self.cli, "sheets", *args], capture_output=True, text=True, check=True
        )
        return json.loads(out.stdout)

    def _cell(self, pack_size: int) -> str:
        return f"{self.tab}!D{PACK_ROWS[pack_size]}"

    def spots_remaining(self, pack_size: int) -> int:
        result = self._run(
            "spreadsheets",
            "values",
            "get",
            "--params",
            json.dumps(
                {"spreadsheetId": self.sheet_id, "range": self._cell(pack_size)}
            ),
        )
        return int(result["values"][0][0])

    def deduct_one_spot(self, pack_size: int) -> int:
        new_value = self.spots_remaining(pack_size) - 1
        if new_value < 0:
            raise ValueError(f"{pack_size}-class pack is sold out")
        self._run(
            "spreadsheets",
            "values",
            "update",
            "--params",
            json.dumps(
                {
                    "spreadsheetId": self.sheet_id,
                    "range": self._cell(pack_size),
                    "valueInputOption": "RAW",
                }
            ),
            "--json",
            json.dumps({"values": [[new_value]]}),
        )
        # Read back to verify the write landed.
        verified = self.spots_remaining(pack_size)
        if verified != new_value:
            raise RuntimeError(
                f"Sheet update not verified: expected {new_value}, read {verified}"
            )
        return verified
