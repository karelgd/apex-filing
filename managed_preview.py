"""Bounded, short-lived PDF previews, private to each application worker."""
from collections import OrderedDict
from concurrent.futures import Future
from hashlib import sha256
import json
from threading import Lock
from time import monotonic

from flask import current_app

TTL_SECONDS = 300
MAX_BYTES = 16 * 1024 * 1024
MAX_ENTRIES = 8


def preview_pdf(case, review_edits=True):
    from managed_forms import ASSETS, render_pdf
    from managed_translation import revision

    from managed_i485_content import CODE as I485_CODE
    filenames = ('i485-caa-20260918.pdf', 'i485-caa-20260918.json') if case.case_type == I485_CODE else ('i589-20260728.pdf', 'i589-20260728.json')
    from managed_pdf_editor import KEY
    from models import CaseQuestion
    editor_ids = set() if review_edits else {q.id for q in CaseQuestion.query.filter_by(case_type=case.case_type,field_key=KEY)}
    revision = (review_edits, case.agency_id, case.id, case.client_id, case.case_type,
                case.client.full_name, case.client.a_number,
                sorted((answer.question_id, answer.answer_text or "") for answer in case.answers if answer.question_id not in editor_ids), revision(case),
                [(ASSETS / name).stat().st_mtime_ns for name in filenames])
    key = sha256(json.dumps(revision, ensure_ascii=True).encode()).hexdigest()
    state = current_app.extensions.setdefault("managed_preview", {
        "lock": Lock(), "items": OrderedDict(), "pending": {}, "bytes": 0})
    with state["lock"]:
        for old_key, (expires, data) in list(state["items"].items()):
            if expires <= monotonic():
                state["bytes"] -= len(data)
                del state["items"][old_key]
        if key in state["items"]:
            state["items"].move_to_end(key)
            return state["items"][key][1]
        pending = state["pending"].get(key)
        owner = pending is None
        if owner:
            pending = state["pending"][key] = Future()
    if not owner:
        return pending.result()
    try:
        if review_edits:
            from managed_pdf_editor import apply
            data = apply(case, preview_pdf(case, review_edits=False))
        else:
            data = render_pdf(case, review_edits=False)
        with state["lock"]:
            if len(data) <= MAX_BYTES:
                while state["items"] and (len(state["items"]) >= MAX_ENTRIES or state["bytes"] + len(data) > MAX_BYTES):
                    _, (_, evicted) = state["items"].popitem(last=False)
                    state["bytes"] -= len(evicted)
                state["items"][key] = (monotonic() + TTL_SECONDS, data)
                state["bytes"] += len(data)
            state["pending"].pop(key)
        pending.set_result(data)
        return data
    except BaseException as error:
        with state["lock"]:
            state["pending"].pop(key, None)
        pending.set_exception(error)
        raise
