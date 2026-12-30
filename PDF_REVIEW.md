# Managed PDF review

Agency review of the pinned I-589 and I-485 CAA forms uses the actual PDF field
rectangles, rather than a questionnaire next to a preview. Staff can edit text,
blank fields and checkbox states directly on the document, scroll continuously through every page,
zoom, undo/redo, save and generate the reviewed PDF. Long text fields also open
in a larger editor on double-click. Generated continuation paragraphs receive
editable AcroForm fields without changing the original questionnaire answers.
Page dimensions are reserved from the start, with nearby page images loaded on demand
and at most two concurrent page requests. The toolbar tracks the current page without
requiring a page selection. Zoom preserves position, and saving restores the scroll
position and zoom for that case in the same browser tab.
Final downloads use the form code and the client's complete profile name, for example
`i589_Karel_Gonzalez_Duardo.pdf` or `i485_Jose_Manuel_Carrillo_Fernandez.pdf`.
Edition/category suffixes and private storage UUIDs are not included in download names.

## Storage and safety

- Agency corrections are stored separately as JSON in a hidden, non-client-visible
  `_agency_pdf_review` CaseQuestion/CaseAnswer record. No new database table or
  migration is required. The record includes the last saving user/role and UTC time.
- Original client responses are not overwritten by direct PDF edits. English draft
  editing retains its existing translation history. The staff-only CAA category
  selection is saved as agency review metadata.
- Saves require the current document revision. A second session cannot silently
  overwrite an intervening save. Changed client answers or translations invalidate
  old PDF corrections; review displays the new source with a warning and downloading
  is blocked until the current document is reviewed and saved.
- PDF barcodes and digital-signature widgets are not editable controls. This editor
  does not create an electronic signature or submit a form to USCIS.
- Text that cannot fit a fixed PDF field is rejected rather than silently clipped.
  English narratives can be revised in English drafts to regenerate continuations.
  Multiline answers receive explicit word-wrapped printable appearance streams,
  including saved agency corrections, while retaining their complete canonical values.
- Downloading I-485 still requires explicit review confirmation and a filing category.
  Positive PDF disclosures require matching Part 14 page/part/item references and an
  explanation. The legacy non-editor POST contract retains its existing validation.
- Existing Form Filler subscription, role, tenant, case-access and CSRF checks apply.
  PDF/image responses use `Cache-Control: no-store`. Server previews are bounded,
  worker-local and short-lived. No browser request sends document data to a PDF SaaS.

## Translation

The existing consent, restricted eligible fields, budget and translation review
requirements remain in effect. English drafts and original answers are available
in a dialog, not a permanent side panel. Initial automatic translation temporarily
disables editing, preventing a translation response from invalidating edits the
user has just started making. A direct PDF correction changes the reviewed document;
it does not change the client's original Spanish answer.

## Verification

Run `test_managed_pdf_editor.PdfEditorTest`, `test_managed_preview.PreviewTest`,
`test_managed_forms.ManagedFormsTest`, `test_managed_i485.I485CaaTest`,
`test_managed_translation.TranslationTest` and
`test_i485_translation.I485TranslationTest` with the project's test dependencies.
Browser checks should cover both forms, blank fields, checkbox toggles, character
boxes, continuation pages, save/download, continuous scrolling, and desktop/mobile layout.
