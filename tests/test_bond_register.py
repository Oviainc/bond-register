import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bond_register.analyze import (analyze_contractor, chase_stage,
                                   renewal_band)
from bond_register.model import (Bond, Limits, load_bonds, load_limits)
from bond_register.report import register_dict

TODAY = date(2026, 12, 13)
SAMPLES = Path(__file__).resolve().parent.parent / "samples"

_row = [0]


def bond(**overrides) -> Bond:
    _row[0] += 1
    base = dict(bond_id=f"B-{_row[0]}", contractor="Firm",
                project="Project", obligee="Obligee",
                source_row=_row[0], amount=100000.00,
                premium_billed=1000.00, rate="1.00",
                issue_date=date(2026, 1, 10), expiry_date=None,
                completion_basis="completion", status="live",
                completion_date=None)
    base.update(overrides)
    return Bond(**base)


def limits(**overrides) -> Limits:
    base = dict(contractor="Firm", single_limit=500000.00,
                aggregate_limit=1000000.00)
    base.update(overrides)
    return Limits(**base)


# --- loading ------------------------------------------------------------------

class LoadingTests(unittest.TestCase):

    def _write(self, text: str, suffix: str = ".csv") -> Path:
        fh = tempfile.NamedTemporaryFile(
            "w", suffix=suffix, delete=False, encoding="utf-8")
        fh.write(text)
        fh.close()
        return Path(fh.name)

    def test_load_bonds_parses_types(self):
        path = self._write(
            "bond_id,contractor,project,obligee,amount,"
            "premium_billed,rate,issue_date,expiry_date,"
            "completion_basis,status,completion_date\n"
            "B-1,Firm,Proj,City,\"1,250,000\",\"$12,500\",1.00,"
            "2026-03-01,2027-03-01,date,LIVE,\n")
        rows = load_bonds(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].amount, 1250000.00)
        self.assertEqual(rows[0].premium_billed, 12500.00)
        self.assertEqual(rows[0].issue_date, date(2026, 3, 1))
        self.assertEqual(rows[0].status, "live")

    def test_blank_fields_stay_none(self):
        path = self._write(
            "bond_id,contractor,project,obligee,amount,"
            "premium_billed,rate,issue_date,expiry_date,"
            "completion_basis,status,completion_date\n"
            "B-2,Firm,Proj,City,,,,,,never_issued,\n")
        rows = load_bonds(path)
        self.assertIsNone(rows[0].amount)
        self.assertIsNone(rows[0].premium_billed)
        self.assertIsNone(rows[0].issue_date)
        self.assertIsNone(rows[0].completion_date)

    def test_missing_column_raises(self):
        path = self._write("bond_id,contractor\nB-1,Firm\n")
        with self.assertRaises(ValueError):
            load_bonds(path)

    def test_load_limits_csv(self):
        path = self._write(
            "contractor,single_limit,aggregate_limit\n"
            "Firm,500000,1000000\n")
        loaded = load_limits(path)
        self.assertEqual(loaded["Firm"].single_limit, 500000.00)
        self.assertEqual(loaded["Firm"].aggregate_limit, 1000000.00)

    def test_load_limits_json_forms(self):
        list_form = self._write(json.dumps({"limits": [
            {"contractor": "Firm", "single_limit": 5,
             "aggregate_limit": 9}]}), suffix=".json")
        map_form = self._write(json.dumps(
            {"Firm": {"single_limit": 5, "aggregate_limit": 9}}),
            suffix=".json")
        for path in (list_form, map_form):
            loaded = load_limits(path)
            self.assertEqual(loaded["Firm"].single_limit, 5.00)
            self.assertEqual(loaded["Firm"].aggregate_limit, 9.00)


# --- capacity arithmetic --------------------------------------------------------

class CapacityTests(unittest.TestCase):

    def test_committed_sums_live_bonds_only(self):
        rows = [bond(amount=100000.00),
                bond(amount=250000.00),
                bond(amount=900000.00, status="released"),
                bond(amount=700000.00, status="expired"),
                bond(amount=500000.00, status="never_issued")]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.committed(), 350000.00)

    def test_free_capacity_arithmetic(self):
        rows = [bond(amount=350000.00)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.free_capacity(), 650000.00)

    def test_no_limits_free_capacity_unknown(self):
        rows = [bond(amount=350000.00)]
        report = analyze_contractor("Firm", rows, None, TODAY)
        self.assertEqual(report.committed(), 350000.00)
        self.assertIsNone(report.free_capacity())
        self.assertIsNone(report.over_aggregate_excess())

    def test_blank_amount_excluded_from_totals_but_counted(self):
        rows = [bond(amount=None), bond(amount=100000.00)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.committed(), 100000.00)
        self.assertEqual(report.committed_unknown_amounts(), 1)

    def test_over_single_limit_flagged_with_excess(self):
        rows = [bond(amount=650000.00)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(len(report.over_single), 1)
        self.assertEqual(report.over_single[0].excess, 150000.00)

    def test_bond_exactly_at_single_limit_not_flagged(self):
        rows = [bond(amount=500000.00)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.over_single, [])

    def test_over_aggregate_flagged_with_excess(self):
        rows = [bond(amount=400000.00), bond(amount=400000.00),
                bond(amount=400000.00)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.over_aggregate_excess(), 200000.00)
        self.assertEqual(report.free_capacity(), -200000.00)

    def test_exactly_at_aggregate_limit_not_flagged(self):
        rows = [bond(amount=500000.00), bond(amount=500000.00)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertIsNone(report.over_aggregate_excess())
        self.assertEqual(report.free_capacity(), 0.00)


# --- renewal countdown ------------------------------------------------------------

class CountdownTests(unittest.TestCase):

    def test_band_boundaries(self):
        self.assertEqual(renewal_band(0), 7)
        self.assertEqual(renewal_band(7), 7)
        self.assertEqual(renewal_band(8), 30)
        self.assertEqual(renewal_band(30), 30)
        self.assertEqual(renewal_band(31), 90)
        self.assertEqual(renewal_band(90), 90)
        self.assertIsNone(renewal_band(91))
        self.assertIsNone(renewal_band(-1))

    def test_renewals_carry_tightest_band(self):
        rows = [bond(expiry_date=date(2026, 12, 20),
                     completion_basis="date"),
                bond(expiry_date=date(2027, 1, 5),
                     completion_basis="date"),
                bond(expiry_date=date(2027, 4, 1),
                     completion_basis="date")]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        bands = [(r.days_to_expiry, r.band) for r in report.renewals]
        self.assertEqual(bands, [(7, 7), (23, 30)])

    def test_completion_basis_without_expiry_has_no_countdown(self):
        rows = [bond(completion_basis="completion", expiry_date=None)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.renewals, [])

    def test_released_bond_never_counts_down(self):
        rows = [bond(status="released",
                     expiry_date=date(2026, 12, 20),
                     completion_basis="date")]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.renewals, [])


# --- release candidates -------------------------------------------------------------

class ReleaseTests(unittest.TestCase):

    def test_completed_live_bond_is_candidate(self):
        rows = [bond(amount=480000.00,
                     completion_date=date(2026, 10, 5))]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(len(report.release_candidates), 1)
        cand = report.release_candidates[0]
        self.assertEqual(cand.anchor_kind, "completion")
        self.assertEqual(cand.days_since, 69)
        self.assertEqual(cand.stage, 2)
        self.assertEqual(report.trapped_total(), 480000.00)

    def test_past_expiry_live_bond_is_candidate_not_renewal(self):
        rows = [bond(amount=200000.00, completion_basis="date",
                     expiry_date=date(2026, 6, 1))]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.renewals, [])
        self.assertEqual(len(report.release_candidates), 1)
        cand = report.release_candidates[0]
        self.assertEqual(cand.anchor_kind, "expiry")
        self.assertEqual(cand.days_since, 195)

    def test_completion_anchor_wins_over_past_expiry(self):
        rows = [bond(completion_basis="date",
                     expiry_date=date(2026, 6, 1),
                     completion_date=date(2026, 5, 28))]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        cand = report.release_candidates[0]
        self.assertEqual(cand.anchor_kind, "completion")
        self.assertEqual(cand.days_since, 199)
        self.assertEqual(len(report.release_candidates), 1)

    def test_stage_boundaries(self):
        self.assertEqual(chase_stage(0), (1, "first request"))
        self.assertEqual(chase_stage(29)[0], 1)
        self.assertEqual(chase_stage(30)[0], 2)
        self.assertEqual(chase_stage(89)[0], 2)
        self.assertEqual(chase_stage(90)[0], 3)
        self.assertEqual(chase_stage(179)[0], 3)
        self.assertEqual(chase_stage(180)[0], 4)
        self.assertEqual(chase_stage(720)[0], 4)

    def test_released_bond_with_completion_is_not_candidate(self):
        rows = [bond(status="released",
                     completion_date=date(2024, 1, 1))]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.release_candidates, [])
        self.assertEqual(report.trapped_total(), 0.00)

    def test_live_bond_work_running_is_not_candidate(self):
        rows = [bond(completion_date=None,
                     expiry_date=date(2027, 6, 1),
                     completion_basis="date")]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.release_candidates, [])


# --- premium re-verification ---------------------------------------------------------

class PremiumTests(unittest.TestCase):

    def test_premium_on_each_closed_status_flagged(self):
        rows = [bond(status=status, premium_billed=750.00)
                for status in ("released", "expired", "cancelled",
                               "never_issued")]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        count, dollars = report.premiums_flagged()
        self.assertEqual(count, 4)
        self.assertEqual(dollars, 3000.00)

    def test_premium_on_live_bond_verified_not_flagged(self):
        rows = [bond(status="live", premium_billed=750.00)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.premiums_flagged(), (0, 0.00))
        self.assertEqual(report.premiums_verified(), (1, 750.00))

    def test_closed_bond_with_no_premium_billed_is_clean(self):
        rows = [bond(status="released", premium_billed=0.00),
                bond(status="expired", premium_billed=None)]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.premium_flags, [])


# --- clean book: zero false positives ---------------------------------------------------

class CleanBookTests(unittest.TestCase):

    def test_clean_book_produces_zero_findings(self):
        rows = [
            bond(amount=300000.00, premium_billed=3000.00,
                 expiry_date=date(2027, 9, 1),
                 completion_basis="date"),
            bond(amount=250000.00, premium_billed=2500.00,
                 expiry_date=date(2027, 6, 15),
                 completion_basis="date"),
            bond(amount=125000.00, premium_billed=1250.00),
            bond(amount=400000.00, premium_billed=0.00,
                 status="released",
                 completion_date=date(2026, 2, 1)),
            bond(amount=90000.00, premium_billed=0.00,
                 status="expired", completion_basis="date",
                 expiry_date=date(2026, 1, 31)),
        ]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.renewals, [])
        self.assertEqual(report.release_candidates, [])
        self.assertEqual(report.premium_flags, [])
        self.assertEqual(report.over_single, [])
        self.assertIsNone(report.over_aggregate_excess())
        self.assertEqual(report.trapped_total(), 0.00)
        self.assertEqual(report.premiums_flagged(), (0, 0.00))
        self.assertEqual(report.committed(), 675000.00)
        self.assertEqual(report.releases_obtained(),
                         (1, 400000.00))

    def test_unrecognised_status_held_out_of_every_total(self):
        rows = [bond(amount=800000.00, premium_billed=900.00,
                     status="pending review")]
        report = analyze_contractor("Firm", rows, limits(), TODAY)
        self.assertEqual(report.committed(), 0.00)
        self.assertEqual(report.premium_flags, [])
        self.assertEqual(len(report.unrecognised_bonds()), 1)


# --- sample demo, end to end --------------------------------------------------------------

class SampleDemoTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.bonds = load_bonds(SAMPLES / "bonds-sample.csv")
        cls.limits = load_limits(SAMPLES / "limits-sample.csv")
        cls.by_contractor = {}
        for b in cls.bonds:
            cls.by_contractor.setdefault(b.contractor, []).append(b)
        cls.reports = {
            name: analyze_contractor(
                name, rows, cls.limits.get(name), TODAY)
            for name, rows in cls.by_contractor.items()
        }

    def test_verdal_capacity_and_limits(self):
        report = self.reports["Construction Verdal inc."]
        self.assertEqual(report.committed(), 6865000.00)
        self.assertEqual(report.free_capacity(), -865000.00)
        self.assertEqual(report.over_aggregate_excess(), 865000.00)
        self.assertEqual(len(report.over_single), 1)
        self.assertEqual(report.over_single[0].bond.bond_id, "B-1007")
        self.assertEqual(report.over_single[0].excess, 300000.00)

    def test_verdal_renewals(self):
        report = self.reports["Construction Verdal inc."]
        got = [(r.bond.bond_id, r.days_to_expiry, r.band)
               for r in report.renewals]
        self.assertEqual(got, [("B-1002", 7, 7), ("B-1001", 78, 90)])

    def test_verdal_releases_and_premiums(self):
        report = self.reports["Construction Verdal inc."]
        got = [(c.bond.bond_id, c.days_since, c.stage)
               for c in report.release_candidates]
        self.assertEqual(got, [("B-1004", 199, 4),
                               ("B-1003", 69, 2)])
        self.assertEqual(report.trapped_total(), 2455000.00)
        self.assertEqual(report.premiums_flagged(), (2, 7050.00))
        self.assertEqual(report.premiums_verified(), (5, 68650.00))
        self.assertEqual(report.releases_obtained(),
                         (1, 640000.00))

    def test_nord_boreale_clean_except_one_chase(self):
        report = self.reports["Excavation Nord-Boreale"]
        self.assertEqual(report.committed(), 1525000.00)
        self.assertEqual(report.free_capacity(), 975000.00)
        self.assertIsNone(report.over_aggregate_excess())
        self.assertEqual(report.over_single, [])
        self.assertEqual(report.premium_flags, [])
        got = [(c.bond.bond_id, c.days_since, c.stage)
               for c in report.release_candidates]
        self.assertEqual(got, [("B-2003", 13, 1)])
        self.assertEqual([(r.bond.bond_id, r.band)
                          for r in report.renewals],
                         [("B-2002", 30)])

    def test_toitures_without_limits_on_file(self):
        report = self.reports["Toitures Haut-Saint-Laurent"]
        self.assertEqual(report.committed(), 405000.00)
        self.assertIsNone(report.free_capacity())
        got = [(c.bond.bond_id, c.days_since, c.stage)
               for c in report.release_candidates]
        self.assertEqual(got, [("B-3002", 134, 3)])
        self.assertEqual(report.trapped_total(), 260000.00)

    def test_register_dict_groups_live_bonds_by_obligee(self):
        report = self.reports["Construction Verdal inc."]
        data = register_dict(report, TODAY)
        by_obligee = {row["obligee"]: row
                      for row in data["bonds_live_by_obligee"]}
        self.assertEqual(
            by_obligee["Ville de Sainte-Agathe"]["bonds"], 1)
        self.assertEqual(
            by_obligee["Ville de Sainte-Agathe"]["amount"],
            1250000.00)
        self.assertEqual(data["capacity_trapped"], 2455000.00)
        self.assertEqual(data["premiums_flagged"]["dollars"],
                         7050.00)


if __name__ == "__main__":
    unittest.main()
