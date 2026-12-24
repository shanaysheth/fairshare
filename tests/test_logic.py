import json
import tempfile
import unittest
from pathlib import Path

from fairshare.logic import FairShareLogic, parse_amount, split_balances


class LogicTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def make_logic(self, *users):
        logic = FairShareLogic(self.folder / "expenses.json",
                               self.folder / "users.json",
                               iterations=1000)  # fast hashing for tests
        for user in users:
            logic.register_user(user, "test-pass")
        return logic


class SplitTests(LogicTestCase):
    def test_one_payer(self):
        logic = self.make_logic("asha", "ben", "chen")
        logic.add_expense("asha", "90")
        self.assertEqual(logic.get_status(),
                         "asha gets 60.00\nben owes 30.00\nchen owes 30.00")

    def test_several_payers(self):
        logic = self.make_logic("asha", "ben", "chen")
        logic.add_expense("asha", "60")
        logic.add_expense("ben", "30")
        self.assertEqual(logic.get_status(),
                         "asha gets 30.00\nben settled\nchen owes 30.00")

    def test_uneven_split_sums_to_zero(self):
        logic = self.make_logic("asha", "ben", "chen")
        logic.add_expense("asha", "100")
        self.assertEqual(logic.get_status(),
                         "asha gets 66.66\nben owes 33.33\nchen owes 33.33")
        self.assertEqual(sum(split_balances(logic.expenses).values()), 0)

    def test_balances_always_sum_to_zero(self):
        for people in range(1, 8):
            for total in range(0, 101):
                paid = {f"u{i}": 0 for i in range(people)}
                paid["u0"] = total
                balances = split_balances(paid)
                self.assertEqual(sum(balances.values()), 0)

    def test_equal_payments_are_settled(self):
        logic = self.make_logic("asha", "ben")
        logic.add_expense("asha", "0.10")
        logic.add_expense("asha", "0.20")
        logic.add_expense("ben", "0.30")
        self.assertEqual(logic.get_status(), "asha settled\nben settled")

    def test_payments_one_cent_apart_are_settled(self):
        self.assertEqual(split_balances({"a": 333, "b": 333, "c": 334}),
                         {"a": 0, "b": 0, "c": 0})

    def test_no_users(self):
        self.assertEqual(self.make_logic().get_status(), "No users registered")


class AmountTests(LogicTestCase):
    def test_valid_amounts(self):
        self.assertEqual(parse_amount("12"), 1200)
        self.assertEqual(parse_amount("12.5"), 1250)
        self.assertEqual(parse_amount("0.01"), 1)

    def test_bad_amounts_are_rejected_and_not_saved(self):
        logic = self.make_logic("asha")
        for bad in ["0", "-5", "nan", "inf", "-inf", "abc", "",
                    "0.001", "1e100"]:
            with self.subTest(amount=bad):
                ok, _ = logic.add_expense("asha", bad)
                self.assertFalse(ok)
        self.assertEqual(logic.expenses, {"asha": 0})


class StorageTests(LogicTestCase):
    def test_files_created_on_first_run(self):
        self.make_logic()
        self.assertEqual((self.folder / "users.json").read_text(), "{}")
        self.assertEqual((self.folder / "expenses.json").read_text(), "{}")

    def test_data_survives_reload(self):
        logic = self.make_logic("asha")
        logic.add_expense("asha", "25.50")
        reloaded = self.make_logic()
        self.assertEqual(reloaded.expenses, {"asha": 2550})
        self.assertTrue(reloaded.authenticate("asha", "test-pass")[0])

    def test_damaged_file_is_not_overwritten(self):
        path = self.folder / "expenses.json"
        path.write_text("{broken")
        with self.assertRaises(json.JSONDecodeError):
            self.make_logic()
        self.assertEqual(path.read_text(), "{broken")


class PasswordTests(LogicTestCase):
    def test_salted_and_not_stored_in_plain_text(self):
        logic = self.make_logic("asha", "ben")
        asha, ben = logic.users["asha"], logic.users["ben"]
        self.assertNotEqual(asha["salt"], ben["salt"])
        self.assertNotEqual(asha["password"], ben["password"])
        self.assertNotIn("test-pass", (self.folder / "users.json").read_text())

    def test_authentication(self):
        logic = self.make_logic("asha")
        self.assertTrue(logic.authenticate("asha", "test-pass")[0])
        self.assertFalse(logic.authenticate("asha", "wrong")[0])
        self.assertFalse(logic.authenticate("nobody", "test-pass")[0])
        self.assertFalse(logic.register_user("asha", "other")[0])


if __name__ == "__main__":
    unittest.main()
