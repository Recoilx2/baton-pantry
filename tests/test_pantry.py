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

    def run_cli_json(self, *argv):
        try:
            return self.run_cli(*argv)
        except SystemExit:
            self.fail("--json was rejected: %s" % " ".join(argv))

    def test_load_missing_file_is_empty(self):
        self.assertEqual(store.load(self.path), {})

    def test_save_then_load(self):
        items = {"rice": {"qty": 2.5, "unit": "kg", "expires": None}}
        store.save(self.path, items)
        self.assertEqual(store.load(self.path), items)

    def test_add_new_item(self):
        items = {}
        store.add(items, "rice", 2, "kg", "2027-01-01")
        self.assertEqual(items["rice"], {"qty": 2, "unit": "kg", "expires": "2027-01-01"})

    def test_add_existing_item_sums_and_keeps_unit(self):
        items = {}
        store.add(items, "rice", 2, "kg")
        store.add(items, "rice", 1)
        self.assertEqual(items["rice"]["qty"], 3)
        self.assertEqual(items["rice"]["unit"], "kg")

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

    def test_add_rejects_bad_quantity_and_date(self):
        for argv in (["add", "rice", "0"], ["add", "rice", "x"], ["add", "rice", "1", "--expires", "soon"]):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli(*argv)
            self.assertEqual(caught.exception.code, 2)

    def test_use_subtracts_quantity(self):
        self.run_cli("add", "rice", "2.5")
        code, text = self.run_cli("use", "rice", "0.5")
        self.assertEqual(code, 0)
        self.assertEqual(text, "used 0.5 rice\n")
        code, text = self.run_cli("list")
        self.assertIn("rice  2", text)
        self.assertEqual(store.load(self.path), {"rice": {"qty": 2, "unit": None, "expires": None}})

    def test_use_last_of_item_removes_it_from_list_and_store(self):
        self.run_cli("add", "rice", "2")
        code, text = self.run_cli("use", "rice", "2")
        self.assertEqual(code, 0)
        self.assertEqual(text, "used 2 rice\n")
        code, text = self.run_cli("list")
        self.assertIn("empty", text)
        self.assertEqual(store.load(self.path), {})

    def test_use_unknown_item_exits_2_and_leaves_store_unchanged(self):
        with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()) as err:
            self.run_cli("use", "ghost", "1")
        self.assertEqual(caught.exception.code, 2)
        self.assertTrue(err.getvalue())
        self.assertEqual(store.load(self.path), {})

    def test_use_more_than_on_hand_exits_2_and_leaves_store_unchanged(self):
        self.run_cli("add", "rice", "1")
        with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()) as err:
            self.run_cli("use", "rice", "2")
        self.assertEqual(caught.exception.code, 2)
        self.assertTrue(err.getvalue())
        self.assertEqual(store.load(self.path), {"rice": {"qty": 1, "unit": None, "expires": None}})

    def test_use_rejects_zero_negative_and_non_numeric_quantity(self):
        for argv in (["use", "rice", "0"], ["use", "rice", "-1"], ["use", "rice", "x"]):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli(*argv)
            self.assertEqual(caught.exception.code, 2)

    def test_min_sets_minimum_and_creates_zero_quantity_item(self):
        code, text = self.run_cli("min", "rice", "2")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum 2 rice\n")
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 0, "unit": None, "expires": None, "min": 2}})
        code, text = self.run_cli("min", "rice", "3")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum 3 rice\n")
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 0, "unit": None, "expires": None, "min": 3}})
        code, text = self.run_cli("list")
        self.assertIn("empty", text)

    def test_min_updates_minimum_of_item_with_quantity(self):
        self.run_cli("add", "rice", "5")
        code, text = self.run_cli("min", "rice", "3")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum 3 rice\n")
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 5, "unit": None, "expires": None, "min": 3}})

    def test_min_zero_clears_minimum_and_drops_zero_quantity_item(self):
        self.run_cli("min", "rice", "2")
        code, text = self.run_cli("min", "rice", "0")
        self.assertEqual(code, 0)
        self.assertEqual(text, "cleared minimum rice\n")
        self.assertEqual(store.load(self.path), {})

    def test_min_zero_keeps_item_with_positive_quantity(self):
        self.run_cli("add", "rice", "5")
        self.run_cli("min", "rice", "2")
        code, text = self.run_cli("min", "rice", "0")
        self.assertEqual(code, 0)
        self.assertEqual(text, "cleared minimum rice\n")
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 5, "unit": None, "expires": None}})

    def test_min_rejects_negative_and_non_numeric_quantity(self):
        self.run_cli("add", "rice", "1")
        before = store.load(self.path)
        for argv in (["min", "rice", "-1"], ["min", "rice", "x"]):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli(*argv)
            self.assertEqual(caught.exception.code, 2)
        self.assertEqual(store.load(self.path), before)

    def test_use_to_zero_hides_used_up_item_with_minimum(self):
        self.run_cli("add", "rice", "2")
        self.run_cli("min", "rice", "1")
        code, text = self.run_cli("use", "rice", "2")
        self.assertEqual(code, 0)
        self.assertEqual(text, "used 2 rice\n")
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 0, "unit": None, "expires": None, "min": 1}})
        code, text = self.run_cli("list")
        self.assertIn("empty", text)

    def test_use_to_zero_drops_item_without_minimum(self):
        self.run_cli("add", "rice", "2")
        code, text = self.run_cli("use", "rice", "2")
        self.assertEqual(code, 0)
        self.assertEqual(text, "used 2 rice\n")
        self.assertEqual(store.load(self.path), {})
        code, text = self.run_cli("list")
        self.assertIn("empty", text)

    def test_add_revives_used_up_item_with_details_intact(self):
        self.run_cli("add", "rice", "2", "--unit", "kg", "--expires", "2027-01-01")
        self.run_cli("min", "rice", "1")
        self.run_cli("use", "rice", "2")
        code, text = self.run_cli("add", "rice", "3")
        self.assertEqual(code, 0)
        self.assertEqual(text, "added 3 rice\n")
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 3, "unit": "kg", "expires": "2027-01-01", "min": 1}})
        code, text = self.run_cli("list")
        self.assertIn("rice  3 kg  expires 2027-01-01", text)

    def test_add_to_used_up_item_honours_new_unit_and_date(self):
        self.run_cli("add", "rice", "2", "--unit", "kg")
        self.run_cli("min", "rice", "1")
        self.run_cli("use", "rice", "2")
        code, text = self.run_cli("add", "rice", "1", "--unit", "g", "--expires", "2028-01-01")
        self.assertEqual(code, 0)
        self.assertEqual(text, "added 1 rice\n")
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 1, "unit": "g", "expires": "2028-01-01", "min": 1}})

    def test_pantry_file_without_minimum_loads_without_minimum(self):
        store.save(self.path, {"rice": {"qty": 2, "unit": None, "expires": None}})
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 2, "unit": None, "expires": None}})
        code, text = self.run_cli("min", "rice", "1")
        self.assertEqual(code, 0)
        self.assertEqual(text, "minimum 1 rice\n")
        self.assertEqual(store.load(self.path),
                         {"rice": {"qty": 2, "unit": None, "expires": None, "min": 1}})


    def test_shopping_lists_items_below_minimum_sorted_by_name(self):
        self.run_cli("add", "rice", "1")
        self.run_cli("min", "rice", "2")
        self.run_cli("add", "beans", "5")
        self.run_cli("min", "beans", "3")
        self.run_cli("add", "milk", "2", "--unit", "l")
        self.run_cli("min", "milk", "1")
        self.run_cli("use", "milk", "2")
        before = store.load(self.path)
        code, text = self.run_cli("shopping")
        self.assertEqual(code, 0)
        self.assertEqual(
            text,
            "milk  need 1 l (have 0, min 1 l)\n"
            "rice  need 1 (have 1, min 2)\n",
        )
        self.assertEqual(store.load(self.path), before)

    def test_shopping_prints_nothing_to_buy_when_nothing_below_minimum(self):
        self.run_cli("add", "rice", "5")
        self.run_cli("min", "rice", "2")
        code, text = self.run_cli("shopping")
        self.assertEqual(code, 0)
        self.assertEqual(text, "Nothing to buy.\n")

    def test_shopping_prints_nothing_to_buy_on_empty_pantry(self):
        code, text = self.run_cli("shopping")
        self.assertEqual(code, 0)
        self.assertEqual(text, "Nothing to buy.\n")
        self.assertFalse(os.path.exists(self.path))

    def test_expiring_lists_items_from_today_through_days(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-12-25"}):
            self.run_cli("add", "rice", "1", "--expires", "2026-12-25")
            self.run_cli("add", "beans", "2", "--expires", "2026-12-26")
            self.run_cli("add", "milk", "1", "--expires", "2026-12-30")
            self.run_cli("add", "fish", "1", "--expires", "2026-12-24")
            self.run_cli("add", "pasta", "1")
            before = store.load(self.path)
            code, text = self.run_cli("expiring", "--days", "2")
        self.assertEqual(code, 0)
        self.assertEqual(
            text,
            "rice  1  expires 2026-12-25\n"
            "beans  2  expires 2026-12-26\n",
        )
        self.assertEqual(store.load(self.path), before)

    def test_expiring_days_zero_lists_only_items_expiring_today(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-12-25"}):
            self.run_cli("add", "zebra", "1", "--expires", "2026-12-25")
            self.run_cli("add", "apple", "2", "--expires", "2026-12-25")
            self.run_cli("add", "cheese", "1", "--unit", "g", "--expires", "2026-12-25")
            self.run_cli("add", "beans", "1", "--expires", "2026-12-26")
            code, text = self.run_cli("expiring", "--days", "0")
        self.assertEqual(code, 0)
        self.assertEqual(
            text,
            "apple  2  expires 2026-12-25\n"
            "cheese  1 g  expires 2026-12-25\n"
            "zebra  1  expires 2026-12-25\n",
        )

    def test_expiring_rejects_missing_negative_or_non_integer_days(self):
        for argv in (["expiring"], ["expiring", "--days"], ["expiring", "--days", "-1"],
                     ["expiring", "--days", "x"], ["expiring", "--days", "1.5"]):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli(*argv)
            self.assertEqual(caught.exception.code, 2)

    def test_expiring_prints_nothing_expiring_when_nothing_matches(self):
        self.run_cli("add", "rice", "1")
        code, text = self.run_cli("expiring", "--days", "5")
        self.assertEqual(code, 0)
        self.assertEqual(text, "Nothing expiring.\n")

    def test_expiring_excludes_used_up_items(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-12-25"}):
            self.run_cli("add", "fish", "2", "--expires", "2026-12-26")
            self.run_cli("min", "fish", "1")
            self.run_cli("use", "fish", "2")
            code, text = self.run_cli("expiring", "--days", "5")
        self.assertEqual(code, 0)
        self.assertEqual(text, "Nothing expiring.\n")

    def test_list_json_prints_array_sorted_by_name_with_nulls(self):
        self.run_cli("add", "rice", "2", "--unit", "kg", "--expires", "2027-01-01")
        self.run_cli("add", "beans", "1")
        self.run_cli("min", "rice", "1")
        self.run_cli("min", "eggs", "1")
        self.run_cli("add", "eggs", "1")
        self.run_cli("use", "eggs", "1")
        code, text = self.run_cli_json("list", "--json")
        self.assertEqual(code, 0)
        expected = [
            {"name": "beans", "qty": 1, "unit": None, "expires": None, "min": None},
            {"name": "rice", "qty": 2, "unit": "kg", "expires": "2027-01-01", "min": 1},
        ]
        data = json.loads(text)
        self.assertEqual(data, expected)
        self.assertEqual(text, json.dumps(data))

    def test_list_json_empty_pantry_prints_exactly_empty_array(self):
        code, text = self.run_cli_json("list", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(text, "[]")

    def test_shopping_json_prints_array_sorted_by_name_including_used_up(self):
        self.run_cli("add", "rice", "1")
        self.run_cli("min", "rice", "2")
        self.run_cli("add", "beans", "1", "--unit", "kg")
        self.run_cli("min", "beans", "3")
        self.run_cli("min", "eggs", "1")
        code, text = self.run_cli_json("shopping", "--json")
        self.assertEqual(code, 0)
        expected = [
            {"name": "beans", "qty": 1, "min": 3, "needed": 2, "unit": "kg"},
            {"name": "eggs", "qty": 0, "min": 1, "needed": 1, "unit": None},
            {"name": "rice", "qty": 1, "min": 2, "needed": 1, "unit": None},
        ]
        data = json.loads(text)
        self.assertEqual(data, expected)
        self.assertEqual(text, json.dumps(data))

    def test_shopping_json_empty_pantry_prints_exactly_empty_array(self):
        code, text = self.run_cli_json("shopping", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(text, "[]")

    def test_expiring_json_prints_array_sorted_by_expiry_then_name(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-12-25"}):
            self.run_cli("add", "rice", "1", "--expires", "2026-12-25")
            self.run_cli("add", "beans", "2", "--expires", "2026-12-26")
            self.run_cli("add", "milk", "1", "--unit", "l", "--expires", "2026-12-26")
            self.run_cli("add", "fish", "1", "--expires", "2026-12-24")
            self.run_cli("add", "pasta", "1")
            code, text = self.run_cli_json("expiring", "--days", "2", "--json")
        self.assertEqual(code, 0)
        expected = [
            {"name": "rice", "qty": 1, "unit": None, "expires": "2026-12-25"},
            {"name": "beans", "qty": 2, "unit": None, "expires": "2026-12-26"},
            {"name": "milk", "qty": 1, "unit": "l", "expires": "2026-12-26"},
        ]
        data = json.loads(text)
        self.assertEqual(data, expected)
        self.assertEqual(text, json.dumps(data))

    def test_expiring_json_empty_view_prints_exactly_empty_array(self):
        with mock.patch.dict(os.environ, {"PANTRY_TODAY": "2026-12-25"}):
            code, text = self.run_cli_json("expiring", "--days", "5", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(text, "[]")

    def test_json_option_only_on_list_shopping_and_expiring(self):
        for argv in (["add", "rice", "1", "--json"], ["use", "rice", "1", "--json"],
                     ["min", "rice", "1", "--json"]):
            with self.assertRaises(SystemExit) as caught, mock.patch("sys.stderr", io.StringIO()):
                self.run_cli(*argv)
            self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
