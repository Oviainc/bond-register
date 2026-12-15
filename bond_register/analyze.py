"""Register engine: bond records and a limits pack in,
capacity, countdown, release and premium findings out.

Capacity arithmetic: committed capacity is the sum of the
penal sums of the bonds whose status is "live", nothing else.
Free capacity is the aggregate limit minus committed, and is
reported only when the limits config carries that contractor:
with no limits on file the committed total still stands and
free capacity stays unknown, never estimated. A single live
bond above the single-project limit is flagged with its
excess, and a committed total above the aggregate limit is
flagged at contractor level with its excess. A bond exactly
at a limit is inside the limit and is never flagged.

Renewal countdown: a live bond with an expiry date counts
down in three bands, 90, 30 and 7 days, one band per bond,
the tightest band it has entered. A live bond whose expiry
date has already passed is not a renewal: it is a release
candidate (below), because on paper the term has ended and
the bond is still committing capacity.

Release candidates: a live bond is a release candidate when
the register itself proves the work or the term is over:
the project carries a completion date, or the expiry date
has passed. The anchor is the completion date when one is
present, otherwise the expiry date. Capacity trapped is the
bond's own penal sum. The chase stage counts from the
anchor date:

    stage 1  first request    under 30 days
    stage 2  evidence pack    30 to 89 days
    stage 3  escalation       90 to 179 days
    stage 4  long overdue     180 days and over

A released, expired or cancelled bond is never a candidate,
however old its completion date: the release already landed
or the term already closed. One candidate per bond, so
trapped capacity is never counted twice.

Premium re-verification: a premium billed against a bond
whose status is closed (released, expired, cancelled,
never_issued) is flagged at the billed amount: the register
proves the bond is not live, so the billing has nothing to
attach to. A premium billed on a live bond counts as
verified. A closed bond with no premium billed is clean and
is never flagged. Premium dollars and capacity dollars are
different quantities and are totalled separately throughout.

Amounts the input leaves blank stay None: the bond is still
registered, still counted, and excluded from every dollar
total, with the count of unknown-amount bonds reported so
the gap is visible rather than hidden.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .model import Bond, Limits

RENEWAL_BANDS = (7, 30, 90)  # days, tightest first


def renewal_band(days_to_expiry: int) -> int | None:
    """The tightest countdown band a number of days falls in,
    or None when the expiry is further out than 90 days or
    already past (a past expiry is a release matter, handled
    by the candidate rule, not a countdown)."""
    if days_to_expiry < 0:
        return None
    for band in RENEWAL_BANDS:
        if days_to_expiry <= band:
            return band
    return None


def chase_stage(days_since: int) -> tuple[int, str]:
    """Chase stage for a release candidate, counted from its
    anchor date under the table in the module docstring."""
    if days_since < 30:
        return 1, "first request"
    if days_since < 90:
        return 2, "evidence pack"
    if days_since < 180:
        return 3, "escalation"
    return 4, "long overdue"


@dataclass
class Renewal:
    bond: Bond
    days_to_expiry: int
    band: int  # one of RENEWAL_BANDS


@dataclass
class ReleaseCandidate:
    bond: Bond
    anchor_kind: str  # "completion" or "expiry"
    anchor_date: date
    days_since: int
    stage: int
    stage_label: str

    @property
    def trapped(self) -> float | None:
        return self.bond.amount


@dataclass
class PremiumFlag:
    bond: Bond
    dollars: float  # the premium billed on a bond not live


@dataclass
class OverSingle:
    bond: Bond
    excess: float  # penal sum above the single-project limit


@dataclass
class ContractorReport:
    contractor: str
    bonds: list[Bond]
    limits: Limits | None
    today: date
    renewals: list[Renewal] = field(default_factory=list)
    release_candidates: list[ReleaseCandidate] = field(
        default_factory=list)
    premium_flags: list[PremiumFlag] = field(default_factory=list)
    over_single: list[OverSingle] = field(default_factory=list)

    def live_bonds(self) -> list[Bond]:
        return [b for b in self.bonds if b.is_live]

    def closed_bonds(self) -> list[Bond]:
        return [b for b in self.bonds if b.is_closed]

    def unrecognised_bonds(self) -> list[Bond]:
        return [b for b in self.bonds if not b.status_recognised]

    def committed(self) -> float:
        return round(sum(b.amount for b in self.live_bonds()
                         if b.amount is not None), 2)

    def committed_unknown_amounts(self) -> int:
        return sum(1 for b in self.live_bonds() if b.amount is None)

    def free_capacity(self) -> float | None:
        if self.limits is None or self.limits.aggregate_limit is None:
            return None
        return round(self.limits.aggregate_limit - self.committed(), 2)

    def over_aggregate_excess(self) -> float | None:
        """Dollars committed above the aggregate limit, or None
        when the contractor is inside the limit or has no
        aggregate limit on file. Exactly at the limit is
        inside it."""
        if self.limits is None or self.limits.aggregate_limit is None:
            return None
        excess = round(self.committed() - self.limits.aggregate_limit, 2)
        return excess if excess > 0 else None

    def trapped_total(self) -> float:
        return round(sum(c.trapped for c in self.release_candidates
                         if c.trapped is not None), 2)

    def premiums_flagged(self) -> tuple[int, float]:
        return len(self.premium_flags), round(
            sum(f.dollars for f in self.premium_flags), 2)

    def premiums_verified(self) -> tuple[int, float]:
        rows = [b for b in self.live_bonds()
                if b.premium_billed is not None]
        return len(rows), round(sum(b.premium_billed for b in rows), 2)

    def releases_obtained(self) -> tuple[int, float]:
        rows = [b for b in self.bonds if b.status == "released"]
        return len(rows), round(
            sum(b.amount for b in rows if b.amount is not None), 2)

    def live_by_obligee(self) -> list[tuple[str, int, float, int]]:
        """Live bonds grouped by obligee: (obligee, bond count,
        penal-sum total, bonds with no amount on file)."""
        groups: dict[str, list[Bond]] = {}
        for bond in self.live_bonds():
            groups.setdefault(bond.obligee, []).append(bond)
        result = []
        for obligee, rows in groups.items():
            total = round(sum(b.amount for b in rows
                              if b.amount is not None), 2)
            unknown = sum(1 for b in rows if b.amount is None)
            result.append((obligee, len(rows), total, unknown))
        return sorted(result, key=lambda row: row[0].lower())


def analyze_contractor(contractor: str, bonds: list[Bond],
                       limits: Limits | None,
                       today: date) -> ContractorReport:
    report = ContractorReport(contractor=contractor,
                              bonds=list(bonds), limits=limits,
                              today=today)
    single_limit = limits.single_limit if limits else None

    for bond in report.live_bonds():
        if bond.expiry_date is not None:
            days = (bond.expiry_date - today).days
            band = renewal_band(days)
            if band is not None:
                report.renewals.append(Renewal(
                    bond=bond, days_to_expiry=days, band=band))

        anchor_kind, anchor_date = None, None
        if bond.completion_date is not None:
            anchor_kind, anchor_date = "completion", bond.completion_date
        elif bond.expiry_date is not None and bond.expiry_date < today:
            anchor_kind, anchor_date = "expiry", bond.expiry_date
        if anchor_date is not None:
            days_since = (today - anchor_date).days
            stage, label = chase_stage(days_since)
            report.release_candidates.append(ReleaseCandidate(
                bond=bond, anchor_kind=anchor_kind,
                anchor_date=anchor_date, days_since=days_since,
                stage=stage, stage_label=label))

        if single_limit is not None and bond.amount is not None \
                and bond.amount > single_limit:
            report.over_single.append(OverSingle(
                bond=bond,
                excess=round(bond.amount - single_limit, 2)))

    for bond in report.closed_bonds():
        if bond.premium_billed is not None and bond.premium_billed > 0:
            report.premium_flags.append(PremiumFlag(
                bond=bond, dollars=bond.premium_billed))

    report.renewals.sort(key=lambda r: (r.days_to_expiry,
                                        r.bond.bond_id))
    report.release_candidates.sort(key=lambda c: (-c.days_since,
                                                  c.bond.bond_id))
    report.premium_flags.sort(key=lambda f: f.bond.bond_id)
    report.over_single.sort(key=lambda o: o.bond.bond_id)
    return report
