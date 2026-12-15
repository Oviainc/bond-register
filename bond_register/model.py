"""Bond records and limit packs: CSV rows in, typed objects
out. Pure stdlib.

Bonds CSV columns (header row required):

    bond_id, contractor, project, obligee, amount,
    premium_billed, rate, issue_date, expiry_date,
    completion_basis, status, completion_date

    bond_id          the bond's own number, as written
    contractor       the firm the bond belongs to (rows are
                     grouped by it; one file may carry a whole
                     broker book)
    project          the project the bond covers
    obligee          who the bond protects (public owner,
                     municipality, lender), as written
    amount           penal sum: the capacity the bond commits
                     while it is live; may be blank
    premium_billed   premium billed for the current period;
                     may be blank (nothing billed on file)
    rate             premium rate as written in the source,
                     kept as text: the register never
                     recomputes a premium from it
    issue_date       YYYY-MM-DD; blank on a bond never issued
    expiry_date      YYYY-MM-DD for date-basis bonds; blank
                     for completion-basis bonds
    completion_basis "date" or "completion": how the bond's
                     term ends on paper
    status           live / released / expired / cancelled /
                     never_issued (see the status rule below)
    completion_date  YYYY-MM-DD the project completed, when
                     it has; blank while the work runs

Status rule (deterministic, documented, never guessed): only
"live" commits capacity and only "live" makes a billed premium
verified. The closed statuses (released, expired, cancelled,
never_issued) commit nothing, and a premium billed against one
of them is flagged. A status outside that list is not guessed
at: the bond is held out of every total and the register names
it as unrecognised, so a typo in the source can never silently
become capacity or premium.

Limits config, CSV or JSON, one entry per contractor:

    contractor, single_limit, aggregate_limit

    single_limit     largest penal sum granted on one project
    aggregate_limit  largest total of live penal sums granted

The JSON form accepts a list of objects with those keys, an
object with a "limits" list, or an object mapping each
contractor name to an object with the two limit keys.

A contractor with no limits entry is reported with committed
capacity shown and free capacity unknown. The register never
invents a limit the config does not carry.

No-invention rule, same discipline as the seat sentinel and
the AP sentinel: a field the CSV leaves blank stays None on
the record. Analysis never fills a gap with an assumed value:
a bond with no amount is still registered and counted, and
is excluded from every dollar total.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REQUIRED_COLUMNS = [
    "bond_id", "contractor", "project", "obligee", "amount",
    "premium_billed", "rate", "issue_date", "expiry_date",
    "completion_basis", "status", "completion_date",
]

LIMIT_COLUMNS = ["contractor", "single_limit", "aggregate_limit"]

LIVE_STATUS = "live"
CLOSED_STATUSES = {"released", "expired", "cancelled", "never_issued"}


def _clean(value) -> str:
    return ("" if value is None else str(value)).strip()


def _money_or_none(value) -> float | None:
    raw = _clean(value).replace("$", "").replace(",", "")
    if not raw:
        return None
    try:
        return round(float(raw), 2)
    except ValueError:
        return None


def _date_or_none(value) -> date | None:
    raw = _clean(value)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


@dataclass
class Bond:
    bond_id: str
    contractor: str
    project: str
    obligee: str
    source_row: int  # 1-based data row in the source file
    amount: float | None = None  # penal sum, capacity committed
    premium_billed: float | None = None
    rate: str = ""  # as written in the source, never recomputed
    issue_date: date | None = None
    expiry_date: date | None = None
    completion_basis: str = ""  # "date" / "completion" / ""
    status: str = ""  # normalised lower-case, as documented above
    completion_date: date | None = None

    @property
    def is_live(self) -> bool:
        return self.status == LIVE_STATUS

    @property
    def is_closed(self) -> bool:
        return self.status in CLOSED_STATUSES

    @property
    def status_recognised(self) -> bool:
        return self.is_live or self.is_closed


@dataclass
class Limits:
    contractor: str
    single_limit: float | None = None
    aggregate_limit: float | None = None


def bond_from_row(row: dict, source_row: int) -> Bond:
    return Bond(
        bond_id=_clean(row.get("bond_id")),
        contractor=_clean(row.get("contractor")),
        project=_clean(row.get("project")),
        obligee=_clean(row.get("obligee")),
        source_row=source_row,
        amount=_money_or_none(row.get("amount")),
        premium_billed=_money_or_none(row.get("premium_billed")),
        rate=_clean(row.get("rate")),
        issue_date=_date_or_none(row.get("issue_date")),
        expiry_date=_date_or_none(row.get("expiry_date")),
        completion_basis=_clean(row.get("completion_basis")).lower(),
        status=_clean(row.get("status")).lower(),
        completion_date=_date_or_none(row.get("completion_date")),
    )


def load_bonds(path: Path) -> list[Bond]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED_COLUMNS
                   if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                f"{path.name}: missing required column(s): "
                f"{', '.join(missing)}")
        return [bond_from_row(row, i + 1)
                for i, row in enumerate(reader) if any(row.values())]


def _limits_from_entry(contractor: str, entry: dict) -> Limits:
    return Limits(
        contractor=_clean(contractor),
        single_limit=_money_or_none(entry.get("single_limit")),
        aggregate_limit=_money_or_none(entry.get("aggregate_limit")),
    )


def load_limits(path: Path) -> dict[str, Limits]:
    """Read a limits config, CSV or JSON, keyed by contractor
    name exactly as written in the bonds file."""
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        entries: dict[str, dict] = {}
        if isinstance(data, dict) and "limits" in data:
            data = data["limits"]
        if isinstance(data, list):
            for entry in data:
                entries[_clean(entry.get("contractor"))] = entry
        elif isinstance(data, dict):
            entries = dict(data)
        else:
            raise ValueError(f"{path.name}: unrecognised limits JSON")
        return {name: _limits_from_entry(name, entry)
                for name, entry in entries.items() if name}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in LIMIT_COLUMNS
                   if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                f"{path.name}: missing required column(s): "
                f"{', '.join(missing)}")
        limits: dict[str, Limits] = {}
        for row in reader:
            if any(row.values()):
                entry = _limits_from_entry(row.get("contractor"), row)
                if entry.contractor:
                    limits[entry.contractor] = entry
        return limits
