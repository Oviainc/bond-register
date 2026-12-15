"""Outputs: the dated bond register (Markdown + JSON) and the
release chase list draft (Markdown) for one contractor.

Every number in these files comes from the input CSV, the
limits config, or the arithmetic in analyze.py. A value the
input does not contain is rendered as "unknown", never filled
in. The dollar figures are the contractor's own bond data
(capacity and premiums), never a price. The chase list is a
draft for one human approval: nothing in it is sent anywhere,
and the register states on its face that the surety alone
underwrites and releases.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from .analyze import ContractorReport
from .model import Bond

STAGE_ACTIONS = {
    1: "Send the first release request with the completion "
       "certificate or the obligee's acceptance on file.",
    2: "Assemble and send the evidence pack: substantial "
       "completion, obligee acceptance, lien period run.",
    3: "Escalate in writing to the obligee and the surety: "
       "capacity stays committed until the release lands.",
    4: "Long overdue: raise it with the broker and the surety "
       "in writing, and count the trapped capacity in the "
       "next bid decision.",
}


def slugify(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    plain = "".join(ch for ch in decomposed
                    if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    return slug or "contractor"


def _money(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value < 0:
        return f"-${abs(value):,.2f}"
    return f"${value:,.2f}"


def _bond_dict(bond: Bond) -> dict:
    return {
        "source_row": bond.source_row,
        "bond_id": bond.bond_id,
        "contractor": bond.contractor,
        "project": bond.project,
        "obligee": bond.obligee,
        "amount": bond.amount,
        "premium_billed": bond.premium_billed,
        "rate": bond.rate,
        "issue_date": bond.issue_date.isoformat()
        if bond.issue_date else None,
        "expiry_date": bond.expiry_date.isoformat()
        if bond.expiry_date else None,
        "completion_basis": bond.completion_basis,
        "status": bond.status,
        "completion_date": bond.completion_date.isoformat()
        if bond.completion_date else None,
    }


def _bond_line(bond: Bond) -> str:
    return (f"{bond.bond_id or 'no bond number'} · "
            f"{bond.project or 'no project'} · "
            f"{bond.obligee or 'no obligee'} · {_money(bond.amount)}")


def register_dict(report: ContractorReport, run_date: date) -> dict:
    flagged_count, flagged_dollars = report.premiums_flagged()
    verified_count, verified_dollars = report.premiums_verified()
    obtained_count, obtained_dollars = report.releases_obtained()
    limits = report.limits
    return {
        "contractor": report.contractor,
        "register_date": run_date.isoformat(),
        "bonds_read": len(report.bonds),
        "bonds_live": len(report.live_bonds()),
        "bonds_closed": len(report.closed_bonds()),
        "limits": None if limits is None else {
            "single_limit": limits.single_limit,
            "aggregate_limit": limits.aggregate_limit,
        },
        "capacity": {
            "committed": report.committed(),
            "free": report.free_capacity(),
            "over_aggregate_excess": report.over_aggregate_excess(),
            "live_bonds_unknown_amount":
                report.committed_unknown_amounts(),
        },
        "bonds_live_by_obligee": [
            {"obligee": obligee, "bonds": count, "amount": total,
             "bonds_unknown_amount": unknown}
            for obligee, count, total, unknown
            in report.live_by_obligee()
        ],
        "renewals": [
            {"bond": _bond_dict(r.bond),
             "days_to_expiry": r.days_to_expiry, "band": r.band}
            for r in report.renewals
        ],
        "release_candidates": [
            {"bond": _bond_dict(c.bond),
             "anchor_kind": c.anchor_kind,
             "anchor_date": c.anchor_date.isoformat(),
             "days_since": c.days_since, "stage": c.stage,
             "stage_label": c.stage_label, "trapped": c.trapped}
            for c in report.release_candidates
        ],
        "capacity_trapped": report.trapped_total(),
        "premium_flags": [
            {"bond": _bond_dict(f.bond), "dollars": f.dollars}
            for f in report.premium_flags
        ],
        "premiums_flagged": {"bonds": flagged_count,
                             "dollars": flagged_dollars},
        "premiums_verified": {"bonds": verified_count,
                              "dollars": verified_dollars},
        "over_single_limit": [
            {"bond": _bond_dict(o.bond),
             "single_limit": limits.single_limit if limits else None,
             "excess": o.excess}
            for o in report.over_single
        ],
        "releases_obtained": {"bonds": obtained_count,
                              "dollars": obtained_dollars},
        "unrecognised_status_bonds": [
            _bond_dict(b) for b in report.unrecognised_bonds()
        ],
    }


def register_markdown(report: ContractorReport, run_date: date) -> str:
    data = register_dict(report, run_date)
    capacity = data["capacity"]
    limits = report.limits
    lines = [
        f"# Bond register: {report.contractor}",
        f"Dated: {run_date.isoformat()} · Bonds read: "
        f"{data['bonds_read']} ({data['bonds_live']} live, "
        f"{data['bonds_closed']} closed)",
        "",
        "## Capacity",
    ]
    if limits is None:
        lines.append("- Limits: not on file for this contractor. "
                     "Committed capacity is shown; free capacity "
                     "is unknown and is never estimated.")
    else:
        lines.append(f"- Single-project limit: "
                     f"{_money(limits.single_limit)}")
        lines.append(f"- Aggregate limit: "
                     f"{_money(limits.aggregate_limit)}")
    lines.append(f"- Committed (live penal sums): "
                 f"**{_money(capacity['committed'])}**")
    lines.append(f"- Free capacity: "
                 f"**{_money(capacity['free'])}**")
    if capacity["over_aggregate_excess"] is not None:
        lines.append(f"- OVER THE AGGREGATE LIMIT by "
                     f"**{_money(capacity['over_aggregate_excess'])}**")
    if capacity["live_bonds_unknown_amount"]:
        lines.append(
            f"- {capacity['live_bonds_unknown_amount']} live "
            f"bond(s) carry no amount in the input and are "
            f"excluded from the committed total.")
    for over in report.over_single:
        lines.append(f"- OVER THE SINGLE-PROJECT LIMIT: "
                     f"{_bond_line(over.bond)} · excess "
                     f"{_money(over.excess)}")

    lines += ["", "## Bonds live by obligee"]
    if not data["bonds_live_by_obligee"]:
        lines.append("- No live bonds in this run.")
    for row in data["bonds_live_by_obligee"]:
        suffix = (f" · {row['bonds_unknown_amount']} with no "
                  f"amount on file"
                  if row["bonds_unknown_amount"] else "")
        lines.append(f"- {row['obligee']}: {row['bonds']} bond(s), "
                     f"{_money(row['amount'])}{suffix}")

    lines += ["", "## Renewals and continuations"]
    if not report.renewals:
        lines.append("- No live bond expires inside 90 days.")
    for renewal in report.renewals:
        bond = renewal.bond
        lines.append(
            f"- {_bond_line(bond)} · expires "
            f"{bond.expiry_date.isoformat()} · "
            f"{renewal.days_to_expiry} day(s) left · "
            f"inside {renewal.band} days")

    lines += ["", "## Releases in flight"]
    if not report.release_candidates:
        lines.append("- No release candidates: no live bond sits "
                     "on a completed project or a passed expiry.")
    for cand in report.release_candidates:
        anchor = ("project completed"
                  if cand.anchor_kind == "completion"
                  else "expiry passed")
        lines.append(
            f"- {_bond_line(cand.bond)} · {anchor} "
            f"{cand.anchor_date.isoformat()} · "
            f"{cand.days_since} day(s) ago · stage {cand.stage} "
            f"({cand.stage_label}) · capacity trapped "
            f"{_money(cand.trapped)}")
    lines.append(f"- Total capacity trapped in unreleased bonds: "
                 f"**{_money(data['capacity_trapped'])}**")

    lines += ["", "## Premiums"]
    lines.append(f"- Verified (billed on live bonds): "
                 f"{data['premiums_verified']['bonds']} bond(s), "
                 f"{_money(data['premiums_verified']['dollars'])}")
    lines.append(f"- Flagged (billed on bonds no longer live): "
                 f"{data['premiums_flagged']['bonds']} bond(s), "
                 f"{_money(data['premiums_flagged']['dollars'])}")
    for flag in report.premium_flags:
        lines.append(f"  - FLAGGED: {_bond_line(flag.bond)} · "
                     f"status {flag.bond.status} · premium billed "
                     f"{_money(flag.dollars)}")

    obtained = data["releases_obtained"]
    lines += ["", "## Releases obtained",
              f"- Bonds at status released: {obtained['bonds']}, "
              f"penal sums handed back "
              f"{_money(obtained['dollars'])}"]
    if data["unrecognised_status_bonds"]:
        lines.append("")
        lines.append("## Status not recognised")
        lines.append("These bonds carry a status outside the "
                     "documented list. They are held out of every "
                     "total until the source is corrected:")
        for bond in report.unrecognised_bonds():
            lines.append(f"- {_bond_line(bond)} · status "
                         f"\"{bond.status or 'blank'}\"")
    lines += ["",
              "Register rule: a bond is a release candidate at "
              "most once, so trapped capacity is never counted "
              "twice. Amounts are the contractor's own bond "
              "figures as given in the input; nothing here is "
              "estimated. Bidding, bonding and every "
              "underwriting decision stay with the contractor "
              "and its surety, never with the register."]
    return "\n".join(lines) + "\n"


def chase_markdown(report: ContractorReport, run_date: date) -> str:
    lines = [
        f"# Release chase list (draft): {report.contractor}",
        f"Dated: {run_date.isoformat()} · Internal draft for one "
        f"human approval · Capacity trapped: "
        f"{_money(report.trapped_total())}",
        "",
        "One entry per live bond sitting on a completed project "
        "or a passed expiry. Tick the box to approve the chase; "
        "the release itself is granted by the surety alone, and "
        "nothing on this list has been sent anywhere.",
        "",
    ]
    if not report.release_candidates:
        lines.append("- No chases: no release candidates in "
                     "this run.")
    for cand in report.release_candidates:
        bond = cand.bond
        anchor = ("project completed"
                  if cand.anchor_kind == "completion"
                  else "expiry passed")
        lines.append(
            f"- [ ] **{bond.bond_id or 'no bond number'}** · "
            f"{bond.project or 'no project'} · obligee "
            f"{bond.obligee or 'unknown'} · capacity trapped "
            f"{_money(cand.trapped)} · {anchor} "
            f"{cand.anchor_date.isoformat()} "
            f"({cand.days_since} day(s) ago) · stage "
            f"{cand.stage}: {cand.stage_label}")
        lines.append(f"  - Action: {STAGE_ACTIONS[cand.stage]}")
    lines += [
        "",
        "Suggested wording (EN): \"The project named above is "
        "complete and the bond remains in force on our register. "
        "Please confirm the release or exoneration, or name the "
        "condition still outstanding, so the capacity returns "
        "to the contractor's line.\"",
        "",
        "---",
        "",
        "## Section en français: brouillon interne",
        "",
        f"Liste de relance des libérations pour "
        f"{report.contractor}, en date du "
        f"{run_date.isoformat()}. Chaque cautionnement ci-dessus "
        f"vise un projet terminé ou une échéance passée dont la "
        f"capacité demeure engagée. Capacité immobilisée : "
        f"{_money(report.trapped_total())}. Formulation "
        f"suggérée (FR) : « Le projet nommé ci-dessus est "
        f"terminé et le cautionnement demeure en vigueur dans "
        f"notre registre. Merci de confirmer la libération ou "
        f"l'exonération, ou de nommer la condition encore en "
        f"suspens, afin que la capacité revienne à la ligne de "
        f"l'entrepreneur. » La libération appartient à la "
        f"caution seule; ce document est un brouillon interne, "
        f"rien n'a été envoyé.",
    ]
    return "\n".join(lines) + "\n"


def write_outputs(report: ContractorReport, out_dir: Path,
                  run_date: date) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = slugify(report.contractor)
    stamp = run_date.isoformat()
    paths = []
    md = out_dir / f"register-{slug}-{stamp}.md"
    md.write_text(register_markdown(report, run_date),
                  encoding="utf-8")
    paths.append(md)
    js = out_dir / f"register-{slug}-{stamp}.json"
    js.write_text(json.dumps(register_dict(report, run_date),
                             indent=2, ensure_ascii=False),
                  encoding="utf-8")
    paths.append(js)
    chase = out_dir / f"chase-{slug}-{stamp}.md"
    chase.write_text(chase_markdown(report, run_date),
                     encoding="utf-8")
    paths.append(chase)
    return paths
