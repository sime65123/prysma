import io
import os
import shutil
import tempfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from openpyxl import Workbook
from rest_framework.test import APIClient

from accounts.models import User

from .models import Dataset, Project, private_storage

PASSWORD = "Tr0ubador-Quartz-91"

CSV = (
    "id,montant,pays,date,actif\n"
    + "".join(f"{i},{10 + i}.5,{'Cameroun' if i % 2 else 'cameroun '},2024-01-{i:02d},{'oui' if i % 2 else 'non'}\n" for i in range(1, 25))
    + "25,,Cameroun,2024-01-25,oui\n"
    + "25,,Cameroun,2024-01-25,oui\n"  # doublon exact
)


def csv_file(text=CSV, name="ventes.csv", encoding="utf-8"):
    return SimpleUploadedFile(name, text.encode(encoding), content_type="text/csv")


def xlsx_file(sheets: dict[str, list[list]], name="classeur.xlsx"):
    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="application/vnd.ms-excel")


def make_client(user: User) -> APIClient:
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf/")
    client.post("/api/auth/login/", {"email": user.email, "password": PASSWORD}, format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    return client


class DataTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.tmp = tempfile.mkdtemp()
        for key in ("base_location", "location"):
            private_storage.__dict__.pop(key, None)
        self._old_location = private_storage._location
        private_storage._location = self.tmp
        self.addCleanup(self._restore_storage)
        self.user = User.objects.create_user("ada@example.com", PASSWORD)
        self.other = User.objects.create_user("bob@example.com", PASSWORD)
        self.client_ = make_client(self.user)
        self.project = Project.objects.create(owner=self.user, name="Immobilier")

    def _restore_storage(self):
        for key in ("base_location", "location"):
            private_storage.__dict__.pop(key, None)
        private_storage._location = self._old_location
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, method, url, data=None, client=None, **kw):
        client = client or self.client_
        token = client.cookies["csrftoken"].value
        return getattr(client, method)(url, data, HTTP_X_CSRFTOKEN=token, **kw)

    def upload(self, file, project=None, client=None, **extra):
        pid = (project or self.project).id
        return self.call("post", f"/api/projects/{pid}/datasets/", {"file": file, **extra}, client=client, format="multipart")

    def codes(self, response, field="file"):
        return [e["code"] for e in response.json()["errors"][field]]


class ProjectTests(DataTestCase):
    def test_login_required(self):
        self.assertEqual(APIClient().get("/api/projects/").status_code, 401)
        self.assertEqual(APIClient().get(f"/api/projects/{self.project.id}/").status_code, 401)

    def test_create_list_update_delete(self):
        r = self.call("post", "/api/projects/", {"name": "  Ventes 2026  ", "description": "Test"}, format="json")
        self.assertEqual(r.status_code, 201)
        pid = r.json()["id"]
        self.assertEqual(r.json()["name"], "Ventes 2026")
        self.assertEqual({p["name"] for p in self.client_.get("/api/projects/").json()}, {"Immobilier", "Ventes 2026"})
        self.assertEqual(self.call("patch", f"/api/projects/{pid}/", {"name": "Ventes"}, format="json").json()["name"], "Ventes")
        self.assertEqual(self.call("delete", f"/api/projects/{pid}/").status_code, 204)
        self.assertFalse(Project.objects.filter(pk=pid).exists())

    def test_name_is_required(self):
        r = self.call("post", "/api/projects/", {"name": "   "}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.codes(r, "name"), ["required"])

    def test_users_only_see_their_own_projects(self):
        bob = make_client(self.other)
        self.assertEqual(bob.get("/api/projects/").json(), [])
        self.assertEqual(bob.get(f"/api/projects/{self.project.id}/").status_code, 404)
        self.assertEqual(self.call("patch", f"/api/projects/{self.project.id}/", {"name": "x"}, client=bob, format="json").status_code, 404)
        self.assertEqual(self.call("delete", f"/api/projects/{self.project.id}/", client=bob).status_code, 404)
        self.assertTrue(Project.objects.filter(pk=self.project.id).exists())

    @override_settings(MAX_PROJECTS_PER_USER=1)
    def test_project_limit(self):
        r = self.call("post", "/api/projects/", {"name": "Deux"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_writes_need_csrf_token(self):
        self.assertEqual(self.client_.post("/api/projects/", {"name": "x"}, format="json").status_code, 403)


class UploadCsvTests(DataTestCase):
    def test_upload_profiles_the_file(self):
        r = self.upload(csv_file())
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual((body["n_rows"], body["n_cols"], body["fmt"], body["name"]), (26, 5, "csv", "ventes"))
        p = body["profile"]
        self.assertEqual(p["duplicate_rows"], 1)
        self.assertEqual(p["missing_cells"], 2)
        cols = {c["name"]: c for c in p["columns"]}
        self.assertEqual({k: c["kind"] for k, c in cols.items()}, {"id": "numeric", "montant": "numeric", "pays": "categorical", "date": "datetime", "actif": "boolean"})
        self.assertEqual(cols["montant"]["missing"], 2)
        self.assertIn("inconsistent_spelling", cols["pays"]["warnings"])
        self.assertIn("extra_spaces", cols["pays"]["warnings"])
        self.assertEqual(sum(t["count"] for t in cols["pays"]["top"]), 26)
        self.assertEqual(sum(cols["montant"]["stats"]["histogram"]["counts"]), 24)

    def test_semicolon_and_latin1_are_detected(self):
        text = "nom;ville;prix\nÉlodie;Yaoundé;12,5\nJoël;Garoua;14,0\nZoé;Douala;9,5\n"
        r = self.upload(csv_file(text, encoding="cp1252"))
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(body["options"], {"encoding": "cp1252", "delimiter": ";"})
        cols = {c["name"]: c for c in body["profile"]["columns"]}
        self.assertEqual(cols["prix"]["kind"], "numeric")  # « 12,5 » lu comme nombre décimal
        self.assertEqual(self.client_.get(f"/api/datasets/{body['id']}/preview/").json()["rows"][0][:2], ["Élodie", "Yaoundé"])

    def test_columns_are_cleaned(self):
        r = self.upload(csv_file("a,a, ,b\n1,2,3,4\n5,6,7,8\n"))
        self.assertEqual([c["name"] for c in r.json()["profile"]["columns"]], ["a", "a.1", "column_3", "b"])

    def test_all_empty_rows_are_ignored(self):
        r = self.upload(csv_file("a,b\n1,2\n,\n3,4\n"))
        self.assertEqual(r.json()["n_rows"], 2)

    def test_stored_under_identifiers_not_the_user_filename(self):
        r = self.upload(csv_file(name="../../evil.csv"))
        self.assertEqual(r.status_code, 201)
        d = Dataset.objects.get()
        self.assertEqual(d.original_name, "evil.csv")
        self.assertTrue(d.file.name.startswith(f"{self.user.id}/{d.id}"))
        self.assertTrue(os.path.realpath(d.file.path).startswith(os.path.realpath(self.tmp)))
        self.assertNotIn("evil", d.file.name)

    def test_name_can_be_chosen(self):
        self.assertEqual(self.upload(csv_file(), name="  Mon jeu  ").json()["name"], "Mon jeu")


class UploadRefusalTests(DataTestCase):
    def refused(self, file, code, status=400, **extra):
        r = self.upload(file, **extra)
        self.assertEqual(r.status_code, status, r.content)
        self.assertEqual(self.codes(r), [code])
        self.assertFalse(Dataset.objects.exists())
        self.assertEqual(os.listdir(self.tmp) and [f for _, _, fs in os.walk(self.tmp) for f in fs], [])  # aucun fichier orphelin

    def test_missing_file(self):
        r = self.call("post", f"/api/projects/{self.project.id}/datasets/", {}, format="multipart")
        self.assertEqual(self.codes(r), ["required"])

    def test_unsupported_extension(self):
        self.refused(SimpleUploadedFile("script.exe", b"MZ"), "unsupported_format")
        self.refused(SimpleUploadedFile("old.xls", b"x"), "unsupported_format")

    def test_empty_file(self):
        self.refused(SimpleUploadedFile("vide.csv", b""), "empty_file")
        self.refused(csv_file("   \n \n"), "empty_file")

    @override_settings(MAX_UPLOAD_MB=1)
    def test_too_large(self):
        self.refused(csv_file("a\n" + "1\n" * (1024 * 1024)), "file_too_large", status=413)

    @override_settings(MAX_DATASET_ROWS=5)
    def test_too_many_rows(self):
        self.refused(csv_file("a\n" + "1\n" * 6), "too_many_rows")
        self.assertEqual(self.upload(csv_file("a\n" + "1\n" * 5)).status_code, 201)

    @override_settings(MAX_DATASET_COLUMNS=3)
    def test_too_many_columns(self):
        self.refused(csv_file("a,b,c,d\n1,2,3,4\n"), "too_many_columns")

    def test_fake_excel_is_refused(self):
        self.refused(SimpleUploadedFile("faux.xlsx", b"ceci n'est pas un classeur"), "invalid_file")

    def test_binary_content_in_csv_is_refused(self):
        self.refused(SimpleUploadedFile("bin.csv", b"a,b\n\x00\x01\x02,\x00\n"), "invalid_file")

    def test_ragged_csv_is_refused_instead_of_silently_dropping_rows(self):
        self.refused(csv_file("a,b\n1,2\n3,4,5,6\n7,8\n"), "malformed_file")

    @override_settings(MAX_DATASETS_PER_PROJECT=1)
    def test_dataset_limit_per_project(self):
        self.assertEqual(self.upload(csv_file()).status_code, 201)
        r = self.upload(csv_file())
        self.assertEqual(r.status_code, 403)

    @override_settings(USER_STORAGE_QUOTA_MB=0)
    def test_storage_quota(self):
        self.assertEqual(self.upload(csv_file()).status_code, 403)

    def test_cannot_upload_into_someone_elses_project(self):
        bob = make_client(self.other)
        self.assertEqual(self.upload(csv_file(), client=bob).status_code, 404)

    def test_upload_requires_csrf_token(self):
        r = self.client_.post(f"/api/projects/{self.project.id}/datasets/", {"file": csv_file()}, format="multipart")
        self.assertEqual(r.status_code, 403)

    def test_uploads_are_rate_limited(self):
        with override_settings(REST_FRAMEWORK={**__import__("django.conf").conf.settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"auth": "10/min", "upload": "2/hour"}}):
            from rest_framework.throttling import ScopedRateThrottle

            ScopedRateThrottle.THROTTLE_RATES = {"auth": "10/min", "upload": "2/hour"}
            try:
                statuses = [self.upload(csv_file()).status_code for _ in range(3)]
            finally:
                ScopedRateThrottle.THROTTLE_RATES = __import__("django.conf").conf.settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        self.assertEqual(statuses, [201, 201, 429])


class ExcelTests(DataTestCase):
    SHEETS = {
        "Ventes": [["produit", "quantité", "date"], ["stylo", 10, "2024-03-01"], ["cahier", 4, "2024-03-02"], ["règle", 7, "2024-03-03"]],
        "Clients": [["nom", "ville"], ["Amina", "Douala"], ["Paul", "Yaoundé"]],
    }

    def test_first_sheet_by_default_then_switch(self):
        r = self.upload(xlsx_file(self.SHEETS))
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual((body["sheets"], body["options"]["sheet"], body["n_rows"], body["n_cols"]), (["Ventes", "Clients"], "Ventes", 3, 3))
        r2 = self.call("patch", f"/api/datasets/{body['id']}/", {"sheet": "Clients"}, format="json")
        self.assertEqual(r2.status_code, 200, r2.content)
        self.assertEqual((r2.json()["n_rows"], [c["name"] for c in r2.json()["profile"]["columns"]]), (2, ["nom", "ville"]))

    def test_unknown_sheet_falls_back_to_first(self):
        body = self.upload(xlsx_file(self.SHEETS)).json()
        r = self.call("patch", f"/api/datasets/{body['id']}/", {"sheet": "../../etc"}, format="json")
        self.assertEqual(r.json()["options"]["sheet"], "Ventes")

    def test_dates_and_numbers_from_excel(self):
        cols = {c["name"]: c for c in self.upload(xlsx_file(self.SHEETS)).json()["profile"]["columns"]}
        self.assertEqual(cols["quantité"]["kind"], "numeric")
        self.assertEqual(cols["date"]["kind"], "datetime")


class DatasetDetailTests(DataTestCase):
    def setUp(self):
        super().setUp()
        self.body = self.upload(csv_file()).json()
        self.url = f"/api/datasets/{self.body['id']}/"

    def test_detail_and_listing(self):
        self.assertEqual(self.client_.get(self.url).json()["profile"]["n_rows"], 26)
        listing = self.client_.get(f"/api/projects/{self.project.id}/datasets/").json()
        self.assertEqual(len(listing), 1)
        self.assertNotIn("profile", listing[0])  # la liste reste légère
        self.assertEqual((listing[0]["issues"], listing[0]["completeness_pct"]), (self.body["profile"]["issues"], self.body["profile"]["completeness_pct"]))
        self.assertEqual(self.client_.get(f"/api/projects/{self.project.id}/").json()["dataset_count"], 1)

    def test_rename(self):
        self.assertEqual(self.call("patch", self.url, {"name": "Ventes nettoyées"}, format="json").json()["name"], "Ventes nettoyées")

    def test_reparse_with_other_delimiter(self):
        r = self.call("patch", self.url, {"delimiter": ";"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["n_cols"], 1)  # tout dans une seule colonne : le séparateur choisi n'existe pas
        bad = self.call("patch", self.url, {"delimiter": "x"}, format="json")  # valeur non autorisée : ignorée, détection automatique
        self.assertEqual(bad.json()["n_cols"], 5)

    def test_preview_pagination_and_empty_values(self):
        first = self.client_.get(self.url + "preview/?limit=10").json()
        self.assertEqual((first["columns"], len(first["rows"]), first["total"]), (["id", "montant", "pays", "date", "actif"], 10, 26))
        last = self.client_.get(self.url + "preview/?offset=24&limit=10").json()
        self.assertEqual(len(last["rows"]), 2)
        self.assertIsNone(last["rows"][0][1])  # valeur manquante -> null, jamais NaN
        self.assertEqual(self.client_.get(self.url + "preview/?limit=100000").status_code, 200)
        self.assertEqual(self.client_.get(self.url + "preview/?offset=abc").status_code, 400)

    def test_other_users_cannot_read_or_change_it(self):
        bob = make_client(self.other)
        self.assertEqual(bob.get(self.url).status_code, 404)
        self.assertEqual(bob.get(self.url + "preview/").status_code, 404)
        self.assertEqual(self.call("patch", self.url, {"name": "x"}, client=bob, format="json").status_code, 404)
        self.assertEqual(self.call("delete", self.url, client=bob).status_code, 404)
        self.assertEqual(Dataset.objects.count(), 1)

    def test_bad_identifier_is_404(self):
        self.assertEqual(self.client_.get("/api/datasets/pas-un-uuid/").status_code, 404)

    def test_delete_removes_the_file(self):
        path = Dataset.objects.get().file.path
        self.assertTrue(os.path.exists(path))
        self.assertEqual(self.call("delete", self.url).status_code, 204)
        self.assertFalse(os.path.exists(path))
        self.assertFalse(Dataset.objects.exists())

    def test_deleting_a_project_removes_its_files(self):
        path = Dataset.objects.get().file.path
        self.assertEqual(self.call("delete", f"/api/projects/{self.project.id}/").status_code, 204)
        self.assertFalse(os.path.exists(path))

    def test_missing_file_on_disk_gives_410_for_preview(self):
        os.remove(Dataset.objects.get().file.path)
        self.assertEqual(self.client_.get(self.url + "preview/").status_code, 410)
