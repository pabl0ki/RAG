from pathlib import Path

from backend.core.database import index_db
from backend.core.hashing import hash_file
from backend.modules.parsers import detect_parser


def get_fragment(doc_id, section_ref, page_num, *, database=None, chunk_id=None):
    db = database or index_db
    doc = db.get_document(doc_id)
    if not doc:
        raise KeyError(doc_id)
    if hash_file(doc["file_path"]) != doc["file_sha256"]:
        raise ValueError("Файл изменился после индексации")
    if chunk_id:
        chunk = db.get_chunk(chunk_id)
        if not chunk or chunk["doc_id"] != doc_id:
            raise KeyError(chunk_id)
        return chunk["quote_text"]
    for part in detect_parser(doc["file_path"])(doc["file_path"]):
        if part.page_num == page_num and part.section_ref == section_ref:
            return part.text
    raise LookupError("Фрагмент отсутствует")


def open_document_page(file_path, page_num):
    path = Path(file_path).resolve(strict=True)
    return path.as_uri() + (f"#page={page_num}" if page_num else "")

def fragment_uri(file_path, page_num, chunk_id):
    if page_num is not None:
        return open_document_page(file_path, page_num)
    from backend.config import FRAGMENT_PORT
    from urllib.parse import quote
    return f"http://127.0.0.1:{FRAGMENT_PORT}/fragments/{quote(chunk_id, safe='')}"


def serve_fragments(index_path):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import re
    from backend.config import FRAGMENT_PORT
    from backend.core.database import IndexDatabase

    db = IndexDatabase(index_path)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            match = re.fullmatch(r"/fragments/([0-9a-f]{24})", self.path)
            chunk = db.get_chunk(match[1]) if match else None
            if chunk is None:
                self.send_error(404)
                return
            try:
                fragment = get_fragment(chunk["doc_id"], chunk["section_ref"], chunk["page_num"],
                                        database=db, chunk_id=chunk["chunk_id"])
            except (OSError, ValueError, KeyError):
                self.send_error(409)
                return
            body = fragment.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    try:
        with HTTPServer(("127.0.0.1", FRAGMENT_PORT), Handler) as server:
            server.serve_forever()
    finally:
        db.close()
