import pandas as pd
from django.test import SimpleTestCase, override_settings

from . import combine
from .combine import CombineError
from .tests import DataTestCase, csv_file, make_client


class JoinFrameTests(SimpleTestCase):
    def frames(self):
        left = pd.DataFrame({"id": [1, 2, 3, None], "nom": ["a", "b", "c", "d"]})
        right = pd.DataFrame({"id": [2, 3, 4, None], "ville": ["X", "Y", "Z", "W"]})
        return left, right

    def join(self, how, left=None, right=None, **kw):
        l, r = self.frames()
        return combine.join_frames(left if left is not None else l, right if right is not None else r, {"how": how, "left_on": ["id"], "right_on": ["id"], **kw})

    def test_join_types(self):
        for how, rows in [("inner", 2), ("left", 4), ("right", 4), ("outer", 6)]:
            df, rep = self.join(how)
            self.assertEqual((len(df), rep["rows"]), (rows, rows), how)

    def test_empty_keys_never_match_each_other(self):
        df, rep = self.join("inner")
        self.assertEqual(sorted(df["id"]), [2, 3])
        self.assertEqual(rep["both"], 2)

    def test_empty_keys_stay_empty_in_the_result(self):
        df, _ = self.join("outer")
        self.assertEqual(int(df["id"].isna().sum()), 2)
        self.assertFalse(df.astype(str).apply(lambda c: c.str.contains("\u0000")).any().any())

    def test_report_counts(self):
        _, rep = self.join("outer")
        self.assertEqual((rep["both"], rep["left_only"], rep["right_only"]), (2, 2, 2))

    def test_different_key_names_and_overlapping_columns(self):
        left = pd.DataFrame({"k": [1, 2], "v": ["a", "b"]})
        right = pd.DataFrame({"code": [1, 2], "v": ["x", "y"]})
        df, _ = combine.join_frames(left, right, {"how": "inner", "left_on": ["k"], "right_on": ["code"]})
        self.assertEqual(list(df.columns), ["k", "v_left", "code", "v_right"])

    def test_composite_keys(self):
        left = pd.DataFrame({"a": [1, 1], "b": ["x", "y"], "p": [10, 20]})
        right = pd.DataFrame({"a": [1, 1], "b": ["x", "z"], "q": [5, 6]})
        df, _ = combine.join_frames(left, right, {"how": "inner", "left_on": ["a", "b"], "right_on": ["a", "b"]})
        self.assertEqual((len(df), df["q"][0]), (1, 5))

    def test_refusals(self):
        l, r = self.frames()
        cases = [
            ({"how": "cross", "left_on": ["id"], "right_on": ["id"]}, "invalid_how"),
            ({"how": "inner", "left_on": ["zzz"], "right_on": ["id"]}, "unknown_column"),
            ({"how": "inner", "left_on": ["id"], "right_on": ["id", "ville"]}, "invalid_keys"),
            ({"how": "inner", "left_on": [], "right_on": []}, "invalid_keys"),
            ({"how": "inner", "left_on": ["nom"], "right_on": ["id"]}, "incompatible_keys"),
        ]
        for params, code in cases:
            with self.assertRaises(CombineError, msg=code) as ctx:
                combine.join_frames(l, r, params)
            self.assertEqual(ctx.exception.code, code)

    @override_settings(MAX_DATASET_ROWS=50)
    def test_row_explosion_is_refused_before_it_happens(self):
        big = pd.DataFrame({"k": [1] * 10, "a": range(10)})
        other = pd.DataFrame({"k": [1] * 10, "b": range(10)})
        with self.assertRaises(CombineError) as ctx:
            combine.join_frames(big, other, {"how": "inner", "left_on": ["k"], "right_on": ["k"]})
        self.assertEqual(ctx.exception.code, "result_too_large")

    def test_concat(self):
        a = pd.DataFrame({"x": [1], "y": ["a"]})
        b = pd.DataFrame({"x": [2], "z": [True]})
        df, rep = combine.concat_frames([a, b])
        self.assertEqual((list(df.columns), len(df), rep["columns_partial"], rep["columns_in_all"]), (["x", "y", "z"], 2, ["y", "z"], 1))
        with self.assertRaises(CombineError) as ctx:
            combine.concat_frames([a, pd.DataFrame({"x": ["t"]})])
        self.assertEqual(ctx.exception.code, "incompatible_columns")
        with self.assertRaises(CombineError):
            combine.concat_frames([a])


class CombineApiTests(DataTestCase):
    def setUp(self):
        super().setUp()
        self.a = self.upload(csv_file("id,nom\n1,a\n2,b\n3,c\n", name="a.csv")).json()
        self.b = self.upload(csv_file("id,ville\n2,X\n3,Y\n4,Z\n", name="b.csv")).json()
        self.base = f"/api/projects/{self.project.id}/combine/"
        self.join = {"kind": "join", "left": self.a["id"], "right": self.b["id"], "left_on": ["id"], "right_on": ["id"], "how": "left"}

    def post(self, url, data, client=None):
        return self.call("post", url, data, client=client, format="json")

    def test_preview_then_create_a_new_dataset(self):
        pv = self.post(self.base + "preview/", self.join)
        self.assertEqual(pv.status_code, 200, pv.content)
        body = pv.json()
        self.assertEqual((body["n_rows"], body["columns"], body["report"]["both"], body["report"]["left_only"]), (3, ["id", "nom", "ville"], 2, 1))
        self.assertEqual(self.client_.get(f"/api/projects/{self.project.id}/datasets/").json().__len__(), 2)  # rien créé par l'aperçu
        r = self.post(self.base, {**self.join, "name": "Annonces + villes"})
        self.assertEqual(r.status_code, 201, r.content)
        made = r.json()
        self.assertEqual((made["name"], made["n_rows"], made["n_cols"], made["source"]["kind"]), ("Annonces + villes", 3, 3, "join"))
        self.assertEqual(self.client_.get(f"/api/datasets/{made['id']}/preview/").json()["rows"][0][:2], [1, "a"])

    def test_join_uses_the_cleaned_tables(self):
        up = self.upload(csv_file("id,nom\n1,a\n1,a\n2,b\n", name="d.csv")).json()
        self.call("post", f"/api/datasets/{up['id']}/clean/steps/", {"op": "drop_duplicates", "params": {}}, format="json")
        r = self.post(self.base + "preview/", {**self.join, "left": up["id"], "how": "inner"})
        self.assertEqual(r.json()["n_rows"], 1)  # id=2 ; le doublon a été retiré avant la jointure

    def test_concat(self):
        r = self.post(self.base, {"kind": "concat", "datasets": [self.a["id"], self.b["id"]], "name": "Tout"})
        self.assertEqual((r.status_code, r.json()["n_rows"], r.json()["n_cols"]), (201, 6, 3))

    def test_errors_are_coded(self):
        def code(data, url=None):
            r = self.post(url or self.base + "preview/", data)
            self.assertEqual(r.status_code, 400, r.content)
            return self.codes(r, "combine")[0]

        self.assertEqual(code({**self.join, "how": "weird"}), "invalid_how")
        self.assertEqual(code({"kind": "zip"}), "invalid_kind")
        self.assertEqual(code({**self.join, "left_on": ["nom"]}), "incompatible_keys")
        self.assertEqual(code({**self.join, "left": "pas-un-id"}), "unknown_dataset")
        self.assertEqual(code({"kind": "concat", "datasets": [self.a["id"], self.a["id"]]}), "invalid_datasets")

    def test_name_required_and_limits(self):
        self.assertEqual(self.codes(self.post(self.base, self.join), "name"), ["required"])
        with override_settings(MAX_DATASETS_PER_PROJECT=2):
            self.assertEqual(self.post(self.base, {**self.join, "name": "x"}).status_code, 403)

    def test_cannot_combine_other_users_or_other_projects_files(self):
        bob = make_client(self.other)
        self.assertEqual(self.post(self.base + "preview/", self.join, client=bob).status_code, 404)
        from .models import Project

        other_project = Project.objects.create(owner=self.user, name="Autre projet")
        r = self.post(f"/api/projects/{other_project.id}/combine/preview/", self.join)
        self.assertEqual((r.status_code, self.codes(r, "combine")), (400, ["unknown_dataset"]))

    def test_writes_need_csrf_token(self):
        self.assertEqual(self.client_.post(self.base, {**self.join, "name": "x"}, format="json").status_code, 403)
