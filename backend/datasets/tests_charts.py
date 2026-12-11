import numpy as np
import pandas as pd
from django.test import SimpleTestCase

from . import charts, profiling
from .charts import ChartError
from .tests import DataTestCase, csv_file, make_client


def frame():
    rng = np.random.default_rng(1)
    n = 60
    surf = rng.integers(20, 120, n)
    return pd.DataFrame(
        {
            "ville": rng.choice(["Douala", "Yaoundé", "Bafoussam"], n),
            "surface": surf,
            "prix": surf * 1000 + rng.integers(0, 500, n),
            "date": pd.date_range("2025-01-01", periods=n, freq="7D"),
        }
    )


class ChartDataTests(SimpleTestCase):
    def test_bar_and_pie(self):
        df = frame()
        b = charts.chart_data(df, {"kind": "bar", "x": "ville", "metric": {"fn": "mean", "column": "prix"}})
        self.assertEqual(sorted(b["labels"]), ["Bafoussam", "Douala", "Yaoundé"])
        self.assertEqual(b["values"], sorted(b["values"], reverse=True))
        p = charts.chart_data(df, {"kind": "pie", "x": "ville", "metric": {"fn": "count"}})
        self.assertEqual(sum(p["values"]), len(df))

    def test_pie_groups_the_tail_into_others(self):
        df = pd.DataFrame({"c": [f"v{i}" for i in range(20)] * 2})
        p = charts.chart_data(df, {"kind": "pie", "x": "c", "limit": 5})
        self.assertEqual((len(p["labels"]), p["labels"][-1], sum(p["values"])), (6, charts.OTHERS, 40))

    def test_line_by_month_and_by_number(self):
        df = frame()
        ln = charts.chart_data(df, {"kind": "line", "x": "date", "metric": {"fn": "sum", "column": "prix"}, "bucket": "month"})
        self.assertEqual(ln["labels"], sorted(ln["labels"]))
        self.assertTrue(ln["labels"][0].startswith("2025-01"))
        self.assertAlmostEqual(sum(ln["values"]), df["prix"].sum())
        self.assertEqual(charts.chart_data(df, {"kind": "line", "x": "surface"})["kind"], "line")

    def test_line_accepts_categories_and_area_exists(self):
        df = frame()
        r = charts.chart_data(df, {"kind": "line", "x": "ville", "metric": {"fn": "count"}})
        self.assertEqual(r["labels"], sorted(r["labels"]))
        self.assertEqual(charts.chart_data(df, {"kind": "area", "x": "date"})["kind"], "area")

    def test_series_split_stack_sort_and_limit(self):
        df = frame().assign(type=np.where(np.arange(60) % 2 == 0, "Studio", "Villa"))
        r = charts.chart_data(df, {"kind": "bar", "x": "ville", "series": "type", "metric": {"fn": "count"}, "stack": True, "sort": "label"})
        self.assertEqual(r["labels"], sorted(r["labels"]))
        self.assertEqual({s["name"] for s in r["series"]}, {"Studio", "Villa"})
        self.assertEqual(sum(sum(s["values"]) for s in r["series"]), 60)
        top = charts.chart_data(df, {"kind": "bar", "x": "ville", "limit": 2, "sort": "value_asc"})
        self.assertEqual((len(top["labels"]), top["values"], top["truncated"]), (2, sorted(top["values"]), True))
        ln = charts.chart_data(df, {"kind": "line", "x": "date", "series": "ville", "metric": {"fn": "mean", "column": "prix"}})
        self.assertEqual(len(ln["series"]), 3)
        for bad in ({"kind": "bar", "x": "ville", "series": "ville"}, {"kind": "bar", "x": "ville", "series": "zz"}, {"kind": "bar", "x": "ville", "sort": "evil"}):
            with self.assertRaises(ChartError):
                charts.chart_data(df, bad)
        for bad in ({"kind": "bar", "x": "a", "stack": "yes"}, {"kind": "bar", "x": "a", "series": 4}):
            with self.assertRaises(ChartError):
                charts.validate_spec(bad)

    def test_several_measures_on_the_y_axis(self):
        df = frame()
        r = charts.chart_data(df, {"kind": "bar", "x": "ville", "metrics": [{"fn": "mean", "column": "prix"}, {"fn": "mean", "column": "surface"}, {"fn": "count"}]})
        self.assertEqual([s["name"] for s in r["series"]], ["mean|prix", "mean|surface", "count|"])
        self.assertEqual(len(r["labels"]), 3)
        self.assertEqual(r["values"], r["series"][0]["values"])
        self.assertEqual(r["values"], sorted(r["values"], reverse=True))
        for bad in (
            {"kind": "bar", "x": "ville", "metrics": [{"fn": "count"}, {"fn": "count"}]},
            {"kind": "bar", "x": "ville", "metrics": [{"fn": "count"}, {"fn": "sum", "column": "prix"}], "series": "date"},
            {"kind": "bar", "x": "ville", "metrics": []},
            {"kind": "bar", "x": "ville", "metrics": [{"fn": "count"}] * 5},
        ):
            with self.assertRaises(ChartError):
                charts.chart_data(df, bad)

    def test_raw_values_without_calculation(self):
        df = pd.DataFrame({"id": ["a", "b", "c", "d"], "prix": [30.0, 10.0, None, 20.0]})
        r = charts.chart_data(df, {"kind": "bar", "x": "id", "metric": {"fn": "raw", "column": "prix"}, "limit": 2})
        self.assertEqual((r["labels"], r["values"], r["truncated"]), (["a", "d"], [30.0, 20.0], True))
        ln = charts.chart_data(df, {"kind": "line", "x": "id", "metric": {"fn": "raw", "column": "prix"}})
        self.assertEqual(ln["labels"], ["a", "b", "d"])
        with self.assertRaises(ChartError):
            charts.chart_data(df, {"kind": "bar", "x": "id", "metric": {"fn": "raw", "column": "id"}})
        with self.assertRaises(ChartError):
            charts.chart_data(df, {"kind": "bar", "x": "id", "metric": {"fn": "raw", "column": "prix"}, "limit": 9999})

    def test_boxplot(self):
        df = pd.DataFrame({"g": ["a"] * 10 + ["b"] * 10, "v": list(range(10)) + [1] * 9 + [500]})
        r = charts.chart_data(df, {"kind": "boxplot", "x": "g", "y": "v"})
        by = {b["name"]: b for b in r["boxes"]}
        self.assertEqual((by["a"]["median"], by["a"]["n_outliers"]), (4.5, 0))
        self.assertEqual((by["b"]["n_outliers"], by["b"]["outliers"], by["b"]["max"]), (1, [500.0], 1.0))
        self.assertEqual(charts.chart_data(df, {"kind": "boxplot", "y": "v"})["boxes"][0]["name"], "v")
        with self.assertRaises(ChartError):
            charts.chart_data(df, {"kind": "boxplot", "y": "g"})

    def test_heatmap(self):
        df = frame().assign(type=np.where(np.arange(60) % 2 == 0, "Studio", "Villa"))
        r = charts.chart_data(df, {"kind": "heatmap", "x": "ville", "y": "type", "metric": {"fn": "count"}})
        self.assertEqual(sum(c[2] for c in r["cells"]), 60)
        self.assertTrue(all(0 <= c[0] < len(r["x_labels"]) and 0 <= c[1] < len(r["y_labels"]) for c in r["cells"]))
        with self.assertRaises(ChartError):
            charts.chart_data(df, {"kind": "heatmap", "x": "ville", "y": "ville"})

    def test_scatter_colour_and_size(self):
        df = frame()
        r = charts.chart_data(df, {"kind": "scatter", "x": "surface", "y": "prix", "series": "ville", "size": "surface"})
        self.assertEqual({g["name"] for g in r["groups"]}, {"Douala", "Yaoundé", "Bafoussam"})
        self.assertEqual((len(r["points"][0]), r["sized"]), (3, True))
        with self.assertRaises(ChartError):
            charts.chart_data(df, {"kind": "scatter", "x": "surface", "y": "prix", "size": "ville"})

    def test_filters(self):
        df = frame()
        def n(f):
            return sum(charts.chart_data(df, {"kind": "bar", "x": "ville", "filters": f})["values"])
        self.assertEqual(n([{"column": "ville", "op": "eq", "value": "Douala"}]), int((df["ville"] == "Douala").sum()))
        self.assertEqual(n([{"column": "ville", "op": "in", "value": ["Douala", "Yaoundé"]}]), int(df["ville"].isin(["Douala", "Yaoundé"]).sum()))
        self.assertEqual(n([{"column": "prix", "op": "gt", "value": 50000}, {"column": "ville", "op": "ne", "value": "Douala"}]), int(((df["prix"] > 50000) & (df["ville"] != "Douala")).sum()))
        self.assertEqual(n([{"column": "ville", "op": "contains", "value": "OUA"}]), int(df["ville"].str.contains("oua", case=False).sum()))
        self.assertEqual(n([{"column": "date", "op": "gte", "value": "2025-06-01"}]), int((df["date"] >= "2025-06-01").sum()))
        self.assertEqual(n([{"column": "ville", "op": "notnull"}]), 60)
        with self.assertRaises(ChartError) as ctx:
            n([{"column": "ville", "op": "eq", "value": "Nulle part"}])
        self.assertEqual(ctx.exception.code, "no_data")
        for bad in ([{"column": "zz", "op": "eq", "value": 1}], [{"column": "ville", "op": "gt", "value": "x"}], [{"column": "prix", "op": "gt", "value": "abc"}], [{"column": "ville", "op": "evil"}], [{"column": "ville", "op": "in", "value": []}], "x", [{"column": "ville", "op": "eq", "value": True}], [{"column": "ville", "op": "eq", "value": "a"}] * 6):
            with self.assertRaises(ChartError, msg=str(bad)):
                n(bad)

    def test_validate_new_keys(self):
        ok = charts.validate_spec({"kind": "boxplot", "y": "v", "filters": [{"column": "a", "op": "eq", "value": "x"}], "metrics": [{"fn": "raw", "column": "v"}], "size": "s", "evil": 1})
        self.assertNotIn("evil", ok)
        for bad in ({"kind": "boxplot"}, {"kind": "heatmap", "x": "a"}, {"kind": "bar", "x": "a", "filters": [{"column": "a", "op": "zz"}]}, {"kind": "bar", "x": "a", "filters": [{"column": "a", "op": "eq", "extra": 1}]}, {"kind": "bar", "x": "a", "metrics": "x"}, {"kind": "bar", "x": "a", "metrics": [{"fn": "evil"}]}):
            with self.assertRaises(ChartError, msg=str(bad)):
                charts.validate_spec(bad)

    def test_scatter_and_histogram(self):
        df = frame()
        s = charts.chart_data(df, {"kind": "scatter", "x": "surface", "y": "prix"})
        self.assertGreater(s["correlation"], 0.99)
        big = pd.DataFrame({"a": range(2000), "b": range(2000)})
        self.assertEqual(len(charts.chart_data(big, {"kind": "scatter", "x": "a", "y": "b"})["points"]), charts.MAX_POINTS)
        h = charts.chart_data(df, {"kind": "histogram", "x": "prix", "bins": 5})
        self.assertEqual((len(h["bins"]), sum(b["count"] for b in h["bins"])), (5, len(df)))

    def test_refusals(self):
        df = frame()
        bad = [
            {"kind": "pie"},
            {"kind": "nope", "x": "a"},
            {"kind": "bar", "x": "zz"},
            {"kind": "bar", "x": "ville", "metric": {"fn": "mean", "column": "ville"}},
            {"kind": "bar", "x": "ville", "metric": {"fn": "evil"}},
            {"kind": "bar", "x": "ville", "limit": 0},
            {"kind": "scatter", "x": "surface", "y": "ville"},
            {"kind": "histogram", "x": "prix", "bins": 1},
            {"kind": "histogram", "x": "ville"},
            "x",
        ]
        for spec in bad:
            with self.assertRaises(ChartError, msg=str(spec)):
                charts.chart_data(df, spec)
        with self.assertRaises(ChartError):
            charts.chart_data(df.iloc[0:0], {"kind": "bar", "x": "ville"})

    def test_validate_spec_drops_unknown_keys(self):
        spec = charts.validate_spec({"kind": "bar", "x": "a", "evil": "<script>", "metric": {"fn": "count"}})
        self.assertNotIn("evil", spec)
        for bad in ({"kind": "bar"}, {"kind": "scatter", "x": "a"}, {"kind": "bar", "x": "a", "metric": {"fn": "count", "zzz": 1}}, {"kind": "bar", "x": 5}):
            with self.assertRaises(ChartError):
                charts.validate_spec(bad)

    def test_suggestions_are_relevant_and_computable(self):
        df = frame()
        sug = charts.suggest(df, profiling.profile_dataframe(df))
        kinds = [s["kind"] for s in sug]
        self.assertIn("bar", kinds)
        self.assertIn("scatter", kinds)
        self.assertIn("histogram", kinds)
        self.assertIn("line", kinds)
        for s in sug:
            charts.chart_data(df, {k: v for k, v in s.items() if k != "why"})


CSV = "ville,surface,prix\n" + "\n".join(f"{v},{s},{s * 1000}" for v, s in [("Douala", 30), ("Douala", 50), ("Yaoundé", 40), ("Yaoundé", 80), ("Bafoussam", 60), ("Bafoussam", 25)]) + "\n"


class ChartApiTests(DataTestCase):
    def setUp(self):
        super().setUp()
        self.d = self.upload(csv_file(CSV, name="v.csv")).json()
        self.base = f"/api/datasets/{self.d['id']}/charts/"
        self.spec = {"kind": "bar", "x": "ville", "metric": {"fn": "mean", "column": "prix"}}

    def post(self, url, data, client=None, method="post"):
        return self.call(method, url, data, client=client, format="json")

    def test_preview_save_list_get_and_delete(self):
        pv = self.post(self.base + "preview/", {"spec": self.spec})
        self.assertEqual(pv.status_code, 200, pv.content)
        self.assertEqual(self.client_.get(self.base).json(), [])
        r = self.post(self.base, {"title": "Prix moyen par ville", "spec": self.spec})
        self.assertEqual(r.status_code, 201, r.content)
        cid = r.json()["id"]
        self.assertEqual(len(self.client_.get(self.base).json()), 1)
        got = self.client_.get(f"/api/charts/{cid}/").json()
        self.assertEqual(got["data"]["kind"], "bar")
        self.assertEqual(self.post(f"/api/charts/{cid}/", {"title": "Autre"}, method="patch").json()["title"], "Autre")
        self.assertEqual(self.call("delete", f"/api/charts/{cid}/").status_code, 204)
        self.assertEqual(self.client_.get(self.base).json(), [])

    def test_bad_spec_is_refused_with_a_code(self):
        r = self.post(self.base, {"title": "x", "spec": {"kind": "bar", "x": "nope"}})
        self.assertEqual((r.status_code, r.json()["errors"]["chart"][0]["code"], r.json()["column"]), (400, "unknown_column", "nope"))
        self.assertEqual(self.post(self.base, {"title": "", "spec": self.spec}).status_code, 400)

    def test_chart_becomes_an_error_card_when_its_column_disappears(self):
        cid = self.post(self.base, {"title": "t", "spec": self.spec}).json()["id"]
        self.post(f"/api/datasets/{self.d['id']}/clean/steps/", {"op": "drop_columns", "params": {"columns": ["prix"]}})
        got = self.client_.get(f"/api/charts/{cid}/").json()
        self.assertEqual(got["error"]["code"], "unknown_column")

    def test_suggestions(self):
        r = self.client_.get(self.base + "suggestions/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json() and all("data" in s and "spec" in s for s in r.json()))

    def test_other_users_get_404(self):
        cid = self.post(self.base, {"title": "t", "spec": self.spec}).json()["id"]
        other = make_client(self.other)
        self.assertEqual(self.post(self.base + "preview/", {"spec": self.spec}, client=other).status_code, 404)
        self.assertEqual(other.get(f"/api/charts/{cid}/").status_code, 404)
        self.assertEqual(self.call("delete", f"/api/charts/{cid}/", client=other).status_code, 404)

    def test_limit_per_dataset(self):
        from django.test import override_settings

        with override_settings(MAX_CHARTS_PER_DATASET=1):
            self.assertEqual(self.post(self.base, {"title": "a", "spec": self.spec}).status_code, 201)
            self.assertEqual(self.post(self.base, {"title": "b", "spec": self.spec}).status_code, 403)


class DashboardApiTests(DataTestCase):
    def setUp(self):
        super().setUp()
        self.d = self.upload(csv_file(CSV, name="v.csv")).json()
        spec = {"kind": "histogram", "x": "prix", "bins": 4}
        self.c1 = self.call("post", f"/api/datasets/{self.d['id']}/charts/", {"title": "H", "spec": spec}, format="json").json()["id"]
        self.c2 = self.call("post", f"/api/datasets/{self.d['id']}/charts/", {"title": "B", "spec": {"kind": "bar", "x": "ville"}}, format="json").json()["id"]
        self.base = f"/api/projects/{self.project.id}/dashboards/"

    def post(self, url, data, client=None, method="post"):
        return self.call(method, url, data, client=client, format="json")

    def test_create_read_reorder_and_delete(self):
        r = self.post(self.base, {"name": "Marché", "chart_ids": [self.c1, self.c2]})
        self.assertEqual(r.status_code, 201, r.content)
        did = r.json()["id"]
        got = self.client_.get(f"/api/dashboards/{did}/").json()
        self.assertEqual([c["id"] for c in got["charts"]], [self.c1, self.c2])
        self.assertTrue(all("data" in c for c in got["charts"]))
        self.post(f"/api/dashboards/{did}/", {"chart_ids": [self.c2, self.c1]}, method="patch")
        self.assertEqual([c["id"] for c in self.client_.get(f"/api/dashboards/{did}/").json()["charts"]], [self.c2, self.c1])
        self.assertEqual(len(self.client_.get(self.base).json()), 1)
        self.assertEqual(self.call("delete", f"/api/dashboards/{did}/").status_code, 204)

    def test_refuses_foreign_duplicate_or_bad_ids(self):
        for ids in ([99999], [self.c1, self.c1], ["x"], [True], "nope"):
            self.assertEqual(self.post(self.base, {"name": "n", "chart_ids": ids}).status_code, 400, ids)
        self.assertEqual(self.post(self.base, {"name": "", "chart_ids": []}).status_code, 400)

    def test_deleting_a_chart_removes_it_from_dashboards(self):
        did = self.post(self.base, {"name": "n", "chart_ids": [self.c1, self.c2]}).json()["id"]
        self.call("delete", f"/api/charts/{self.c1}/")
        self.assertEqual(self.client_.get(f"/api/dashboards/{did}/").json()["chart_ids"], [self.c2])

    def test_privacy(self):
        did = self.post(self.base, {"name": "n", "chart_ids": [self.c1]}).json()["id"]
        other = make_client(self.other)
        self.assertEqual(other.get(f"/api/dashboards/{did}/").status_code, 404)
        self.assertEqual(self.post(self.base, {"name": "n"}, client=other).status_code, 404)
