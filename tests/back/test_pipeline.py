import csv
from pathlib import Path
import tempfile
import unittest

from backend.main import RAGBackend
from backend.schemas import SearchQuery


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = RAGBackend(self.root / "index.db", self.root / "traces.db")
        self.app.initialize()
        self.addCleanup(self.app.shutdown)
        self.registry = self.root / "registry.csv"
        self.source = self.root / "document.txt"
        self.source.write_text("1.1. Архивная выписка хранится два года.", encoding="utf8")
        self.row = dict(doc_id="D1", title="Положение", topic="Архив", source_org="Учебный банк",
                        file_path=self.source.name, pub_date="2023-11-01", edition="1",
                        status="действующий", eff_from="2024-01-01", eff_to="")
        self.write_registry(self.row)

    def write_registry(self, *rows):
        with self.registry.open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=self.row)
            writer.writeheader()
            writer.writerows(rows)

    def ingest(self, force=False):
        return self.app.ingest(self.registry, self.root, force=force)

    def ask(self):
        return self.app.ask(SearchQuery(question="Сколько лет хранится архивная выписка?",
                                        check_date="2025-06-01"))

    def test_versions_rebuild_and_trace_snapshot(self):
        initial = self.ingest()
        self.assertFalse(initial.errors)
        self.assertEqual(self.ingest().skipped_unchanged, 1)
        answer = self.ask()
        self.assertEqual(answer.status, "ready")
        citation = answer.citations[0]
        self.assertEqual(citation.section_ref, "1.1")
        self.assertIn(citation.quote_text, self.app.get_fragment("D1", "1.1"))
        self.assertEqual(self.ingest(force=True).corpus_version, initial.corpus_version)
        self.source.write_text("1.1. Архивная выписка хранится шесть лет.", encoding="utf8")
        with self.assertRaises(ValueError):
            self.app.get_fragment("D1", "1.1")
        self.assertNotEqual(self.ingest().corpus_version, initial.corpus_version)
        trace = self.app.get_trace(answer.trace_id)
        self.assertEqual(self.app.build_answer(answer.trace_id, trace["question"]), answer)
        self.assertIn("шесть лет", self.ask().answer)

    def test_failed_file_preserves_complete_previous_generation(self):
        version = self.ingest().corpus_version
        self.source.write_text("Изменённая запись", encoding="utf8")
        self.write_registry(dict(self.row, doc_id="broken", file_path="missing.pdf"), self.row)
        result = self.ingest()
        self.assertEqual(result.failed_documents, ["broken"])
        self.assertEqual(self.app.list_documents()[0]["corpus_ver"], version)
        self.assertIn("два года", self.app.index_db.list_chunks_by_doc("D1")[0]["quote_text"])

    def test_error_and_unavailable_editions_are_traced(self):
        self.assertEqual(self.ask().status, "error")
        self.ingest()
        result = self.app.ask(SearchQuery(question="Архивная выписка?", check_date="2023-12-31"))
        self.assertEqual(result.status, "no_grounds")
        self.assertEqual(self.app.get_trace_chunks(result.trace_id), [])
