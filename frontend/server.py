"""Локальный HTTP-интерфейс нормативного поиска."""
import json
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4
from urllib.parse import unquote, quote
from backend.core.hashing import hash_file

from backend.main import RAGBackend
from backend.schemas import SearchQuery
from backend.prepare_corpus import prepare

ROOT = Path(__file__).parent
jobs = {}
lock = threading.Lock()
index_job = None


def process_index(job_id):
    app = RAGBackend()
    try:
        app.initialize()
        prepare()
        report = app.ingest()
        result = {"status": "error" if report.errors else "ready", "report": asdict(report)}
    except Exception as exc:
        result = {"status": "error", "error": str(exc)}
    finally:
        app.shutdown()
    with lock:
        jobs[job_id] = result


def process(job_id, payload):
    app = RAGBackend()
    try:
        app.initialize()
        query = SearchQuery(**payload)
        answer = app.ask(query)
        result = answer.model_dump(mode="json")
        for citation in result["citations"]:
            doc = app.index_db.get_document(citation["doc_id"])
            citation["source_org"] = doc["source_org"] if doc else ""
            citation["filename"] = Path(citation["file_path"]).name
        result["trace"] = app.get_trace(answer.trace_id)
        result["chunks"] = app.get_trace_chunks(answer.trace_id)
    except Exception as exc:
        result = {"status": "error", "answer": str(exc), "citations": []}
    finally:
        app.shutdown()
    with lock:
        jobs[job_id] = result


class Handler(BaseHTTPRequestHandler):
    def reply(self, value, status=200):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        global index_job
        if self.path not in ("/api/ask", "/api/index", "/api/history/clear"):
            return self.reply({"error": "Не найдено"}, 404)
        if self.headers.get("Origin") not in (None, "http://" + self.headers.get("Host", "")):
            return self.reply({"error": "Недопустимый источник запроса"}, 403)
        if self.path == "/api/history/clear":
            app = RAGBackend()
            try:
                app.initialize()
                with app.trace_db.transaction() as conn:
                    conn.execute("DELETE FROM trace_answers WHERE trace_id IN (SELECT trace_id FROM query_traces WHERE status <> 'processing')")
                    conn.execute("DELETE FROM trace_chunks WHERE trace_id IN (SELECT trace_id FROM query_traces WHERE status <> 'processing')")
                    conn.execute("DELETE FROM query_traces WHERE status <> 'processing'")
                return self.reply({"ok": True})
            finally:
                app.shutdown()
        if self.path == "/api/index":
            with lock:
                if index_job and jobs[index_job]["status"] == "processing":
                    return self.reply({"id": index_job}, 202)
                if len(jobs) >= 500:
                    return self.reply({"error": "Перезапустите сервер для очистки очереди"}, 503)
                index_job = uuid4().hex
                job_id = index_job
                jobs[job_id] = {"status": "processing"}
            threading.Thread(target=process_index, args=(job_id,), daemon=True).start()
            return self.reply({"id": job_id}, 202)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 32000:
                raise ValueError("Недопустимый размер вопроса")
            payload = SearchQuery.model_validate_json(self.rfile.read(size)).model_dump()
        except (ValueError, TypeError) as exc:
            return self.reply({"error": str(exc)}, 400)
        job_id = uuid4().hex
        with lock:
            if len(jobs) >= 500:
                return self.reply({"error": "Перезапустите сервер для очистки очереди"}, 503)
            jobs[job_id] = {"status": "processing"}
        threading.Thread(target=process, args=(job_id, payload), daemon=True).start()
        self.reply({"id": job_id}, 202)

    def do_GET(self):
        if self.path.startswith("/api/jobs/"):
            with lock:
                result = jobs.get(self.path.rsplit("/", 1)[-1])
            return self.reply(result or {"error": "Запрос не найден"}, 200 if result else 404)
        if self.path.startswith("/api/"):
            app = RAGBackend()
            try:
                app.initialize()
                if self.path == "/api/info":
                    docs = app.list_documents()
                    meta = dict(app.index_db.connect().execute("SELECT key,value FROM index_metadata"))
                    return self.reply({"version": meta.get("version", "Индекс не подготовлен"), "ready": bool(meta), "documents": len(docs)})
                if self.path == "/api/history":
                    return self.reply(app.trace_db.list_traces())
                if self.path.startswith("/api/history/"):
                    trace_id = self.path.rsplit("/", 1)[-1]
                    trace = app.get_trace(trace_id)
                    if not trace:
                        return self.reply({"error": "Запрос не найден"}, 404)
                    return self.reply({"trace": trace, "chunks": app.get_trace_chunks(trace_id)})
                if self.path.startswith("/api/document/"):
                    doc = app.index_db.get_document(unquote(self.path.rsplit("/", 1)[-1]))
                    if not doc:
                        return self.reply({"error": "Документ не найден"}, 404)
                    path = Path(doc["file_path"])
                    if hash_file(path) != doc["file_sha256"]:
                        return self.reply({"error": "Документ изменился. Обновите индекс."}, 409)
                    types = {".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
                    body = path.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", types.get(path.suffix.lower(), "application/octet-stream"))
                    self.send_header("Content-Disposition", "inline; filename*=UTF-8''" + quote(path.name))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path.startswith("/api/fragment/"):
                    cid = self.path.rsplit("/", 1)[-1]
                    chunk = app.get_chunk(cid)
                    if not chunk:
                        return self.reply({"error": "Фрагмент не найден"}, 404)
                    return self.reply({"text": app.get_fragment(chunk["doc_id"], chunk_id=cid)})
            except Exception as exc:
                return self.reply({"error": str(exc)}, 409)
            finally:
                app.shutdown()
            return self.reply({"error": "Не найдено"}, 404)
        files = {"/demo_questions.json": ("demo_questions.json", "application/json"), "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css")}
        if self.path not in files:
            return self.reply({"error": "Не найдено"}, 404)
        name, mime = files[self.path]
        body = (ROOT / name).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    with ThreadingHTTPServer(("127.0.0.1", 8501), Handler) as server:
        print("http://127.0.0.1:8501", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
