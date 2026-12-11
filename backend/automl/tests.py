import numpy as np
import pandas as pd
from django.test import SimpleTestCase, override_settings

from datasets.tests import DataTestCase, csv_file, make_client

from . import engine
from .engine import MlError
from .models import MlModel


def houses(n=240, seed=0):
    rng = np.random.default_rng(seed)
    s = rng.integers(20, 200, n)
    v = rng.choice(["Douala", "Yaoundé", "Bafoussam"], n)
    k = {"Douala": 1.2, "Yaoundé": 1.4, "Bafoussam": 0.9}
    return pd.DataFrame({"id": range(n), "ville": v, "surface": s, "meuble": rng.choice(["oui", "non"], n), "prix": [a * k[b] * 200000 + rng.normal(0, 400000) for a, b in zip(s, v)]})


class EngineTests(SimpleTestCase):
    def test_task_detection(self):
        self.assertEqual(engine.task_of(pd.Series([1.5, 2.7, 9.1, 3.3] * 20)), "regression")
        self.assertEqual(engine.task_of(pd.Series(["a", "b"] * 20)), "classification")
        self.assertEqual(engine.task_of(pd.Series([0, 1] * 20)), "classification")
        self.assertEqual(engine.task_of(pd.Series([1, 2, 3] * 40)), "classification")
        self.assertEqual(engine.task_of(pd.Series(range(500))), "regression")

    def test_plan_excludes_identifiers_and_junk(self):
        df = houses().assign(vide=np.nan, constante=1, texte=[f"texte unique {i}" for i in range(240)])
        p = engine.plan(df, "prix")
        self.assertEqual(p["task"], "regression")
        reasons = {e["name"]: e["reason"] for e in p["excluded"]}
        self.assertEqual(reasons, {"id": "identifier", "vide": "mostly_empty", "constante": "constant", "texte": "free_text"})
        self.assertEqual(sorted(p["features"]), ["meuble", "surface", "ville"])
        self.assertEqual(engine.plan(df, "prix", ["surface"])["features"], ["surface"])

    def test_plan_refusals(self):
        df = houses()
        for target, code in [("nope", "unknown_column")]:
            with self.assertRaises(MlError) as c:
                engine.plan(df, target)
            self.assertEqual(c.exception.code, code)
        with self.assertRaises(MlError) as c:
            engine.plan(df.head(10), "prix")
        self.assertEqual(c.exception.code, "not_enough_rows")
        with self.assertRaises(MlError) as c:
            engine.plan(df.assign(k=1), "k")
        self.assertEqual(c.exception.code, "constant_target")
        with self.assertRaises(MlError) as c:
            engine.plan(df.assign(c=[f"c{i}" for i in range(240)]), "c")
        self.assertEqual(c.exception.code, "too_many_classes")
        with self.assertRaises(MlError) as c:
            engine.plan(df[["prix"]].assign(t=1.0), "prix")
        self.assertEqual(c.exception.code, "no_features")

    def test_regression_is_better_than_the_average_and_predicts(self):
        bundle, r = engine.train(houses(), "prix")
        self.assertEqual((r["task"], r["verdict"]), ("regression", "good"))
        self.assertLess(r["metrics"]["mae"], r["metrics"]["baseline_mae"] / 3)
        self.assertEqual(r["importance"][0]["name"], "surface")
        self.assertEqual(sum(1 for m in r["models"] if m.get("best")), 1)
        p = engine.predict(bundle, [{"ville": "Douala", "surface": 100, "meuble": "oui"}, {"surface": 50}])
        self.assertAlmostEqual(p[0]["prediction"], 100 * 1.2 * 200000, delta=4_000_000)
        self.assertEqual(len(p), 2)  # colonnes absentes complétées

    def test_classification(self):
        df = houses().drop(columns=["id"])
        df["gamme"] = np.where(df["prix"] > df["prix"].median(), "haut", "bas")
        bundle, r = engine.train(df.drop(columns=["prix"]), "gamme")
        self.assertEqual(r["task"], "classification")
        self.assertGreater(r["metrics"]["accuracy"], r["metrics"]["baseline_accuracy"])
        self.assertEqual(len(r["confusion"]["matrix"]), 2)
        out = engine.predict(bundle, [{"ville": "Yaoundé", "surface": 190, "meuble": "non"}])[0]
        self.assertEqual(out["prediction"], "haut")
        self.assertAlmostEqual(sum(p["p"] for p in out["probabilities"]), 1.0, places=1)

    def test_leak_is_flagged(self):
        df = houses().drop(columns=["id"])
        df["prix_copie"] = df["prix"] * 2
        _, r = engine.train(df, "prix")
        self.assertIn("suspicious_feature", r["alerts"])

    def test_dates_are_usable_and_missing_target_rows_dropped(self):
        df = houses().drop(columns=["id"]).assign(date=pd.date_range("2024-01-01", periods=240, freq="D"))
        df.loc[:9, "prix"] = np.nan
        bundle, r = engine.train(df, "prix")
        self.assertEqual(r["rows_used"], 230)
        self.assertIn("target_missing", r["alerts"])
        engine.predict(bundle, [{"date": "2024-05-01", "surface": 80, "ville": "Douala"}])


CSV = "ville,surface,prix\n" + "\n".join(f"{v},{s},{s * (1200 if v == 'Douala' else 900)}" for i in range(40) for v, s in [("Douala", 20 + i * 3), ("Yaoundé", 25 + i * 2)]) + "\n"


@override_settings(AUTOML_SYNC=True)
class MlApiTests(DataTestCase):
    def setUp(self):
        super().setUp()
        self.d = self.upload(csv_file(CSV, name="m.csv")).json()
        self.base = f"/api/datasets/{self.d['id']}/"

    def post(self, url, data, client=None, **kw):
        return self.call("post", url, data, client=client, format="json", **kw)

    def train(self, target="prix"):
        return self.post(self.base + "models/", {"target": target})

    def test_plan_train_get_predict_delete(self):
        pl = self.post(self.base + "ml/plan/", {"target": "prix"})
        self.assertEqual((pl.status_code, pl.json()["task"]), (200, "regression"))
        r = self.train()
        self.assertEqual(r.status_code, 202, r.content)
        mid = r.json()["id"]
        got = self.client_.get(f"/api/models/{mid}/").json()
        self.assertEqual((got["status"], got["verdict"]), ("done", "good"))
        self.assertTrue(got["importance"] and got["features"])
        self.assertEqual(len(self.client_.get(self.base + "models/").json()), 1)
        p = self.post(f"/api/models/{mid}/predict/", {"rows": [{"ville": "Douala", "surface": 100}]})
        self.assertEqual(p.status_code, 200, p.content)
        self.assertAlmostEqual(p.json()["predictions"][0]["prediction"], 120000, delta=15000)
        self.assertEqual(self.call("patch", f"/api/models/{mid}/", {"name": "Mon modèle"}, format="json").json()["name"], "Mon modèle")
        self.assertEqual(self.call("delete", f"/api/models/{mid}/").status_code, 204)
        self.assertEqual(self.client_.get(f"/api/models/{mid}/").status_code, 404)

    def test_predict_file_returns_csv_with_a_prediction_column(self):
        mid = self.train().json()["id"]
        r = self.call("post", f"/api/models/{mid}/predict/file/", {"file": csv_file("ville,surface\nDouala,100\nYaoundé,50\n", name="n.csv")}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        lines = r.content.decode("utf-8-sig").strip().splitlines()
        self.assertEqual(lines[0], "ville,surface,prediction_prix")
        self.assertEqual(len(lines), 3)
        bad = self.call("post", f"/api/models/{mid}/predict/file/", {"file": csv_file("a,b\n1,2\n", name="n.csv")}, format="multipart")
        self.assertEqual(bad.status_code, 400)

    def test_bad_requests(self):
        self.assertEqual(self.train("nope").json()["errors"]["model"][0]["code"], "unknown_column")
        self.assertEqual(self.post(self.base + "models/", {"target": 3}).status_code, 400)
        mid = self.train().json()["id"]
        for rows in ([], "x", [{"a": [1]}], [{"a": True}], [1], [{}] * 201):
            self.assertEqual(self.post(f"/api/models/{mid}/predict/", {"rows": rows}).status_code, 400, rows)

    def test_not_ready_in_progress_and_limits(self):
        m = MlModel.objects.create(dataset_id=self.d["id"], name="x", target="prix", status="running")
        self.assertEqual(self.post(f"/api/models/{m.id}/predict/", {"rows": [{"a": 1}]}).status_code, 409)
        self.assertEqual(self.train().status_code, 409)  # un entraînement est déjà en cours
        MlModel.objects.all().delete()
        with override_settings(MAX_MODELS_PER_DATASET=1):
            self.assertEqual(self.train().status_code, 202)
            MlModel.objects.update(status="done")
            self.assertEqual(self.train().status_code, 403)

    def test_privacy(self):
        mid = self.train().json()["id"]
        other = make_client(self.other)
        self.assertEqual(other.get(f"/api/models/{mid}/").status_code, 404)
        self.assertEqual(self.post(f"/api/models/{mid}/predict/", {"rows": [{"a": 1}]}, client=other).status_code, 404)
        self.assertEqual(self.post(self.base + "models/", {"target": "prix"}, client=other).status_code, 404)

    def test_a_stuck_training_is_marked_interrupted(self):
        from datetime import timedelta

        from django.utils import timezone

        m = MlModel.objects.create(dataset_id=self.d["id"], name="x", target="prix", status="running", started_at=timezone.now() - timedelta(minutes=30))
        got = self.client_.get(f"/api/models/{m.id}/").json()
        self.assertEqual((got["status"], got["error"]["code"]), ("failed", "interrupted"))
