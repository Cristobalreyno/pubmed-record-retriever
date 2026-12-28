import sqlite3
import unittest
from unittest.mock import Mock, patch

from pubmed import DEMO, fetch, parse, retrieve


class CitationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.request = Mock(return_value=DEMO)

    def get(self, *ids):
        return list(retrieve(ids, self.db, self.request))

    def test_nested_markup(self):
        self.assertEqual(parse(DEMO, "1"), ("ok", "Synthetic example citation"))

    def test_mismatch(self):
        self.assertEqual(self.get("2")[0][1], "id_mismatch")

    def test_empty(self):
        self.assertEqual(parse(b"<PubmedArticleSet/>", "1")[0], "empty_response")

    def test_multiple(self):
        data = DEMO.replace(b"</PubmedArticleSet>", b"<PubmedArticle/></PubmedArticleSet>")
        self.assertEqual(parse(data, "1")[0], "multiple_records")

    def test_reference_is_not_primary(self):
        data = DEMO.replace(b"<PMID>1</PMID>", b"<Ref><PMID>1</PMID></Ref>")
        self.assertEqual(parse(data, "1")[0], "id_mismatch")

    def test_resume_and_deduplicate(self):
        self.assertEqual(len(self.get("1", "1")), 1)
        self.assertEqual(self.get("1")[0][3], "cache")
        self.request.assert_called_once_with("1")

    def test_retry_errors_on_next_run(self):
        self.request.side_effect = [TimeoutError(), b"<broken", DEMO]
        self.assertEqual([self.get("1")[0][1] for _ in range(3)],
                         ["network_error", "invalid_xml", "ok"])

    def test_cache_integrity(self):
        self.get("1")
        self.db.execute("UPDATE citations SET sha256='wrong'")
        self.assertEqual(self.get("1")[0][1], "cache_corrupt")

    def test_invalid_id(self):
        with self.assertRaises(ValueError):
            self.get("0")
        self.request.assert_not_called()

    @patch.dict("os.environ", NCBI_EMAIL="test@example.org")
    @patch("pubmed.time.sleep")
    @patch("pubmed.urlopen")
    def test_request(self, connection, pause):
        connection.return_value.__enter__.return_value.read.return_value = DEMO
        self.assertEqual(fetch("1"), DEMO)
        self.assertIn("db=pubmed&id=1&retmode=xml", connection.call_args.args[0])
        pause.assert_called_once_with(0.4)
