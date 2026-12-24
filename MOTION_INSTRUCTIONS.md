# Motion Instructions

Eight agency-owned Spanish instruction contents are imported from the user PDFs
into `assets/motion_instructions.json`. The original files are not changed. The
development importer preserves substantive wording, including original typos.
Structural changes clarify the document title by instruction type, replace the numbered blank destination steps with labeled
Court/Judge and OPLA blocks, remove incorrect cross-references to step numbers,
and replace the fixed one-page claim with an actual page X of Y footer.
No AI translation or external service is used.

## Workflow

- The motion form has an instruction-template dropdown. An agency owner can set
  the default in each motion template's edit form. Matching is explicit by ID,
  never inferred from names. No existing default is guessed during deployment.
- No instructions remains an explicit choice. Existing motions may opt in by
  editing the motion and choosing an instruction template.
- Saving creates a separate PDF from the saved judge, court name/address and
  OPLA name/address. The motion PDF and its EOIR attachments are unchanged.
- The saved-motion page has Motion and Instructions tabs, private PNG previews,
  page selection and a separate Download Instructions action.
- Updating destinations or selecting another template generates a new immutable
  PDF revision. Old instruction files retain their original content.
- Editing an instruction template does not silently change old PDFs. Affected
  motions require Update Instructions or a motion save before a new download.
- PDF filenames live under uploads/motion-instructions and are only available
  through the subscription-checked, agency-scoped motion routes. The generic
  uploads route does not authorize this prefix. Responses remain no-store.

## Permissions

Existing Motion Creation access is unchanged: agency owners and agency preparers.
Only agency owners may create/edit instruction templates or set motion-template
instruction defaults. Preparers may select templates and generate/download
instructions for their own agency's motions. Case managers and clients do not
gain Motion Creation access through this addition.

## Deployment

Run the production virtualenv's Python with:

```bash
python tools/deploy_motion_instructions.py --agency-id 1
```

The helper backs up SQLite privately, creates four new tables, and installs only
the eight instruction definitions for the specified agency. It is repeatable and
does not overwrite edited definitions, modify existing motions, set guessed
defaults, send email, or call any API. Reload the Apex web app after deployment.

Generated files are immutable. Deleting a motion removes its selection and
revision metadata using the existing motion-delete workflow; files are retained
outside public routes, consistent with the current upload retention pattern.

## Verification

`tests/test_motion_instructions.py` covers content, all eight PDFs, long-address
pagination, defaults, regeneration, historical-file preservation, agency and
subscription authorization, preparer permissions, and missing-file recovery.
Browser QA must also cover motion creation, automatic selection, instruction
preview/download, template editing, keyboard tabs and mobile layout.
