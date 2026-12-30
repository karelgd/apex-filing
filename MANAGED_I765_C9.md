# I-765 C9-only

Managed code: `I-765-C9-20250821`. Selector label: `i765 C9-only v.08.21.2025`.
The pinned seven-page PDF is the user's supplied edition 08/21/25. Its field
catalogue is stored beside the PDF under `assets/managed_forms`.

## Intake

The existing bilingual grouped-intake view supplies the vertical progress navigation,
one section at a time, grouped addresses and repeated alias blocks. Conditional fields
follow the saved answers and update in the browser. Required-field errors identify
the actual field. Existing questionnaire assignment and client access routes apply.

The intake covers the reason for applying, earlier I-765 filings, legal and other
names, mailing/physical addresses, identification numbers, birth/personal information,
citizenships, arrival documents/status and contact information. Item 27 is `(c)(9)`;
items specific to STEM OPT, H-4, asylum `(c)(8)`, and `(c)(35)/(36)` remain unanswered.
No Social Security card-issuance/consent questions are invented for this edition.
Names beyond the three native alias rows and citizenships beyond the two native rows
use Part 6 and, if needed, continuation sheets. Existing answers are retained when
their controlling question changes, but inactive answers are not put in the PDF.

## Office Defaults

Odaisa agency ID 1 receives the requested editable defaults:

- Interpreter and preparer: Karel / Gonzalez Duardo; business OCSLLC.
- Street: 3700 W 16th AVE; Suite 240U; Hialeah, FL 33012; USA.
- Daytime telephone: 3059128613; optional mobile and email fields blank.
- Applicant statement Part 3 item 1b, language Spanish, and preparer-assistance item 2.
- Interpreter certification language Spanish; non-attorney preparer statement 7a.

Other agencies do not receive Odaisa's personal/office details. Category C9 remains
the fixed scope for every agency. Staff can supply their own actual office details
in PDF review. The supplied PDF has inconsistent unit-type export labels, so unit
choices use the pinned printed Apt./Ste./Flr. column positions, not those labels.

No applicant/interpreter/preparer signatures or signing dates are autofilled. A
review confirmation is mandatory before downloading. Staff must verify the pending
adjustment basis and that the interpreter/preparer statements reflect assistance
actually provided. Generation rejects a non-C9 category, ambiguous application reason
or applicant statement, mismatched certification languages, or missing active
interpreter/preparer information. This workflow does not establish legal eligibility.

## Review and Installation

Staff use the same continuous-scroll PDF editor, saved corrections, conflict protection,
wrapped text, comb appearances, protected barcodes and client-named final downloads.
I-765 does not invoke the narrative translation API: its questions request structured
identity/document information, names, and locations rather than asylum narratives.
Existing I-589 and I-485 translation behavior is unchanged.

On PythonAnywhere, after pulling the code:

```sh
~/.virtualenvs/apex-filing/bin/python tools/install_managed_i765.py
```

The installer takes a private SQLite backup, adds/updates only this form's question
definitions, and verifies existing case/answer counts are unchanged. It does not
retire other questionnaires, import client information, send mail, or call APIs.
Reload only `apexcomputenergy.pythonanywhere.com` after installation.

USCIS reference: https://www.uscis.gov/forms/all-forms/optional-checklist-for-form-i-765-c9-filings

Tests: `test_managed_i765.I765C9Test`, existing preview/translation tests, and browser
checks of conditional groups, mobile layout, agency review and actual downloads.
