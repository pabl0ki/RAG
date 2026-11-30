import json

from backend.core.database import trace_db
from backend.schemas import TraceRecord, TraceChunkRecord, TraceStatus

TraceChunkLink = TraceChunkRecord


def start_trace(question, check_date, corpus_ver, status=TraceStatus.PROCESSING,
                duration_ms=0, filters=None, cfg=None, *, database=None):
    record = TraceRecord(question=question, check_date=check_date, corpus_ver=corpus_ver,
                         status=status, duration_ms=duration_ms,
                         filters_json=json.dumps(filters or {}, ensure_ascii=False),
                         cfg_json=json.dumps(cfg or {}, ensure_ascii=False))
    (database or trace_db).insert_trace(record)
    return record


def log_trace_chunk(link, *, database=None):
    (database or trace_db).insert_trace_chunk(link)


def finish_trace(trace_id, status, *, database=None, answer=None, elapsed_ms=0, used=()):
    db = database or trace_db
    with db.transaction() as conn:
        conn.execute("UPDATE query_traces SET status=?, duration_ms=? WHERE trace_id=?",
                     (TraceStatus(status).value, elapsed_ms, trace_id))
        for cid in used:
            conn.execute("UPDATE trace_chunks SET used_in_ans=1 WHERE trace_id=? AND chunk_id=?",
                         (trace_id, cid))
        if answer:
            conn.execute("INSERT OR REPLACE INTO trace_answers VALUES (?,?)",
                         (trace_id, answer.model_dump_json()))


def get_trace(trace_id, *, database=None):
    return (database or trace_db).get_trace(trace_id)


def get_trace_chunks(trace_id, *, database=None):
    return (database or trace_db).list_trace_chunks(trace_id)
