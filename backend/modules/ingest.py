"""Обновление реестра, FTS и векторов в одной транзакции SQLite."""
import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from backend import config
from backend.core.database import index_db
from backend.core.hashing import hash_config, hash_file
from backend.core.text_utils import clean_chunk_text
from backend.modules.models import encode, model_version
from backend.modules.parsers import chunks, detect_parser
from backend.schemas import DocumentRecord, new_chunk_id


@dataclass
class IngestionReport:
    total_documents: int = 0
    indexed_documents: int = 0
    skipped_unchanged: int = 0
    failed_documents: list[str] = field(default_factory=list)
    total_chunks: int = 0
    corpus_version: str = ""
    errors: list[str] = field(default_factory=list)


def needs_reindex(doc, ingest_cfg_hash):
    return (doc.get("ingest_cfg_hash") != ingest_cfg_hash
            or hash_file(doc["file_path"]) != doc.get("file_sha256"))


def source_path(root, name):
    path = (Path(root) / name).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError(f"Путь вне корпуса: {name}")
    return path


def read_registry(registry_path):
    with Path(registry_path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = set("doc_id title topic source_org file_path pub_date edition status eff_from eff_to".split())
        if not fields.issubset(reader.fieldnames or []):
            raise ValueError("Реестр не содержит обязательных столбцов")
        rows = [{key: (row[key] or "").strip() for key in fields} for row in reader]
    ids = [r["doc_id"] for r in rows]
    if not rows or len(set(ids)) != len(ids):
        raise ValueError("Реестр пуст или содержит повторяющиеся doc_id")
    return rows


def index_document(conn, doc, next_slot):
    pages = detect_parser(doc.file_path)(doc.file_path)
    pieces = [(p, text) for p in pages for text in chunks(p)]
    if not pieces:
        raise ValueError("Нет извлекаемого текста")
    if hash_file(doc.file_path) != doc.file_sha256:
        raise ValueError("Файл изменился во время чтения")
    conn.execute("DELETE FROM chunks WHERE doc_id=?", (doc.doc_id,))
    values = doc.model_dump()
    columns = ", ".join(values)
    placeholders = ", ".join(":" + k for k in values)
    conn.execute(f"INSERT OR REPLACE INTO documents ({columns}) VALUES ({placeholders})", values)
    for start in range(0, len(pieces), 64):
        batch = pieces[start:start + 64]
        cleaned = [clean_chunk_text(text) for _, text in batch]
        for n, ((p, quote), text, vec) in enumerate(zip(batch, cleaned, encode(cleaned), strict=True), start):
            cid = new_chunk_id(doc.doc_id + doc.file_sha256 + doc.ingest_cfg_hash, p.section_ref, n)
            conn.execute("""INSERT INTO chunks(chunk_id,doc_id,edition,section_ref,page_num,
                         quote_text,chunk_text,embedding_idx) VALUES (?,?,?,?,?,?,?,?)""",
                         (cid, doc.doc_id, doc.edition, p.section_ref, p.page_num,
                          quote, text, next_slot + n))
            conn.execute("INSERT INTO chunk_vectors VALUES (?,?)", (cid, vec.tobytes()))
    return next_slot + len(pieces)


def ingest_corpus(registry_path=config.REGISTRY_CSV, corpus_dir=config.CORPUS_DIR, *,
                  database=None, force=False, force_doc=None):
    db = database or index_db
    rows = read_registry(registry_path)
    report = IngestionReport(total_documents=len(rows))
    cfg = hash_config({"config": config.ingest_cfg_hash(), "embedder": model_version("embed"),
                       "parser": "page-paragraph-v2"})
    fingerprints = {}
    if force_doc and force_doc not in {row["doc_id"] for row in rows}:
        raise ValueError(f"Документа нет в реестре: {force_doc}")
    conn = db.connect()
    conn.execute("BEGIN IMMEDIATE")
    try:
        if force:
            conn.execute("DELETE FROM chunks")
            conn.execute("DELETE FROM documents")
            conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild')")
        slot = conn.execute("SELECT COALESCE(MAX(embedding_idx), -1)+1 FROM chunks").fetchone()[0]
        for row in rows:
            doc_id = row["doc_id"]
            try:
                if any(not v for k, v in row.items() if k != "eff_to"):
                    raise ValueError("Пустое обязательное поле")
                start = date.fromisoformat(row["eff_from"])
                if row["eff_to"] and date.fromisoformat(row["eff_to"]) < start:
                    raise ValueError("Неверный период действия")
                path = source_path(corpus_dir, row["file_path"])
                digest = hash_file(path)
                fingerprints[doc_id] = hash_config({**row, "digest": digest})
                doc = DocumentRecord(**{**row, "file_path": str(path), "eff_to": row["eff_to"] or None},
                                     file_sha256=digest, ingest_cfg_hash=cfg, corpus_ver="")
                old = db.get_document(doc_id)
                if (not force and doc_id != force_doc and old and all(old[k] == v for k, v in
                        doc.model_dump(exclude={"indexed_at", "corpus_ver"}).items())):
                    report.skipped_unchanged += 1
                    continue
                slot = index_document(conn, doc, slot)
                report.indexed_documents += 1
            except Exception as exc:
                report.failed_documents.append(doc_id)
                report.errors.append(f"{doc_id}: {exc}")
        if report.errors:
            conn.rollback()
            report.indexed_documents = 0
            return report
        for old in db.list_documents():
            if old["doc_id"] not in fingerprints:
                conn.execute("DELETE FROM chunks WHERE doc_id=?", (old["doc_id"],))
                conn.execute("DELETE FROM documents WHERE doc_id=?", (old["doc_id"],))
        version = config.CORPUS_VER + "-" + hash_config({"files": fingerprints, "cfg": cfg})
        conn.execute("UPDATE documents SET corpus_ver=? WHERE corpus_ver<>?", (version, version))
        conn.executemany("INSERT OR REPLACE INTO index_metadata VALUES (?,?)",
                         [("version", version), ("embedder", model_version("embed"))])
        report.total_chunks = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
        conn.commit()
        report.corpus_version = version
        return report
    except BaseException:
        conn.rollback()
        raise


def reindex_document(doc_id):
    return not ingest_corpus(force_doc=doc_id).errors


def full_rebuild():
    return not ingest_corpus(force=True).errors
