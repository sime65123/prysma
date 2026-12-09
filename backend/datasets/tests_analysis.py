import pandas as pd
from django.test import SimpleTestCase

from . import analysis, cleaning
from .analysis import AnalysisError
from .tests import DataTestCase, csv_file, make_client


def frame():
    return pd.DataFrame(
        {
            "ville": ["Douala", "Douala", "Yaoundé", "Yaoundé", "Yaoundé", None],
            "prix": [100.0, 300.0, 50.0, 70.0, None, 999.0],
            "surface": [10, 20, 5, 7, 4, 1],
        }
    )


class CleaningAdditionsTests(SimpleTestCase):
    def test_currency_and_unit_text_becomes_numbers(self):
        df = pd.DataFrame({"prix": ["38 467 675 FCFA", "1200000", "12 500 000 XAF", "38.467.675", "45 m²", None]})
        out, _ = cleaning.apply_step(df, "convert_numbers", {"columns": ["prix"]})
        self.assertEqual(out["prix"].dropna().tolist(), [38467675.0, 1200000.0, 12500000.0, 38467675.0, 45.0])

    def test_words_are_not_turned_into_numbers(self):
        with self.assertRaises(cleaning.OpError):
            cleaning.apply_step(pd.DataFrame({"x": ["12 FCFA", "bonjour"]}), "convert_numbers", {"columns": ["x"]})

    def test_spelling_ignores_accents_and_prefers_mixed_case(self):
        df = pd.DataFrame({"ville": ["Yaoundé", "yaounde", "douala", "Douala", "DOUALA"]})
        out, _ = cleaning.apply_step(df, "harmonize_spelling", {"columns": ["ville"]})
        self.assertEqual(set(out["ville"]), {"Yaoundé", "Douala"})

    def test_replace_values(self):
        df = pd.DataFrame({"ville": ["yaounde centre", "Yaoundé", None]})
        out, s = cleaning.apply_step(df, "replace_values", {"column": "ville", "mapping": {"yaounde centre": "Yaoundé"}})
        self.assertEqual((out["ville"].tolist()[:2], s["affected"]), (["Yaoundé", "Yaoundé"], 1))
        for bad in ({"column": "ville", "mapping": {}}, {"column": "ville", "mapping": {"a": 1}}, {"column": "ville", "mapping": "x"}):
            with self.assertRaises(cleaning.OpError):
                cleaning.apply_step(df, "replace_values", bad)
        with self.assertRaises(cleaning.OpError) as ctx:
            cleaning.apply_step(df, "replace_values", {"column": "ville", "mapping": {"zzz": "a"}})
        self.assertEqual(ctx.exception.code, "no_change")

    def test_add_column(self):
        out, _ = cleaning.apply_step(frame(), "add_column", {"name": "prix_m2", "how": "div", "left": "prix", "right": "surface"})
        self.assertEqual(out["prix_m2"].tolist()[:2], [10.0, 15.0])
        self.assertTrue(pd.isna(out["prix_m2"][4]))
        out, _ = cleaning.apply_step(frame(), "add_column", {"name": "x2", "how": "mul", "left": "surface", "value": 2})
        self.assertEqual(out["x2"][0], 20)

    def test_add_column_division_by_zero_is_empty_and_refusals(self):
        df = pd.DataFrame({"a": [1.0, 2.0], "b": [0, 2]})
        out, _ = cleaning.apply_step(df, "add_column", {"name": "r", "how": "div", "left": "a", "right": "b"})
        self.assertTrue(pd.isna(out["r"][0]) and out["r"][1] == 1.0)
        for bad, code in [
            ({"name": "a", "how": "add", "left": "a", "value": 1}, "name_taken"),
            ({"name": "n", "how": "pow", "left": "a", "value": 1}, "invalid_params"),
            ({"name": "n", "how": "add", "left": "zz", "value": 1}, "unknown_column"),
            ({"name": "n", "how": "add", "left": "a", "value": True}, "invalid_params"),
            ({"name": "", "how": "add", "left": "a", "value": 1}, "invalid_params"),
        ]:
            with self.assertRaises(cleaning.OpError) as ctx:
                cleaning.apply_step(df, "add_column", bad)
            self.assertEqual(ctx.exception.code, code)
        with self.assertRaises(cleaning.OpError):
            cleaning.apply_step(pd.DataFrame({"t": ["x"], "n": [1]}), "add_column", {"name": "z", "how": "add", "left": "t", "right": "n"})


class AnalysisTests(SimpleTestCase):
    def test_mean_by_group_sorted(self):
        r = analysis.run(frame(), {"kind": "aggregate", "group_by": ["ville"], "metrics": [{"column": "prix", "fn": "mean"}, {"fn": "count"}], "sort": {"by": "mean_prix", "desc": True}})
        self.assertEqual(r["columns"], ["ville", "mean_prix", "count"])
        self.assertEqual(r["rows"], [["Douala", 200.0, 2], ["Yaoundé", 60.0, 3]])  # ligne sans ville ignorée ; valeur vide ignorée dans la moyenne

    def test_two_group_columns_and_no_group(self):
        df = frame().assign(type=["a", "b", "a", "a", "b", "b"])
        r = analysis.run(df, {"kind": "aggregate", "group_by": ["ville", "type"], "metrics": [{"column": "surface", "fn": "sum"}]})
        self.assertEqual(len(r["rows"]), 4)
        r = analysis.run(frame(), {"kind": "aggregate", "metrics": [{"column": "prix", "fn": "max"}, {"column": "prix", "fn": "median"}]})
        self.assertEqual(r["rows"], [[999.0, 100.0]])

    def test_rank_top_and_bottom(self):
        top = analysis.run(frame(), {"kind": "rank", "sort_by": "prix", "limit": 2})
        self.assertEqual([r[1] for r in top["rows"]], [999.0, 300.0])
        low = analysis.run(frame(), {"kind": "rank", "sort_by": "prix", "desc": False, "limit": 2, "columns": ["ville"]})
        self.assertEqual(low["columns"], ["ville", "prix"])
        self.assertEqual([r[1] for r in low["rows"]], [50.0, 70.0])  # valeur vide jamais en tête

    def test_refusals(self):
        bad = [
            {"kind": "aggregate", "group_by": ["nope"], "metrics": [{"fn": "count"}]},
            {"kind": "aggregate", "group_by": ["a", "b", "c"], "metrics": [{"fn": "count"}]},
            {"kind": "aggregate", "metrics": [{"column": "ville", "fn": "mean"}]},
            {"kind": "aggregate", "metrics": [{"column": "prix", "fn": "evil"}]},
            {"kind": "aggregate", "metrics": [{"column": "prix", "fn": "sum"}, {"column": "prix", "fn": "sum"}]},
            {"kind": "aggregate", "metrics": [{"fn": "count"}], "sort": {"by": "zzz"}},
            {"kind": "aggregate", "metrics": [{"fn": "count"}], "limit": 0},
            {"kind": "rank", "sort_by": "ville"},
            {"kind": "rank", "sort_by": "prix", "limit": 10**6},
            {"kind": "other"},
            [],
        ]
        for spec in bad:
            with self.assertRaises(AnalysisError, msg=str(spec)):
                analysis.run(frame(), spec)


class AnalysisApiTests(DataTestCase):
    def test_uses_cleaned_table_and_is_private(self):
        up = self.upload(csv_file("ville,prix\nDouala,100\nDouala,100\nYaoundé,50\n", name="p.csv")).json()
        self.call("post", f"/api/datasets/{up['id']}/clean/steps/", {"op": "drop_duplicates", "params": {}}, format="json")
        spec = {"kind": "aggregate", "group_by": ["ville"], "metrics": [{"column": "prix", "fn": "sum"}], "sort": {"by": "sum_prix", "desc": False}}
        r = self.call("post", f"/api/datasets/{up['id']}/analysis/", spec, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["rows"], [["Yaoundé", 50], ["Douala", 100]])
        err = self.call("post", f"/api/datasets/{up['id']}/analysis/", {"kind": "rank", "sort_by": "ville"}, format="json")
        self.assertEqual((err.status_code, err.json()["errors"]["analysis"][0]["code"], err.json()["errors"]["analysis"][0].get("code")), (400, "not_numeric", "not_numeric"))
        self.assertEqual(err.json()["column"], "ville")
        self.assertEqual(self.call("post", f"/api/datasets/{up['id']}/analysis/", spec, client=make_client(self.other), format="json").status_code, 404)
