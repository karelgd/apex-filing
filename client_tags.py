"""Optional client tag assignments using the existing agency tag catalogue."""

from flask import abort, request
from sqlalchemy import func

from models import CrmCaseTag, db


def client_tag_form_options(agencies):
    return CrmCaseTag.query.filter(CrmCaseTag.agency_id.in_([agency.id for agency in agencies])).order_by(
        CrmCaseTag.name, CrmCaseTag.id
    ).all()


def find_or_create_client_tag(agency_id, name):
    tag = CrmCaseTag.query.filter(CrmCaseTag.agency_id == agency_id,
                                 func.lower(CrmCaseTag.name) == name.lower()).first()
    if tag is None:
        tag = CrmCaseTag(agency_id=agency_id, name=name)
        db.session.add(tag)
        db.session.flush()
    return tag


def apply_client_tags(client):
    supplied = (request.form.get("client_tags_present") == "1" or request.form.getlist("tag_ids")
                or request.form.get("new_tag_name", "").strip())
    if not supplied:
        client.crm_tags = [tag for tag in client.crm_tags if tag.agency_id == client.agency_id]
        return
    raw_ids = request.form.getlist("tag_ids")
    if len(raw_ids) > 100:
        abort(400)
    try:
        ids = {int(value) for value in raw_ids}
        if any(value <= 0 or value > 2_147_483_647 for value in ids):
            raise ValueError
    except ValueError:
        abort(400, description="Select valid tags for this agency.")
    tags = CrmCaseTag.query.filter(CrmCaseTag.id.in_(ids), CrmCaseTag.agency_id == client.agency_id).all() if ids else []
    if len(tags) != len(ids):
        abort(400, description="Select valid tags for this agency.")
    name = request.form.get("new_tag_name", "").strip()
    if len(name) > 80:
        abort(400, description="Tag names must be 80 characters or fewer.")
    if name:
        tag = find_or_create_client_tag(client.agency_id, name)
        if tag not in tags:
            tags.append(tag)
    client.crm_tags = tags
