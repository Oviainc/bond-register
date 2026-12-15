"""CLI: a bonds CSV plus a limits config in, one register and
one chase list per contractor out.

    python -m bond_register bonds.csv --limits limits.csv --out ./out
    python -m bond_register bonds.csv --limits limits.json --out ./out --today 2026-12-13

--limits accepts a CSV or a JSON config (see README). Without
it, committed capacity is still totalled and free capacity is
reported as unknown. --today fixes the date the countdowns and
chase stages are measured against (default: the real current
date). Local only: nothing is sent anywhere.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .analyze import analyze_contractor
from .model import load_bonds, load_limits
from .report import write_outputs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bond_register")
    ap.add_argument("bonds_csv",
                    help="CSV of bonds (see README for format)")
    ap.add_argument("--limits", default=None,
                    help="limits config, CSV or JSON "
                         "(default: no limits on file)")
    ap.add_argument("--out", default="bond-register-out",
                    help="output directory for registers and "
                         "chase lists")
    ap.add_argument("--today", default=None,
                    help="measurement date YYYY-MM-DD "
                         "(default: today)")
    args = ap.parse_args(argv)

    if args.today:
        try:
            today = date.fromisoformat(args.today)
        except ValueError:
            print(f"invalid --today date: {args.today}",
                  file=sys.stderr)
            return 2
    else:
        today = date.today()

    try:
        bonds = load_bonds(Path(args.bonds_csv))
    except (OSError, ValueError) as exc:
        print(f"cannot read bonds: {exc}", file=sys.stderr)
        return 2
    if not bonds:
        print("no bonds in input", file=sys.stderr)
        return 2

    limits_by_contractor = {}
    if args.limits:
        try:
            limits_by_contractor = load_limits(Path(args.limits))
        except (OSError, ValueError) as exc:
            print(f"cannot read limits: {exc}", file=sys.stderr)
            return 2

    by_contractor: dict[str, list] = {}
    for bond in bonds:
        by_contractor.setdefault(bond.contractor, []).append(bond)

    out_dir = Path(args.out)
    for contractor, rows in sorted(by_contractor.items()):
        report = analyze_contractor(
            contractor, rows,
            limits_by_contractor.get(contractor), today)
        write_outputs(report, out_dir, today)
        flag_count, flag_dollars = report.premiums_flagged()
        free = report.free_capacity()
        if free is None:
            free_text = "free capacity unknown"
        elif free < 0:
            free_text = f"-${abs(free):,.2f} free"
        else:
            free_text = f"${free:,.2f} free"
        print(f"{contractor}: {len(rows)} bond(s) read, "
              f"${report.committed():,.2f} committed ({free_text}), "
              f"{len(report.release_candidates)} release "
              f"candidate(s) trapping "
              f"${report.trapped_total():,.2f}, "
              f"{flag_count} premium(s) flagged "
              f"(${flag_dollars:,.2f}) -> {out_dir}")
    return 0
