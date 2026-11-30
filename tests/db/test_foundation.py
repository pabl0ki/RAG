import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.core.database import IndexDatabase
from backend.schemas import ChunkRecord, DocumentRecord, SearchQuery


class FoundationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = IndexDatabase(Path(tmp.name) / "index.db")
        self.addCleanup(self.db.close)
        self.doc = DocumentRecord(doc_id="x", title="X", topic="T", source_org="S",
                                  file_path="demo.txt", pub_date="2020-01-01", edition="1",
                                  status="утратил силу", eff_from="2020-02-01", eff_to="2020-02-29",
                                  file_sha256="test", ingest_cfg_hash="test", corpus_ver="1")
        self.db.upsert_document(self.doc)
        self.chunk = ChunkRecord(chunk_id="c", doc_id="x", edition="1", quote_text="Лимит",
                                 chunk_text="Лимит", embedding_idx=0)
        self.db.insert_chunk(self.chunk)

    def test_literal_question_and_inclusive_dates(self):
        for day, expected in [("2020-01-31", 0), ("2020-02-01", 1),
                              ("2020-02-29", 1), ("2020-03-01", 0)]:
            rows = self.db.search_fts5('Какой "лимит"?', check_date=day)
            self.assertEqual(len(rows), expected)

    def test_update_and_vector_slot_collision(self):
        self.db.insert_chunk(self.chunk.model_copy(update={"chunk_text": "Контроль"}))
        self.assertFalse(self.db.search_fts5("лимит"))
        self.assertTrue(self.db.search_fts5("контроль"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.insert_chunk(self.chunk.model_copy(update={"chunk_id": "another"}))
        self.assertIsNotNone(self.db.get_chunk("c"))

    def test_isolated_rebuild_and_reopen(self):
        first = self.db.begin_rebuild()
        second = self.db.begin_rebuild()
        self.assertNotEqual(first, second)
        second.write_bytes(b"broken")
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.commit_rebuild(second)
        self.assertTrue(self.db.get_chunk("c"))
        self.db.commit_rebuild(first)
        self.assertIsNone(self.db.get_chunk("c"))

    def test_invalid_query(self):
        for kwargs in [dict(question=" "), dict(question="?", check_date="2025-02-30"),
                       dict(question="?", top_k=0)]:
            with self.assertRaises(ValueError):
                SearchQuery(**kwargs)
