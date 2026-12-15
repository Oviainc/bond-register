# Bond Register: Cautionnement Tenu

![Bond Register](docs/banner.svg)

A surety-bond portfolio, capacity and renewal register for
contractors and bond brokers (IDEA #50 in the OVIA income-ideas
programme). A contractor's bonding capacity decides how much
work the firm can bid for, yet the live bonds, the capacity
already committed, the single-project and aggregate limits,
the expiries and the releases still owed usually sit in three
places at once: the surety's portal, the broker's spreadsheet
and a filing cabinet, reconciled only when a bid is already on
the table. The register holds every bond in one living record
from issue to release and produces the two artifacts the work
needs: a **dated register** per contractor (capacity committed
and free, bonds live by obligee, renewals counting down,
releases in flight, premiums verified) and a **release chase
list draft**, one entry per bond trapping capacity, ready for
one human approval.

Pure Python standard library. Local only: files in, files out,
nothing is sent anywhere and no surety system is called.

## What it computes

| Output | Rule |
|---|---|
| Committed capacity | Sum of the penal sums of bonds at status `live`, nothing else |
| Free capacity | Aggregate limit minus committed, reported only when the limits config carries the contractor |
| Over single-project limit | A live bond whose penal sum exceeds the single limit, flagged with its excess |
| Over aggregate limit | Committed total above the aggregate limit, flagged with its excess; exactly at a limit is inside it |
| Renewal countdown | A live bond with an expiry date, banded at 90, 30 and 7 days, tightest band only |
| Release candidate | A live bond whose project carries a completion date, or whose expiry date has passed; capacity trapped is the penal sum |
| Chase stage | Counted from the anchor date: stage 1 first request (under 30 days), stage 2 evidence pack (30 to 89), stage 3 escalation (90 to 179), stage 4 long overdue (180 and over) |
| Premium flagged | A premium billed against a bond at a closed status (released, expired, cancelled, never issued) |
| Premium verified | A premium billed on a live bond |

Status discipline is documented in `bond_register/model.py`:
only `live` commits capacity. A status outside the documented
list is never guessed at: the bond is held out of every total
and the register names it as unrecognised, so a typo in the
source cannot silently become capacity or premium. A bond is
a release candidate at most once (the completion date anchors
the chase when present, the passed expiry otherwise), so
trapped capacity is never counted twice. Amounts the input
leaves blank stay unknown: the bond is registered and counted,
excluded from dollar totals, and the count of unknown-amount
bonds is printed so the gap stays visible. Premium dollars
and capacity dollars are different quantities and are totalled
separately throughout.

## Input format

Bonds CSV with a header row. Required columns:

```
bond_id, contractor, project, obligee, amount, premium_billed,
rate, issue_date, expiry_date, completion_basis, status,
completion_date
```

- `bond_id`: the bond's own number, as written
- `contractor`: the firm the bond belongs to; rows are grouped
  by it, so one file can carry a whole broker book
- `project`, `obligee`: as written in the source
- `amount`: penal sum, the capacity the bond commits while live
- `premium_billed`: premium billed for the current period
- `rate`: premium rate as written; kept as text, never used to
  recompute a premium
- `issue_date`, `expiry_date`, `completion_date`: YYYY-MM-DD;
  blank where the source has none (a never-issued bond has no
  issue date; a completion-basis bond has no expiry date)
- `completion_basis`: `date` or `completion`
- `status`: `live`, `released`, `expired`, `cancelled` or
  `never_issued`

Limits config, CSV or JSON, one entry per contractor:

```
contractor, single_limit, aggregate_limit
```

The JSON form accepts a list of objects with those keys, an
object with a `limits` list, or an object mapping each
contractor name to its two limits. A contractor with no entry
is reported with committed capacity shown and free capacity
unknown.

## Run

```
python -m bond_register samples/bonds-sample.csv --limits samples/limits-sample.csv --out out --today 2026-12-13
python -m unittest discover -s tests -v
```

`--today` fixes the date the countdowns and chase stages are
measured against (default: the real current date). `--limits`
may be omitted, in which case free capacity is unknown for
every contractor. Per contractor, the run writes
`register-<contractor>-<date>.md`, `register-<contractor>-<date>.json`
and `chase-<contractor>-<date>.md` into the output directory,
and prints one summary line per contractor.

The sample book is fictional throughout: three contractors,
fourteen bonds, built to exercise every rule (an over-limit
book, a clean book with one young release candidate, and a
contractor with no limits on file).

## Honest limits

- CSV input only. There are no surety portal connectors, no
  broker-system feeds and no automatic bond-term reading in
  this version: the book arrives as an export or a spreadsheet
  saved as CSV, and the limits arrive as config.
- The register reads the book it is given. A bond missing from
  the export is missing from the register; a wrong status in
  the source flows through, except that an unrecognised status
  is held out and named rather than guessed.
- The chase list is a draft. A human approves each pack before
  anything leaves, and the surety alone underwrites, continues
  and releases: the register assembles the evidence and counts
  the days, and takes no decision of its own.
- Premium re-verification proves one thing only: whether the
  bond a premium was billed against is live on the register.
  Whether the billed amount matches the bond's rate and term
  is a separate reading the register does not perform; the
  rate is carried as written and never recomputed.
- Dates are taken at face value. A completion date in the
  input is trusted as the project's completion; the register
  does not verify completion evidence, it assembles the chase
  around the date given.
- One file, one run, one register date. Continuous updating,
  per-surety limit packs and portal connectors are later
  layers, named here so the boundary of this version is plain.
