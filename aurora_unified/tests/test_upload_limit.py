"""Upload body caps (Guard): the BIM-sized cap applies only to multipart POST /v1/files; JSON/base64 bodies keep 12 MB."""
import unittest
import p2_env  # noqa: F401
import app, config


class UploadLimit(unittest.TestCase):
    def test_bim_cap_only_for_multipart_files(self):
        self.assertEqual(app.upload_limit("/v1/files", "multipart/form-data; boundary=x"), config.MAX_UPLOAD)
        self.assertEqual(app.upload_limit("/v1/files", "MULTIPART/FORM-DATA; boundary=x"), config.MAX_UPLOAD)

    def test_json_and_other_upload_paths_keep_pre_bim_cap(self):
        self.assertEqual(config.MAX_UPLOAD_OTHER, 12 * 1024 * 1024)
        for p in ("/v1/documents/analyze", "/v1/images/analyze", "/v1/aurora/run", "/v1/tasks"):
            for ct in ("application/json", "multipart/form-data; boundary=x", ""):
                self.assertEqual(app.upload_limit(p, ct), config.MAX_UPLOAD_OTHER, (p, ct))
        self.assertEqual(app.upload_limit("/v1/files", "application/json"), config.MAX_UPLOAD_OTHER)
        self.assertLess(app.upload_limit("/v1/files", "application/json"), 13 * 1024 * 1024)   # phase2_test: 13 MB JSON -> 413

    def test_everything_else_keeps_max_body(self):
        self.assertEqual(app.upload_limit("/v1/chat/completions", "application/json"), config.MAX_BODY)
        self.assertEqual(app.upload_limit("/v1/chat/completions", "multipart/form-data"), config.MAX_BODY)

    def test_bim_files_still_fit_multipart(self):
        self.assertGreaterEqual(config.MAX_UPLOAD, config.MAX_FILE_BIM)


if __name__ == "__main__":
    unittest.main()
