import datetime
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from pantry import cli, store


class PantryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "pantry.json")

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(["--file", self.path] + list(argv), out)
        return code, out.getvalue()

    def test_missing_file_reads_empty_through_list_task(self):
        self.assertEqual(
            store.list_view(self.path, datetime.date(2026, 3, 10)),
            "The pantry is empty.\n",
        )

    def test_add_then_list_round_trip_with_file_bytes(self):
        self.assertEqual(store.add(self.path, "rice", 2.5, "kg"), "added 2.5 rice\n")
        self.assertEqual(
            store.list_view(self.path, datetime.date(2026, 3, 10)), "rice  2.5 kg\n"
        )
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(
                f.read(),
                '{\n  "rice": {\n    "expires": null,\n    "qty": 2.5,\n'
                '    "unit": "kg"\n  }\n}',
            )

    def test_add_new_item(self):
        text = store.add(self.path, "rice", 2, "kg", datetime.date(2027, 1, 1))
        self.assertEqual(text, "added 2 rice\n")
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(
                json.load(f),
                {"rice": {"qty": 2.0, "unit": "kg", "expires": "2027-01-01"}},
            )
        self.assertEqual(
            store.list_view(self.path, datetime.date(2026, 3, 10)),
            "rice  2 kg  expires 2027-01-01\n",
        )

    def test_add_existing_item_sums_and_keeps_unit(self):
        store.add(self.path, "rice", 2, "kg")
        text = store.add(self.path, "rice", 1)
        self.assertEqual(text, "added 1 rice\n")
        with open(self.path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(saved["rice"]["qty"], 3.0)
        self.assertEqual(saved["rice"]["unit"], "kg")

    def test_use_task_refusal_leaves_file_untouched(self):
        store.add(self.path, "rice", 2, "kg")
        with open(self.path, "rb") as f:
            before = f.read()
        with self.assertRaises(store.Refusal) as caught:
            store.use(self.path, "rice", 5)
        self.assertEqual(str(caught.exception), "cannot use 5 rice: only 2 available")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_set_minimum_task_noop_clear_saves_nothing(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write('{"rice": {"qty": 2.0, "unit": "kg", "expires": null}}')
        self.assertEqual(
            store.set_minimum(self.path, "rice", 0), "minimum cleared for rice\n"
        )
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(
                f.read(), '{"rice": {"qty": 2.0, "unit": "kg", "expires": null}}'
            )
        self.assertEqual(
            store.set_minimum(self.path, "ghost", 0), "minimum cleared for ghost\n"
        )

    def test_shopping_task_renders_below_minimum_text_and_json(self):
        self.assertEqual(store.shopping(self.path), "Nothing to buy.\n")
        self.assertEqual(store.shopping(self.path, as_json=True), "[]\n")
        store.add(self.path, "rice", 2, "kg")
        store.set_minimum(self.path, "rice", 5)
        store.set_minimum(self.path, "pasta", 3)
        store.add(self.path, "salt", 1)
        self.assertEqual(
            store.shopping(self.path),
            "pasta  0  min 3  need 3\nrice  2 kg  min 5 kg  need 3 kg\n",
        )
        text = store.shopping(self.path, as_json=True)
        rows = json.loads(text)
        self.assertEqual(
            rows,
            [
                {"name": "pasta", "qty": 0.0, "unit": None, "min": 3.0, "needed": 3.0},
                {"name": "rice", "qty": 2.0, "unit": "kg", "min": 5.0, "needed": 3.0},
            ],
        )
        self.assertEqual(list(rows[0].keys()), ["name", "qty", "unit", "min", "needed"])

    def test_expiring_task_renders_window_from_supplied_today_and_never_saves(self):
        today = datetime.date(2026, 3, 10)
        self.assertEqual(store.expiring(self.path, today, 3), "Nothing expiring.\n")
        self.assertEqual(store.expiring(self.path, today, 3, as_json=True), "[]\n")
        store.add(self.path, "milk", 1, "l", datetime.date(2026, 3, 12))
        store.add(self.path, "beans", 1, None, datetime.date(2026, 3, 10))
        store.add(self.path, "old", 1, None, datetime.date(2026, 3, 9))
        store.add(self.path, "rice", 1, None, datetime.date(2026, 3, 14))
        store.set_minimum(self.path, "pasta", 3)
        with open(self.path, "rb") as f:
            before = f.read()
        self.assertEqual(
            store.expiring(self.path, today, 3),
            "beans  1  expires 2026-03-10\nmilk  1 l  expires 2026-03-12\n",
        )
        rows = json.loads(store.expiring(self.path, today, 3, as_json=True))
        self.assertEqual(
            rows,
            [
                {
                    "name": "beans",
                    "qty": 1.0,
                    "unit": None,
                    "expires": "2026-03-10",
                    "days_left": 0,
                },
                {
                    "name": "milk",
                    "qty": 1.0,
                    "unit": "l",
                    "expires": "2026-03-12",
                    "days_left": 2,
                },
            ],
        )
        self.assertEqual(
            list(rows[0].keys()), ["name", "qty", "unit", "expires", "days_left"]
        )
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_today_override(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-03-04"}):
            self.assertEqual(store.today().isoformat(), "2026-03-04")

    def test_cli_add_then_list(self):
        self.assertEqual(self.run_cli("add", "rice", "2", "--unit", "kg")[0], 0)
        code, text = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("rice  2 kg", text)

    def test_list_empty(self):
        self.assertIn("empty", self.run_cli("list")[1])

    def test_list_is_sorted(self):
        self.run_cli("add", "pasta", "1")
        self.run_cli("add", "beans", "1")
        lines = self.run_cli("list")[1].splitlines()
        self.assertTrue(lines[0].startswith("beans"))

    def test_list_marks_expired(self):
        self.run_cli("add", "milk", "1", "--expires", "2026-01-01")
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-02-01"}):
            self.assertIn("(expired)", self.run_cli("list")[1])
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2025-12-31"}):
            self.assertNotIn("(expired)", self.run_cli("list")[1])

    def run_cli_err(self, *argv):
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            code, text = self.run_cli(*argv)
        return code, text, err.getvalue()

    def test_use_subtracts_and_prints(self):
        self.run_cli("add", "rice", "2.5", "--unit", "kg", "--expires", "2027-01-01")
        code, text = self.run_cli("use", "rice", "1.5")
        self.assertEqual(code, 0)
        self.assertEqual(text, "used 1.5 rice\n")
        listed = self.run_cli("list")[1]
        self.assertIn("rice  1 kg", listed)
        self.assertIn("expires 2027-01-01", listed)

    def test_use_more_than_available_refused(self):
        self.run_cli("add", "rice", "1")
        code, text, err = self.run_cli_err("use", "rice", "5")
        self.assertEqual(code, 2)
        self.assertEqual(text, "")
        for expected in ("rice", "5", "1"):
            self.assertIn(expected, err)
        self.assertIn("rice  1", self.run_cli("list")[1])

    def test_use_absent_item_refused(self):
        code, text, err = self.run_cli_err("use", "ghost", "2")
        self.assertEqual(code, 2)
        self.assertEqual(text, "")
        for expected in ("ghost", "2", "0"):
            self.assertIn(expected, err)

    def test_use_dust_counts_as_used_up(self):
        self.run_cli("add", "rice", "0.3")
        self.assertEqual(self.run_cli("use", "rice", "0.1")[0], 0)
        self.assertEqual(self.run_cli("use", "rice", "0.2")[0], 0)
        self.assertIn("empty", self.run_cli("list")[1])

    def test_use_absent_item_dust_quantity_refused(self):
        self.run_cli("add", "rice", "1", "--unit", "kg")
        with open(self.path, "rb") as f:
            before = f.read()
        code, text, err = self.run_cli_err("use", "ghost", "0.0000000001")
        self.assertEqual(code, 2)
        self.assertEqual(text, "")
        self.assertEqual(err, "cannot use 1e-10 ghost: only 0 available\n")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertIn("rice  1 kg", self.run_cli("list")[1])

    def test_use_tracked_item_dust_quantity_refused(self):
        self.run_cli("min", "pasta", "3")
        with open(self.path, "rb") as f:
            before = f.read()
        code, text, err = self.run_cli_err("use", "pasta", "0.0000000001")
        self.assertEqual(code, 2)
        self.assertEqual(text, "")
        self.assertEqual(err, "cannot use 1e-10 pasta: only 0 available\n")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(
            self.run_cli("shopping"), (0, "pasta  0  min 3  need 3\n")
        )

    def test_use_rejects_nonfinite_quantities(self):
        self.run_cli("add", "rice", "2", "--unit", "kg")
        with open(self.path, "rb") as f:
            before = f.read()
        for bad in ("nan", "inf", "-inf"):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli("use", "rice", bad)
            self.assertEqual(caught.exception.code, 2)
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertIn("rice  2 kg", self.run_cli("list")[1])
        json_text = self.run_cli("list", "--json")[1]
        self.assertNotIn("NaN", json_text)
        self.assertNotIn("Infinity", json_text)
        self.assertEqual(json.loads(json_text)[0]["qty"], 2.0)

    def test_min_rejects_nonfinite_quantities(self):
        self.run_cli("add", "rice", "2", "--unit", "kg")
        self.run_cli("min", "rice", "5")
        self.run_cli("min", "pasta", "3")
        with open(self.path, "rb") as f:
            before = f.read()
        for bad in ("nan", "inf", "-inf"):
            for name in ("rice", "pasta"):
                with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                    self.run_cli("min", name, bad)
                self.assertEqual(caught.exception.code, 2)
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(
            self.run_cli("shopping")[1],
            "pasta  0  min 3  need 3\nrice  2 kg  min 5 kg  need 3 kg\n",
        )

    def test_use_rejects_zero_negative_and_nonnumeric(self):
        self.run_cli("add", "rice", "2")
        for bad in ("0", "-1", "x"):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli("use", "rice", bad)
            self.assertEqual(caught.exception.code, 2)
        self.assertIn("rice  2", self.run_cli("list")[1])

    def test_used_up_without_minimum_forgotten_and_readd_fresh(self):
        self.run_cli("add", "rice", "1", "--unit", "kg", "--expires", "2027-01-01")
        self.run_cli("use", "rice", "1")
        self.run_cli("add", "rice", "3")
        listed = self.run_cli("list")[1]
        self.assertIn("rice  3", listed)
        self.assertNotIn("kg", listed)
        self.assertNotIn("expires", listed)

    def test_file_without_minimum_loads_minimum_free(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"rice": {"qty": 2, "unit": "kg", "expires": None}}, f)
        self.assertIn("rice  2 kg", self.run_cli("list")[1])
        self.assertEqual(self.run_cli("use", "rice", "2")[0], 0)
        self.assertIn("empty", self.run_cli("list")[1])

    def test_old_format_file_without_minimum_resaves_byte_identically(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(
                '{\n  "rice": {\n    "expires": null,\n    "qty": 2.0,\n'
                '    "unit": "kg"\n  },\n  "salt": {\n    "expires": null,\n'
                '    "qty": 1.0,\n    "unit": null\n  }\n}'
            )
        self.assertEqual(self.run_cli("add", "rice", "1")[0], 0)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(
                f.read(),
                '{\n  "rice": {\n    "expires": null,\n    "qty": 3.0,\n'
                '    "unit": "kg"\n  },\n  "salt": {\n    "expires": null,\n'
                '    "qty": 1.0,\n    "unit": null\n  }\n}',
            )

    def test_min_on_present_item_prints_and_list_unchanged(self):
        self.run_cli("add", "rice", "2", "--unit", "kg", "--expires", "2027-01-01")
        code, text = self.run_cli("min", "rice", "1.5")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum 1.5 rice\n")
        self.assertIn("rice  2 kg  expires 2027-01-01", self.run_cli("list")[1])

    def test_min_on_absent_item_creates_tracked_item_off_list(self):
        self.run_cli("add", "rice", "2", "--unit", "kg")
        code, text = self.run_cli("min", "pasta", "3")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum 3 pasta\n")
        listed = self.run_cli("list")[1]
        self.assertIn("rice  2 kg", listed)
        self.assertNotIn("pasta", listed)

    def test_min_rejects_negative_and_nonnumeric(self):
        self.run_cli("add", "rice", "2", "--unit", "kg")
        for bad in ("-1", "x"):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli("min", "rice", bad)
            self.assertEqual(caught.exception.code, 2)
        self.assertIn("rice  2 kg", self.run_cli("list")[1])

    def test_min_zero_clears_present_item_and_list_unchanged(self):
        self.run_cli("add", "rice", "2", "--unit", "kg", "--expires", "2027-01-01")
        self.run_cli("min", "rice", "1")
        code, text = self.run_cli("min", "rice", "0")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum cleared for rice\n")
        self.assertIn("rice  2 kg  expires 2027-01-01", self.run_cli("list")[1])

    def test_min_zero_on_absent_item_is_noop(self):
        code, text = self.run_cli("min", "ghost", "0")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum cleared for ghost\n")
        listed = self.run_cli("list")[1]
        self.assertIn("empty", listed)
        self.assertNotIn("ghost", listed)

    def test_min_zero_on_minimum_free_present_item_is_noop(self):
        self.run_cli("add", "rice", "2", "--unit", "kg")
        code, text = self.run_cli("min", "rice", "0")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum cleared for rice\n")
        self.assertIn("rice  2 kg", self.run_cli("list")[1])

    def test_readding_tracked_item_takes_unit_and_expiry_fresh(self):
        self.run_cli("add", "rice", "1", "--unit", "kg", "--expires", "2027-01-01")
        self.run_cli("min", "rice", "1")
        self.run_cli("use", "rice", "1")
        self.assertEqual(self.run_cli("add", "rice", "2")[0], 0)
        listed = self.run_cli("list")[1]
        self.assertIn("rice  2", listed)
        self.assertNotIn("kg", listed)
        self.assertNotIn("expires", listed)

    def test_shopping_lists_below_minimum_alphabetically_with_amounts_needed(self):
        self.run_cli("add", "milk", "1")
        self.run_cli("min", "milk", "2")
        self.run_cli("add", "beans", "2.5", "--unit", "kg")
        self.run_cli("min", "beans", "5.25")
        self.run_cli("add", "rice", "3", "--unit", "kg")
        self.run_cli("add", "pasta", "4", "--unit", "kg")
        self.run_cli("min", "pasta", "4")
        code, text = self.run_cli("shopping")
        self.assertEqual(code, 0)
        self.assertEqual(
            text.splitlines(),
            [
                "beans  2.5 kg  min 5.25 kg  need 2.75 kg",
                "milk  1  min 2  need 1",
            ],
        )

    def test_shopping_empty_prints_nothing_to_buy(self):
        self.assertEqual(self.run_cli("shopping"), (0, "Nothing to buy.\n"))
        self.run_cli("add", "rice", "2")
        self.assertEqual(self.run_cli("shopping"), (0, "Nothing to buy.\n"))

    def test_shopping_includes_tracked_created_by_min_on_absent(self):
        self.run_cli("min", "pasta", "3")
        code, text = self.run_cli("shopping")
        self.assertEqual(code, 0)
        self.assertEqual(text, "pasta  0  min 3  need 3\n")

    def test_shopping_includes_used_up_item_with_minimum(self):
        self.run_cli("add", "rice", "1", "--unit", "kg")
        self.run_cli("min", "rice", "2")
        self.run_cli("use", "rice", "1")
        code, text = self.run_cli("shopping")
        self.assertEqual(code, 0)
        self.assertEqual(text, "rice  0 kg  min 2 kg  need 2 kg\n")

    def test_min_zero_removes_present_from_shopping_and_forgets_tracked(self):
        self.run_cli("add", "beans", "1", "--unit", "kg")
        self.run_cli("min", "beans", "2")
        self.assertIn("beans", self.run_cli("shopping")[1])
        self.run_cli("min", "beans", "0")
        self.assertEqual(self.run_cli("shopping"), (0, "Nothing to buy.\n"))
        self.run_cli("min", "pasta", "3")
        self.assertIn("pasta", self.run_cli("shopping")[1])
        self.run_cli("min", "pasta", "0")
        self.assertEqual(self.run_cli("shopping"), (0, "Nothing to buy.\n"))

    def test_readding_tracked_item_keeps_minimum_with_fresh_unit_and_expiry(self):
        self.run_cli("add", "rice", "1", "--unit", "kg", "--expires", "2027-01-01")
        self.run_cli("min", "rice", "5")
        self.run_cli("use", "rice", "1")
        self.run_cli("add", "rice", "2", "--unit", "g")
        listed = self.run_cli("list")[1]
        self.assertIn("rice  2 g", listed)
        self.assertNotIn("expires", listed)
        self.assertEqual(self.run_cli("shopping"), (0, "rice  2 g  min 5 g  need 3 g\n"))

    def test_readding_present_item_preserves_minimum(self):
        self.run_cli("add", "beans", "1", "--unit", "kg")
        self.run_cli("min", "beans", "4")
        self.run_cli("add", "beans", "1")
        self.assertEqual(
            self.run_cli("shopping"), (0, "beans  2 kg  min 4 kg  need 2 kg\n")
        )

    def test_expiring_window_boundaries_and_ordering(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-03-10"}):
            self.run_cli("add", "old", "1", "--expires", "2026-03-09")
            self.run_cli("add", "beans", "1", "--unit", "kg", "--expires", "2026-03-10")
            self.run_cli("add", "apple", "2", "--expires", "2026-03-10")
            self.run_cli("add", "milk", "1", "--unit", "l", "--expires", "2026-03-12")
            self.run_cli("add", "pasta", "1", "--expires", "2026-03-13")
            self.run_cli("add", "rice", "1", "--expires", "2026-03-14")
            self.run_cli("add", "salt", "1")
            code, text = self.run_cli("expiring", "--days", "3")
        self.assertEqual(code, 0)
        self.assertEqual(
            text.splitlines(),
            [
                "apple  2  expires 2026-03-10",
                "beans  1 kg  expires 2026-03-10",
                "milk  1 l  expires 2026-03-12",
                "pasta  1  expires 2026-03-13",
            ],
        )

    def test_expiring_days_zero_means_today_only(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-03-10"}):
            self.run_cli("add", "beans", "1", "--expires", "2026-03-10")
            self.run_cli("add", "milk", "1", "--expires", "2026-03-11")
            code, text = self.run_cli("expiring", "--days", "0")
        self.assertEqual(code, 0)
        self.assertEqual(text, "beans  1  expires 2026-03-10\n")

    def test_expiring_excludes_tracked_items(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-03-10"}):
            self.run_cli("add", "beans", "1", "--expires", "2026-03-11")
            self.run_cli("add", "rice", "1", "--unit", "kg", "--expires", "2026-03-12")
            self.run_cli("min", "rice", "2")
            self.run_cli("use", "rice", "1")
            code, text = self.run_cli("expiring", "--days", "7")
        self.assertEqual(code, 0)
        self.assertEqual(text, "beans  1  expires 2026-03-11\n")

    def test_expiring_rejects_bad_days(self):
        self.run_cli("add", "rice", "2", "--unit", "kg", "--expires", "2027-01-01")
        for argv in (
            ["expiring"],
            ["expiring", "--days", "-1"],
            ["expiring", "--days", "1.5"],
            ["expiring", "--days", "1_0"],
            ["expiring", "--days", "x"],
        ):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli(*argv)
            self.assertEqual(caught.exception.code, 2)
        self.assertIn("rice  2 kg", self.run_cli("list")[1])

    def test_expiring_empty_prints_nothing_expiring(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-03-10"}):
            self.assertEqual(self.run_cli("expiring", "--days", "7"), (0, "Nothing expiring.\n"))
            self.run_cli("add", "salt", "1")
            self.assertEqual(self.run_cli("expiring", "--days", "7"), (0, "Nothing expiring.\n"))

    def test_list_json_shape_nulls_order_and_empty(self):
        code, text = self.run_cli("list", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text), [])
        self.run_cli("add", "salt", "1")
        self.run_cli("add", "rice", "2", "--unit", "kg", "--expires", "2027-01-01")
        self.run_cli("min", "rice", "5")
        self.run_cli("min", "pasta", "3")
        code, text = self.run_cli("list", "--json")
        self.assertEqual(code, 0)
        rows = json.loads(text)
        self.assertEqual(
            rows,
            [
                {"name": "rice", "qty": 2.0, "unit": "kg", "expires": "2027-01-01", "min": 5.0},
                {"name": "salt", "qty": 1.0, "unit": None, "expires": None, "min": None},
            ],
        )
        self.assertEqual(list(rows[0].keys()), ["name", "qty", "unit", "expires", "min"])

    def test_shopping_json_shape_order_and_empty(self):
        code, text = self.run_cli("shopping", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text), [])
        self.run_cli("add", "milk", "1")
        self.run_cli("min", "milk", "2")
        self.run_cli("add", "beans", "2.5", "--unit", "kg")
        self.run_cli("min", "beans", "5.25")
        self.run_cli("add", "pasta", "4", "--unit", "kg")
        self.run_cli("min", "pasta", "4")
        code, text = self.run_cli("shopping", "--json")
        self.assertEqual(code, 0)
        rows = json.loads(text)
        self.assertEqual(
            rows,
            [
                {"name": "beans", "qty": 2.5, "unit": "kg", "min": 5.25, "needed": 2.75},
                {"name": "milk", "qty": 1.0, "unit": None, "min": 2.0, "needed": 1.0},
            ],
        )
        self.assertEqual(list(rows[0].keys()), ["name", "qty", "unit", "min", "needed"])

    def test_expiring_json_shape_days_left_and_empty(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-03-10"}):
            code, text = self.run_cli("expiring", "--days", "7", "--json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(text), [])
            self.run_cli("add", "milk", "1", "--unit", "l", "--expires", "2026-03-12")
            self.run_cli("add", "beans", "1", "--expires", "2026-03-10")
            self.run_cli("add", "old", "1", "--expires", "2026-03-09")
            self.run_cli("add", "salt", "1")
            code, text = self.run_cli("expiring", "--days", "7", "--json")
        self.assertEqual(code, 0)
        rows = json.loads(text)
        self.assertEqual(
            rows,
            [
                {"name": "beans", "qty": 1.0, "unit": None, "expires": "2026-03-10", "days_left": 0},
                {"name": "milk", "qty": 1.0, "unit": "l", "expires": "2026-03-12", "days_left": 2},
            ],
        )
        self.assertEqual(
            list(rows[0].keys()), ["name", "qty", "unit", "expires", "days_left"]
        )
        for row in rows:
            self.assertIsInstance(row["days_left"], int)

    def test_json_only_on_list_shopping_expiring_and_human_unchanged(self):
        for argv in (
            ["--json", "list"],
            ["add", "rice", "1", "--json"],
            ["use", "rice", "1", "--json"],
            ["min", "rice", "1", "--json"],
        ):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli(*argv)
            self.assertEqual(caught.exception.code, 2)
        self.run_cli("add", "rice", "2", "--unit", "kg")
        self.assertEqual(self.run_cli("list")[1], "rice  2 kg\n")
        self.assertEqual(self.run_cli("list", "--json")[1].strip().startswith("["), True)
        self.assertEqual(self.run_cli("list")[1], "rice  2 kg\n")

    def test_add_rejects_bad_quantity_and_date(self):
        for argv in (["add", "rice", "0"], ["add", "rice", "x"], ["add", "rice", "1", "--expires", "soon"]):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli(*argv)
            self.assertEqual(caught.exception.code, 2)

    def test_add_rejects_underscore_quantity(self):
        self.run_cli("add", "rice", "2", "--unit", "kg")
        with open(self.path, "rb") as f:
            before = f.read()
        for argv in (["add", "milk", "1_0"], ["add", "rice", "1_0"]):
            out = io.StringIO()
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                cli.main(["--file", self.path] + argv, out)
            self.assertEqual(caught.exception.code, 2)
            self.assertEqual(out.getvalue(), "")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        listed = self.run_cli("list")[1]
        self.assertIn("rice  2 kg", listed)
        self.assertNotIn("milk", listed)

    def test_use_rejects_underscore_quantity(self):
        self.run_cli("add", "milk", "20")
        with open(self.path, "rb") as f:
            before = f.read()
        out = io.StringIO()
        with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
            cli.main(["--file", self.path, "use", "milk", "1_0"], out)
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(out.getvalue(), "")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertIn("milk  20", self.run_cli("list")[1])

    def test_min_rejects_underscore_quantity(self):
        self.run_cli("add", "rice", "2", "--unit", "kg")
        self.run_cli("min", "rice", "5")
        self.run_cli("min", "pasta", "3")
        with open(self.path, "rb") as f:
            before = f.read()
        for argv in (["min", "rice", "1_0"], ["min", "pasta", "1_0"], ["min", "beans", "1_0"]):
            out = io.StringIO()
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                cli.main(["--file", self.path] + argv, out)
            self.assertEqual(caught.exception.code, 2)
            self.assertEqual(out.getvalue(), "")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(
            self.run_cli("shopping"),
            (0, "pasta  0  min 3  need 3\nrice  2 kg  min 5 kg  need 3 kg\n"),
        )
        self.assertIn("rice  2 kg", self.run_cli("list")[1])

    def test_scientific_quantity_forms_still_accepted(self):
        code, text = self.run_cli("add", "rice", "1e2")
        self.assertEqual((code, text), (0, "added 100 rice\n"))
        code, text = self.run_cli("use", "rice", "1e1")
        self.assertEqual((code, text), (0, "used 10 rice\n"))
        code, text = self.run_cli("min", "rice", "1e1")
        self.assertEqual((code, text), (0, "minimum 10 rice\n"))
        self.assertIn("rice  90", self.run_cli("list")[1])


if __name__ == "__main__":
    unittest.main()
