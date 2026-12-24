"""Agency-owned instruction content and immutable PDFs generated from saved motions."""
from datetime import datetime
from functools import wraps
from hashlib import sha256
from io import BytesIO
import json
import re
from pathlib import Path
import uuid
from xml.sax.saxutils import escape

from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from werkzeug.utils import secure_filename

from models import MotionDraft, MotionTemplate, db


class InstructionTemplate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False, index=True)
    code = db.Column(db.String(80))
    name = db.Column(db.String(180), nullable=False)
    title = db.Column(db.String(240), nullable=False)
    disclaimer = db.Column(db.Text, nullable=False)
    steps_json = db.Column(db.Text, nullable=False)
    closing = db.Column(db.Text, nullable=False)
    warning = db.Column(db.Text, nullable=False)
    version = db.Column(db.Integer, nullable=False, default=1)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint("agency_id", "code", name="uq_instruction_seed"),)

    @property
    def steps(self):
        return json.loads(self.steps_json)


class InstructionDefault(db.Model):
    motion_template_id = db.Column(db.Integer, db.ForeignKey("motion_template.id"), primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    instruction_template_id = db.Column(db.Integer, db.ForeignKey("instruction_template.id"), nullable=True)
    motion_template = db.relationship(MotionTemplate, backref=db.backref("instruction_default", uselist=False, cascade="all, delete-orphan"))


class InstructionSelection(db.Model):
    motion_id = db.Column(db.Integer, db.ForeignKey("motion_draft.id"), primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    instruction_template_id = db.Column(db.Integer, db.ForeignKey("instruction_template.id"), nullable=True)
    motion = db.relationship(MotionDraft, backref=db.backref("instruction_selection", uselist=False, cascade="all, delete-orphan"))


class InstructionRevision(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    motion_id = db.Column(db.Integer, db.ForeignKey("motion_draft.id"), nullable=False, index=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    instruction_template_id = db.Column(db.Integer, db.ForeignKey("instruction_template.id"), nullable=False)
    fingerprint = db.Column(db.String(64), nullable=False)
    snapshot_json = db.Column(db.Text, nullable=False)
    stored_filename = db.Column(db.String(300), nullable=False)
    page_count = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    motion = db.relationship(MotionDraft, backref=db.backref("instruction_revisions", cascade="all, delete-orphan"))


def templates_for(agency_id):
    return InstructionTemplate.query.filter_by(agency_id=agency_id).order_by(InstructionTemplate.name).all()


def template_for(identifier, agency_id):
    return InstructionTemplate.query.filter_by(id=identifier, agency_id=agency_id).first() or abort(404)


def install(agency_id):
    items = json.loads((Path(__file__).parent / "assets" / "motion_instructions.json").read_text(encoding="utf-8"))
    for item in items:
        if InstructionTemplate.query.filter_by(agency_id=agency_id, code=item["code"]).first():
            continue
        db.session.add(InstructionTemplate(agency_id=agency_id, code=item["code"], name=item["name"],
            title=item["title"], disclaimer=item["disclaimer"], steps_json=json.dumps(item["steps"], ensure_ascii=False),
            closing=item["closing"], warning=item["warning"], version=1))
    db.session.flush()


def choice(value, agency_id):
    if not value:
        return None
    if not str(value).isdigit():
        abort(400, description="Select an instruction template from the list.")
    return template_for(int(value), agency_id)


def save_default(template, owner):
    if "default_instruction_id" not in request.form:
        return
    if not owner:
        abort(403)
    selected = choice(request.form.get("default_instruction_id"), template.agency_id)
    db.session.flush()
    row = db.session.get(InstructionDefault, template.id)
    if row is None:
        row = InstructionDefault(motion_template_id=template.id, agency_id=template.agency_id)
        db.session.add(row)
    row.instruction_template_id = selected.id if selected else None


def default_id(template_id, agency_id):
    row = InstructionDefault.query.filter_by(motion_template_id=template_id, agency_id=agency_id).first()
    return row.instruction_template_id if row else None


def form_context(agency_id, motion=None):
    selection = db.session.get(InstructionSelection, motion.id) if motion else None
    selected = selection.instruction_template_id if selection else None
    if "instruction_template_id" in request.form:
        selected = request.form.get("instruction_template_id")
    elif motion is None:
        first_template = MotionTemplate.query.filter_by(agency_id=agency_id).order_by(MotionTemplate.updated_at.desc()).first()
        selected = default_id(first_template.id, agency_id) if first_template else None
    return dict(instruction_templates=templates_for(agency_id), instruction_selection_id=str(selected or ""),
        instruction_defaults={str(r.motion_template_id): str(r.instruction_template_id or "") for r in InstructionDefault.query.filter_by(agency_id=agency_id)})


def snapshot(motion, template):
    return dict(layout_version=2, template_id=template.id, version=template.version, title=template.title,
        disclaimer=template.disclaimer, steps=template.steps, closing=template.closing, warning=template.warning,
        judge=motion.immigration_judge, court=motion.immigration_court,
        court_address=motion.immigration_court_address or "", opla=motion.opla_office, opla_address=motion.opla_address or "")


def fingerprint(data):
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def instruction_judge_name(value):
    name = re.sub(r"\s+[-\u2013\u2014]\s+.*\bImmigration Court\b.*$", "", value.strip(), flags=re.I)
    name = re.sub(r"^(?:IJ\.?\s+|Hon(?:orable)?\.?\s+)+", "", name, flags=re.I)
    return f"IJ {name}"


def render_pdf(data):
    from pypdf import PdfReader
    from reportlab.pdfgen.canvas import Canvas
    styles = {
        "title": ParagraphStyle("InstructionsTitle", fontName="Helvetica-Bold", fontSize=14, leading=18, alignment=TA_CENTER, spaceAfter=14),
        "body": ParagraphStyle("InstructionsBody", fontName="Helvetica", fontSize=10, leading=14, spaceAfter=7),
        "small": ParagraphStyle("InstructionsSmall", fontName="Helvetica", fontSize=9, leading=12, spaceAfter=12),
        "step": ParagraphStyle("InstructionsStep", fontName="Helvetica", fontSize=10, leading=14, leftIndent=21, firstLineIndent=-21, spaceAfter=7),
        "destination": ParagraphStyle("InstructionsDestination", fontName="Helvetica", fontSize=11, leading=15, spaceAfter=12),
        "warning": ParagraphStyle("InstructionsWarning", fontName="Helvetica-Bold", fontSize=9, leading=12,
            borderColor=colors.HexColor("#9b3a26"), borderWidth=1, borderPadding=10, spaceBefore=12, spaceAfter=12),
    }
    def p(text, style):
        return Paragraph(escape(str(text)).replace("\n", "<br/>"), styles[style])
    story = [p(data["title"], "title"), p(data["disclaimer"], "small")]
    story.extend(p(f"{i}.  {text}", "step") for i, text in enumerate(data["steps"], 1))
    story.extend([Spacer(1, 6), p("De los dos paquetes, envíe uno a cada destino indicado:", "body")])
    destinations = []
    for lines in (
        [instruction_judge_name(data["judge"]), data["court_address"]],
        [data["opla"], data["opla_address"]],
    ):
        destinations.append([p("\n".join(line.strip() for line in lines if line.strip()), "destination")])
    table = Table([destinations], colWidths=[264, 264])
    table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOX', (0, 0), (-1, -1), .5, colors.HexColor('#c9d5d9')),
        ('INNERGRID', (0, 0), (-1, -1), .5, colors.HexColor('#c9d5d9')),
        ('LEFTPADDING', (0, 0), (-1, -1), 10), ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 10), ('BOTTOMPADDING', (0, 0), (-1, -1), 2)]))
    story.extend([KeepTogether(table), Spacer(1, 10)])
    story.extend([p("Estas direcciones solo aplican a su caso. No dé estas indicaciones a otra persona.", "small"),
                  p(data["closing"], "body"), p(data["warning"], "warning")])
    class NumberedCanvas(Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.pages = []

        def showPage(self):
            self.pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            count = len(self.pages)
            for number, state in enumerate(self.pages, 1):
                self.__dict__.update(state)
                self.setFillColor(colors.HexColor("#59636b"))
                self.setFont("Helvetica", 8)
                self.drawRightString(7.75 * inch, .38 * inch, f"Página {number} de {count}")
                super().showPage()
            super().save()
    output = BytesIO()
    SimpleDocTemplate(output, pagesize=(612, 792), leftMargin=42, rightMargin=42,
        topMargin=36, bottomMargin=42, title=data["title"], author="").build(story, canvasmaker=NumberedCanvas)
    content = output.getvalue()
    return content, len(PdfReader(BytesIO(content)).pages)


def file_path(revision, required=True):
    root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    path = (root / revision.stored_filename).resolve()
    if root not in path.parents:
        abort(404)
    if not path.is_file():
        if required:
            abort(404)
        return None
    return path


def state(motion):
    selection = db.session.get(InstructionSelection, motion.id)
    if not selection or not selection.instruction_template_id:
        return dict(instruction_template=None, instruction_revision=None, instructions_stale=False)
    template = template_for(selection.instruction_template_id, motion.agency_id)
    revision = InstructionRevision.query.filter_by(motion_id=motion.id, agency_id=motion.agency_id).order_by(InstructionRevision.id.desc()).first()
    stale = not revision or revision.fingerprint != fingerprint(snapshot(motion, template)) or file_path(revision, required=False) is None
    return dict(instruction_template=template, instruction_revision=revision, instructions_stale=stale)


def generate(motion, template):
    data = snapshot(motion, template)
    if not all(data.get(k, "").strip() for k in ("judge", "court", "court_address", "opla", "opla_address")):
        abort(400, description="Complete the motion's court, judge and OPLA destinations before generating instructions.")
    digest = fingerprint(data)
    previous = InstructionRevision.query.filter_by(motion_id=motion.id, agency_id=motion.agency_id).order_by(InstructionRevision.id.desc()).first()
    if previous and previous.fingerprint == digest and file_path(previous, required=False):
        return previous
    content, pages = render_pdf(data)
    relative = f"motion-instructions/{motion.agency_id}/{motion.id}/{uuid.uuid4().hex}.pdf"
    path = Path(current_app.config["UPLOAD_FOLDER"]) / relative
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_bytes(content)
    path.chmod(0o600)
    row = InstructionRevision(motion_id=motion.id, agency_id=motion.agency_id, instruction_template_id=template.id,
        fingerprint=digest, snapshot_json=json.dumps(data, ensure_ascii=False), stored_filename=relative, page_count=pages)
    db.session.add(row)
    db.session.flush()
    return row


def save_selection(motion):
    selection = db.session.get(InstructionSelection, motion.id)
    if "instruction_template_id" in request.form:
        selected = choice(request.form.get("instruction_template_id"), motion.agency_id)
    elif selection:
        selected = template_for(selection.instruction_template_id, motion.agency_id) if selection.instruction_template_id else None
    else:
        identifier = default_id(motion.template_id, motion.agency_id)
        selected = template_for(identifier, motion.agency_id) if identifier else None
    if selection is None:
        selection = InstructionSelection(motion_id=motion.id, agency_id=motion.agency_id)
        db.session.add(selection)
    selection.instruction_template_id = selected.id if selected else None
    if selected:
        generate(motion, selected)


def register(app, motion_required, owner_required, subscription_check, motion_for_agency):
    def tool(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            if not subscription_check(current_user.agency):
                abort(403)
            return view(*args, **kwargs)
        return guarded

    @app.route("/agency/tools/motions/instruction-templates")
    @owner_required
    @tool
    def instruction_templates():
        return render_template("motion_instruction_templates.html", templates=templates_for(current_user.agency.id))

    @app.route("/agency/tools/motions/instruction-templates/new", methods=["GET", "POST"])
    @app.route("/agency/tools/motions/instruction-templates/<int:instruction_id>/edit", methods=["GET", "POST"])
    @owner_required
    @tool
    def instruction_template_edit(instruction_id=None):
        item = template_for(instruction_id, current_user.agency.id) if instruction_id else None
        error = None
        if request.method == "POST":
            fields = {name: request.form.get(name, "").strip() for name in ("name", "title", "disclaimer", "steps", "closing", "warning")}
            steps = [line.strip() for line in fields["steps"].splitlines() if line.strip()]
            if not all(fields.values()) or len(fields["name"]) > 180 or len(fields["title"]) > 240 or len(steps) > 100 or any(len(v) > 30000 for v in fields.values()):
                error = "Complete every field. Use at most 100 instruction steps and keep each field under 30,000 characters."
            else:
                if item is None:
                    item = InstructionTemplate(agency_id=current_user.agency.id, version=1)
                    db.session.add(item)
                else:
                    item.version += 1
                for field in ("name", "title", "disclaimer", "closing", "warning"):
                    setattr(item, field, fields[field])
                item.steps_json = json.dumps(steps, ensure_ascii=False)
                db.session.commit()
                flash("Instruction template saved. Existing instruction PDFs remain unchanged until regenerated.", "success")
                return redirect(url_for("instruction_templates"))
        return render_template("motion_instruction_template_form.html", template=item, error=error), 400 if error else 200

    def current(motion_id):
        motion = motion_for_agency(motion_id, current_user.agency.id)
        info = state(motion)
        if not info["instruction_template"]:
            abort(404)
        if info["instructions_stale"]:
            abort(409, description="Update this motion's instructions before viewing or downloading them.")
        return motion, info["instruction_revision"]

    @app.route("/agency/tools/motions/<int:motion_id>/instructions.pdf")
    @motion_required
    @tool
    def motion_instruction_pdf(motion_id):
        motion, revision = current(motion_id)
        response = send_file(file_path(revision), mimetype="application/pdf", as_attachment=request.args.get("download") == "1",
            download_name=f"Instructions-{secure_filename(motion.title)[:80]}-{motion.id}.pdf")
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.route("/agency/tools/motions/<int:motion_id>/instructions/page/<int:page_number>.png")
    @motion_required
    @tool
    def motion_instruction_page(motion_id, page_number):
        import fitz
        _, revision = current(motion_id)
        with fitz.open(file_path(revision)) as document:
            if not 1 <= page_number <= len(document):
                abort(404)
            content = document[page_number - 1].get_pixmap(matrix=fitz.Matrix(1.4, 1.4), alpha=False).tobytes("png")
        response = send_file(BytesIO(content), mimetype="image/png")
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.route("/agency/tools/motions/<int:motion_id>/instructions/regenerate", methods=["POST"])
    @motion_required
    @tool
    def motion_instruction_regenerate(motion_id):
        motion = motion_for_agency(motion_id, current_user.agency.id)
        info = state(motion)
        if not info["instruction_template"]:
            abort(400)
        generate(motion, info["instruction_template"])
        db.session.commit()
        flash("Instructions updated.", "success")
        return redirect(url_for("motion_detail", motion_id=motion.id, tab="instructions"))
