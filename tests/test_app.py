import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SECRET_KEY", "test-secret-key")

from fastapi.testclient import TestClient

import app.db as db_module
import app.main as main_module


class AppSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_path = Path(self.temp_dir.name)
        self.db_path = self.base_path / "test_users.db"
        self.uploads_path = self.base_path / "uploads"

        db_module.DB_PATH = self.db_path
        main_module.UPLOADS_DIR = self.uploads_path

        self.client = TestClient(main_module.app)
        self.client.__enter__()
        self._run_smoke_flow()

    def tearDown(self):
        if hasattr(self, "client"):
            self.client.__exit__(None, None, None)
        self.temp_dir.cleanup()

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def _run_smoke_flow(self):
        register_response = self.client.post(
            "/register",
            json={"username": "alice", "password": "secret123"},
        )
        self.assertEqual(register_response.status_code, 201)
        self.assertEqual(register_response.json()["username"], "alice")

        login_response = self.client.post(
            "/login",
            json={"username": "alice", "password": "secret123"},
        )
        self.assertEqual(login_response.status_code, 200)
        token = login_response.json()["access_token"]
        headers = self._auth_headers(token)

        me_response = self.client.get("/me", headers=headers)
        self.assertEqual(me_response.status_code, 200)
        self.assertEqual(me_response.json()["username"], "alice")

        upload_response = self.client.post(
            "/upload-excel",
            headers=headers,
            files={
                "file": (
                    "report.xlsx",
                    b"fake-excel-content",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        self.assertEqual(upload_response.status_code, 200)
        upload_payload = upload_response.json()
        self.assertEqual(upload_payload["upload_index"], 1)
        self.assertEqual(upload_payload["filename"], "1.xlsx")
        self.assertEqual(upload_payload["original_filename"], "report.xlsx")

        files_db_response = self.client.get("/my-files-db", headers=headers)
        self.assertEqual(files_db_response.status_code, 200)
        files_db_payload = files_db_response.json()["files"]
        self.assertEqual(len(files_db_payload), 1)
        self.assertEqual(files_db_payload[0]["filename"], "1.xlsx")
        self.assertEqual(files_db_payload[0]["original_filename"], "report.xlsx")

        rename_response = self.client.put(
            "/rename-excel/1.xlsx",
            headers=headers,
            json={"new_filename": "renamed.xlsx"},
        )
        self.assertEqual(rename_response.status_code, 200)
        rename_payload = rename_response.json()
        self.assertEqual(rename_payload["new_filename"], "renamed.xlsx")
        self.assertEqual(rename_payload["original_filename"], "report.xlsx")

        files_after_rename_response = self.client.get("/my-files-db", headers=headers)
        self.assertEqual(files_after_rename_response.status_code, 200)
        files_after_rename = files_after_rename_response.json()["files"]
        self.assertEqual(files_after_rename[0]["filename"], "renamed.xlsx")
        self.assertEqual(files_after_rename[0]["original_filename"], "report.xlsx")

        download_response = self.client.get("/download-excel/renamed.xlsx", headers=headers)
        self.assertEqual(download_response.status_code, 200)
        self.assertEqual(download_response.content, b"fake-excel-content")

        delete_response = self.client.delete("/delete-excel/renamed.xlsx", headers=headers)
        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(delete_response.json()["filename"], "renamed.xlsx")

        files_after_delete_response = self.client.get("/my-files-db", headers=headers)
        self.assertEqual(files_after_delete_response.status_code, 200)
        self.assertEqual(files_after_delete_response.json()["files"], [])

        user_dirs = list(self.uploads_path.iterdir())
        self.assertEqual(len(user_dirs), 1)
        self.assertEqual(list(user_dirs[0].iterdir()), [])

    def test_smoke_flow(self):
        self.assertTrue(self.db_path.exists())


if __name__ == "__main__":
    unittest.main()
