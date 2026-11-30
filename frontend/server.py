"""Локальный HTTP-интерфейс нормативного поиска."""
import json
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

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
        if self.path not in ("/api/ask", "/api/index"):
            return self.reply({"error": "Не найдено"}, 404)
        if self.headers.get("Origin") not in (None, "http://" + self.headers.get("Host", "")):
            return self.reply({"error": "Недопустимый источник запроса"}, 403)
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
                    return self.reply({"version": docs[0]["corpus_ver"] if docs else "Индекс не подготовлен"})
                if self.path == "/api/history":
                    return self.reply(app.trace_db.list_traces())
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
        files = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css")}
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
