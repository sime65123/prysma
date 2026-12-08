import pandas as pd
from django.test import SimpleTestCase

from . import cleaning
from .cleaning import OpError, apply_step
from .tests import DataTestCase, csv_file

MESSY = (
    "id,ville,prix,note,pays\n"
    "1,Douala ,\"1 250,5\",10,CM\n"
    "2,douala,900,,CM\n"
    "3,Douala,800,12,CM\n"
    "4,Yaoundé,700,11,CM\n"
    "5,Yaoundé,650,300,CM\n"
    "5,Yaoundé,650,300,CM\n"
)


class OperationTests(SimpleTestCase):
    def df(self):
        return pd.DataFrame({"ville": [" Douala", "douala", "Douala", "Yaoundé", None], "prix": ["1,5", "2", "3", "4", None], "n": [1, 2, 3, 4, 500]})

    def test_trim_spaces(self):
        out, s = apply_step(self.df(), "trim_spaces", {"columns": ["ville"]})
        self.assertEqual(out["ville"][0], "Douala")
        self.assertEqual(s["affected"], 1)

    def test_harmonize_picks_the_most_frequent_variant_and_keeps_missing(self):
        out, s = apply_step(self.df(), "harmonize_spelling", {"columns": ["ville"]})
        self.assertEqual(list(out["ville"][:4]), ["Douala"] * 3 + ["Yaoundé"])
        self.assertTrue(pd.isna(out["ville"][4]))
        self.assertEqual(s["affected"], 2)

    def test_convert_numbers_handles_decimal_comma_and_refuses_real_text(self):
        out, _ = apply_step(self.df(), "convert_numbers", {"columns": ["prix"]})
        self.assertEqual(out["prix"][0], 1.5)
        with self.assertRaises(OpError) as ctx:
            apply_step(self.df(), "convert_numbers", {"columns": ["ville"]})
        self.assertEqual(ctx.exception.code, "not_convertible")

    def test_phone_numbers_with_spaces_are_not_numbers(self):
        df = pd.DataFrame({"tel": ["655 12 34 56", "677 98 76 54"], "prix": ["1 250,5", "980"]})
        with self.assertRaises(OpError):
            apply_step(df, "convert_numbers", {"columns": ["tel"]})
        out, _ = apply_step(df, "convert_numbers", {"columns": ["prix"]})
        self.assertEqual(list(out["prix"]), [1250.5, 980.0])

    def test_convert_dates_and_dayfirst(self):
        df = pd.DataFrame({"d": ["03/04/2024", "05/04/2024"]})
        month_first, _ = apply_step(df, "convert_dates", {"columns": ["d"]})
        day_first, _ = apply_step(df, "convert_dates", {"columns": ["d"], "dayfirst": True})
        self.assertEqual((month_first["d"][0].month, day_first["d"][0].month), (3, 4))

    def test_fill_missing_strategies(self):
        df = pd.DataFrame({"a": [1.0, 2.0, 9.0, None], "t": ["x", "x", "y", None]})
        self.assertEqual(apply_step(df, "fill_missing", {"column": "a", "strategy": "median"})[0]["a"][3], 2)
        self.assertEqual(apply_step(df, "fill_missing", {"column": "t", "strategy": "mode"})[0]["t"][3], "x")
        self.assertEqual(apply_step(df, "fill_missing", {"column": "a", "strategy": "constant", "value": "0,5"})[0]["a"][3], 0.5)
        with self.assertRaises(OpError):
            apply_step(df, "fill_missing", {"column": "t", "strategy": "mean"})
        with self.assertRaises(OpError):
            apply_step(df, "fill_missing", {"column": "a", "strategy": "constant", "value": "abc"})
        with self.assertRaises(OpError) as ctx:
            apply_step(df, "fill_missing", {"column": "a", "strategy": "inconnu"})
        self.assertEqual(ctx.exception.code, "invalid_params")

    def test_drop_duplicates_and_missing_rows_and_columns(self):
        df = pd.DataFrame({"a": [1, 1, 2, None], "b": [1, 1, 2, 3]})
        self.assertEqual(len(apply_step(df, "drop_duplicates", {})[0]), 3)
        self.assertEqual(len(apply_step(df, "drop_missing_rows", {"columns": ["a"]})[0]), 3)
        self.assertEqual(list(apply_step(df, "drop_columns", {"columns": ["b"]})[0].columns), ["a"])
        with self.assertRaises(OpError) as ctx:
            apply_step(df, "drop_columns", {"columns": ["a", "b"]})
        self.assertEqual(ctx.exception.code, "would_empty_table")

    def test_outliers_remove_and_clip(self):
        out, s = apply_step(self.df(), "handle_outliers", {"column": "n", "action": "remove"})
        self.assertEqual((len(out), s["affected"]), (4, 1))
        clipped, _ = apply_step(self.df(), "handle_outliers", {"column": "n", "action": "clip"})
        self.assertLess(clipped["n"].max(), 500)
        self.assertEqual(len(clipped), 5)

    def test_no_change_unknown_column_and_bad_params_are_refused(self):
        df = pd.DataFrame({"a": [1, 2]})
        for op, params, code in [
            ("drop_duplicates", {}, "no_change"),
            ("trim_spaces", {"columns": ["zzz"]}, "unknown_column"),
            ("trim_spaces", {"columns": "a"}, "invalid_params"),
            ("trim_spaces", {"columns": []}, "invalid_params"),
            ("trim_spaces", {"columns": [1]}, "invalid_params"),
            ("rm -rf", {}, "invalid_params"),
            ("drop_duplicates", [], "invalid_params"),
        ]:
            with self.assertRaises(OpError, msg=op) as ctx:
                apply_step(df, op, params)
            self.assertEqual(ctx.exception.code, code, op)

    def test_input_is_never_modified(self):
        df = self.df()
        before = df.copy()
        apply_step(df, "trim_spaces", {"columns": ["ville"]})
        apply_step(df, "harmonize_spelling", {"columns": ["ville"]})
        pd.testing.assert_frame_equal(df, before)

    def test_suggestions_only_keep_useful_fixes_in_a_sensible_order(self):
        from . import profiling

        df = self.df()
        ids = [s["id"] for s in cleaning.suggest(df, profiling.profile_dataframe(df))]
        self.assertLess(ids.index("trim_spaces"), ids.index("harmonize_spelling"))
        self.assertIn("convert_numbers", ids)
        self.assertNotIn("drop_duplicates", ids)  # aucun doublon exact : pas de suggestion inutile


class CleaningApiTests(DataTestCase):
    def setUp(self):
        super().setUp()
        self.body = self.upload(csv_file(MESSY)).json()
        self.base = f"/api/datasets/{self.body['id']}/"

    def step(self, op, params=None, client=None):
        return self.call("post", self.base + "clean/steps/", {"op": op, "params": params or {}}, client=client, format="json")

    def test_state_without_steps_offers_suggestions(self):
        r = self.client_.get(self.base + "clean/")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["steps"], [])
        ids = [s["id"] for s in data["suggestions"]]
        self.assertTrue({"trim_spaces", "harmonize_spelling", "convert_numbers", "drop_duplicates"} <= set(ids), ids)
        self.assertEqual(data["n_rows"], 6)

    def test_apply_steps_updates_profile_and_suggestions_and_keeps_the_original(self):
        self.assertEqual(self.step("drop_duplicates").status_code, 201)
        r = self.step("convert_numbers", {"columns": ["prix"]})
        self.assertEqual(r.status_code, 201, r.content)
        data = r.json()
        self.assertEqual((data["n_rows"], len(data["steps"])), (5, 2))
        cols = {c["name"]: c for c in data["profile"]["columns"]}
        self.assertEqual(cols["prix"]["kind"], "numeric")
        self.assertNotIn("drop_duplicates", [s["id"] for s in data["suggestions"]])
        original = self.client_.get(self.base).json()
        self.assertEqual(original["profile"]["n_rows"], 6)  # l'original n'a pas bougé
        self.assertEqual(original["steps_count"], 2)

    def test_dry_run_changes_nothing_and_shows_examples(self):
        r = self.call("post", self.base + "clean/dry-run/", {"op": "harmonize_spelling", "params": {"columns": ["ville"]}}, format="json")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual((body["kind"], body["affected"]), ("cells", 2))
        self.assertEqual({(e["before"], e["after"]) for e in body["examples"]}, {("Douala ", "Douala"), ("douala", "Douala")})
        self.assertEqual(self.client_.get(self.base + "clean/").json()["steps"], [])
        rows = self.call("post", self.base + "clean/dry-run/", {"op": "drop_duplicates", "params": {}}, format="json").json()
        self.assertEqual((rows["kind"], rows["rows_before"], rows["rows_after"]), ("rows", 6, 5))

    def test_refused_steps_are_not_recorded_and_explain_why(self):
        for op, params, code in [("drop_duplicates", None, None), ("trim_spaces", {"columns": ["zzz"]}, "unknown_column"), ("convert_numbers", {"columns": ["ville"]}, "not_convertible"), ("nimporte", {}, "invalid_params")]:
            r = self.step(op, params)
            self.assertIn(r.status_code, (201, 400))
            if r.status_code == 400:
                self.assertEqual(self.codes(r, "operation"), [code])
        before = len(self.client_.get(self.base + "clean/").json()["steps"])
        r = self.step("drop_duplicates")
        self.assertEqual((r.status_code, self.codes(r, "operation")), (400, ["no_change"]))
        self.assertEqual(len(self.client_.get(self.base + "clean/").json()["steps"]), before)

    def test_undo_last_and_reset(self):
        self.step("drop_duplicates")
        self.step("convert_numbers", {"columns": ["prix"]})
        r = self.call("delete", self.base + "clean/steps/last/")
        self.assertEqual((r.status_code, [s["op"] for s in r.json()["steps"]], r.json()["n_rows"]), (200, ["drop_duplicates"], 5))
        r = self.call("delete", self.base + "clean/steps/")
        self.assertEqual((r.json()["steps"], r.json()["n_rows"]), ([], 6))
        self.assertEqual(self.call("delete", self.base + "clean/steps/last/").status_code, 404)

    def test_preview_and_export_use_the_cleaned_table(self):
        self.step("drop_duplicates")
        self.step("convert_numbers", {"columns": ["prix"]})
        pv = self.client_.get(self.base + "preview/?cleaned=1").json()
        self.assertEqual((pv["total"], len(pv["rows"])), (5, 5))
        self.assertEqual(self.client_.get(self.base + "preview/").json()["total"], 6)
        resp = self.client_.get(self.base + "export/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp["Content-Disposition"])
        self.assertIn("_clean.csv", resp["Content-Disposition"])
        text = resp.content.decode("utf-8-sig")
        self.assertEqual(len(text.strip().splitlines()), 6)  # en-tête + 5 lignes
        self.assertIn("1250.5", text)

    def test_export_neutralizes_spreadsheet_formulas(self):
        up = self.upload(csv_file("a,b\n=SUM(1+1),x\n+cmd,y\n@z,w\nnormal,v\n"), name="f").json()
        text = self.client_.get(f"/api/datasets/{up['id']}/export/").content.decode("utf-8-sig")
        self.assertIn("'=SUM(1+1)", text)
        self.assertIn("'+cmd", text)
        self.assertIn("'@z", text)
        self.assertIn("normal", text)

    def test_replay_on_another_file_skips_what_does_not_apply(self):
        self.step("trim_spaces", {"columns": ["ville"]})
        self.step("drop_duplicates")
        self.step("drop_columns", {"columns": ["note"]})
        other = self.upload(csv_file("id,ville\n1,Douala \n2,Douala \n2,Douala \n"), name="autre").json()
        url = f"/api/datasets/{other['id']}/clean/replay/"
        r = self.call("post", url, {"source": self.body["id"]}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        self.assertEqual((body["applied"], [(s["op"], s["reason"]) for s in body["skipped"]]), (2, [("drop_columns", "unknown_column")]))
        self.assertEqual(body["n_rows"], 2)
        self.assertEqual(self.call("post", url, {"source": other["id"]}, format="json").status_code, 400)  # même fichier

    def test_replay_cannot_use_someone_elses_file(self):
        from .tests import make_client

        bob = make_client(self.other)
        project = self.project.__class__.objects.create(owner=self.other, name="Autre")
        theirs = self.call("post", f"/api/projects/{project.id}/datasets/", {"file": csv_file("a\n1\n1\n")}, client=bob, format="multipart").json()
        self.call("post", f"/api/datasets/{theirs['id']}/clean/steps/", {"op": "drop_duplicates", "params": {}}, client=bob, format="json")
        r = self.call("post", self.base + "clean/replay/", {"source": theirs["id"]}, format="json")
        self.assertEqual((r.status_code, self.codes(r, "source")), (400, ["unknown_source"]))

    def test_other_users_get_404_everywhere(self):
        from .tests import make_client

        bob = make_client(self.other)
        for method, path, data in [("get", "clean/", None), ("post", "clean/steps/", {"op": "drop_duplicates", "params": {}}), ("post", "clean/dry-run/", {"op": "drop_duplicates", "params": {}}), ("delete", "clean/steps/last/", None), ("delete", "clean/steps/", None), ("get", "export/", None)]:
            r = self.call(method, self.base + path, data, client=bob, format="json") if data is not None else self.call(method, self.base + path, client=bob)
            self.assertEqual(r.status_code, 404, path)

    def test_writes_need_csrf_token(self):
        self.assertEqual(self.client_.post(self.base + "clean/steps/", {"op": "drop_duplicates", "params": {}}, format="json").status_code, 403)
        self.assertEqual(self.client_.delete(self.base + "clean/steps/").status_code, 403)

    def test_reading_the_file_differently_discards_the_old_steps(self):
        self.step("drop_duplicates")
        r = self.call("patch", self.base, {"delimiter": ";"}, format="json")
        self.assertEqual(r.json()["steps_count"], 0)
        self.assertEqual(self.client_.get(self.base + "clean/").json()["steps"], [])

    def test_step_limit(self):
        from django.test import override_settings

        with override_settings():
            from . import clean_views

            old = clean_views.MAX_STEPS
            clean_views.MAX_STEPS = 1
            try:
                self.assertEqual(self.step("drop_duplicates").status_code, 201)
                self.assertEqual(self.step("convert_numbers", {"columns": ["prix"]}).status_code, 403)
            finally:
                clean_views.MAX_STEPS = old
