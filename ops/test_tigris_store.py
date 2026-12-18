"""Assinatura SigV4 do espaço Tigris: confere com o exemplo publicado pela AWS (GET Object), e recusa espaços que não são da Aurora."""
import datetime, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "aurora_unified")]
import tigris_store as T


class SigV4(unittest.TestCase):
    def test_exemplo_aws(self):
        when = datetime.datetime(2013, 5, 24, tzinfo=datetime.timezone.utc)
        sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        auth = T.assinar("GET", "examplebucket.s3.amazonaws.com", "/test.txt", {},
                         {"host": "examplebucket.s3.amazonaws.com", "range": "bytes=0-9", "x-amz-content-sha256": sha, "x-amz-date": "20130524T000000Z"},
                         sha, "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", when, region="us-east-1")
        self.assertTrue(auth.endswith("Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"), auth)

    def test_so_espacos_aurora(self):
        d = tempfile.mkdtemp(); f = os.path.join(d, "tigris.env")
        open(f, "w").write("TIGRIS_ACCESS_KEY_ID=x\nTIGRIS_SECRET_ACCESS_KEY=y\nTIGRIS_BUCKET=construpilot-prod\n")
        T.CRED_FILE = T.Path(f)
        for k in ("TIGRIS_ACCESS_KEY_ID", "TIGRIS_SECRET_ACCESS_KEY", "TIGRIS_BUCKET"): os.environ.pop(k, None)
        with self.assertRaises(T.TigrisError): T.credenciais()
        open(f, "w").write("TIGRIS_ACCESS_KEY_ID=x\nTIGRIS_SECRET_ACCESS_KEY=y\nTIGRIS_BUCKET=aurora-conhecimento\n")
        self.assertEqual(T.credenciais()["TIGRIS_BUCKET"], "aurora-conhecimento")


if __name__ == "__main__":
    unittest.main()
