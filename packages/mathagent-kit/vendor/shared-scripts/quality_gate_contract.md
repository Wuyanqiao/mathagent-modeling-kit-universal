# Evidence-based quality checks and bounded repair

Use the current step's authorized artifacts and active source tree. Stale drafts,
unused figures, comments and illustrative code do not describe the final paper.
This contract takes precedence over legacy size, sentence-count and repeated-check
examples. Do not reinterpret a stylistic preference as mathematical evidence.

When checking a competition manuscript, pass `--source-format markdown` for Word
or `--source-format latex` for PDF to `modeling_tex_policy.py`,
`abstract_emphasis_check.py`, `human_paper_style_check.py` and `ai_tell_check.py`.
Do not assess a leftover manuscript in the other format. The runtime provides
this selection automatically; manual checks must use the same active format.

## Three outcomes

- **Verified failure**: a missing/corrupt required artifact, a concrete data contradiction,
  an unsatisfied capability with runtime evidence, a real missing glyph or substantial
  overflow, a required single-page abstract on multiple pages, or a stale final PDF snapshot.
  Report the file/location, expected condition and observation; fix only that scope.
- **Needs evidence / advisory**: algorithm keywords not found, a derived number absent
  from raw JSON, an unknown static expression, unusually many/few formulas, prose style,
  short captions, compact layouts, directory/numbering preferences, or an unlogged reference. Investigate during the
  existing relevant review. Do not call it proven correct, fabricated, or a hard failure
  solely from these proxies. Keep uncertainty explicit; do not alter correct results.
- **Check unavailable**: missing dependency, parser crash, timeout, network restriction.
  Preserve the artifact and diagnostic. Restore the checking environment, not the paper.
  Do not independently repeat a paid generation call for this condition.

## Semantic review and freshness

A textual DATA_CHECK_PASSED / MODELING_OK / METHOD_CHECK marker is not fresh proof.
Review calculations against actual data, including rounding, units and derived formulas.
Write an acknowledgment only after review, then record the current file fingerprint with
the runtime-provided paper_data_check.py --mode pdf|docx|table --workspace . --record-review.
Never write a receipt manually. Unchanged verified snapshots can reuse the review;
changes to the relevant source, data or checker invalidate it. Legacy markers receive
one focused confirmation, not repeated full-stage regeneration. Missing provenance
requires explanation or verification, not deleting genuine derived results.

## Stage ownership

Modeling: mathematical meaning, assumptions, variables and per-question capabilities.
Code: actual implementation, reproducibility, feasibility and result evidence.
Figures: generated artifact readability, contrast, bounds and relevant data.
Writing: chapter content and lightweight source checks; no repeated full compilation.
Final compilation/export: final pages, fonts, missing glyphs, image readability,
abstract pagination and file-bound report. After any late repair, recheck the final artifacts.

For paper writing and final export, retain genuine method/result emphasis. Missing
substantive methods/results and broken math need scoped repair; do not delete
existing emphasis or mathematical content to make a checker pass. Missing bold
formatting by itself, estimated word targets, bold-span quotas, minimum page fullness and prose punctuation are
editorial advice, not independent reasons to fail a step. Apply safe improvements
during the current edit; remaining WARN-only suggestions may proceed with a note.
Do not start another paid review merely to eliminate every WARN.

A missing or stale PDF needs compilation of the current source first, not a rewritten
abstract or rerun model/figures. Validate the rebuilt file before completion. If the
source changes during compilation, preserve the previous output and report the
version conflict. Never touch file timestamps to pretend an old PDF is current.

When the runtime supplies a one-time data-review acknowledgment path and token,
write only that independent file after actual review. The runtime binds it to the
source/data fingerprint. Do not append DATA_CHECK_PASSED to an already compiled
paper. Legacy source markers, when requested, must precede final compilation.

The same ownership applies to collaborative and automatic full steps. A focused
request keeps its authorized scope; it must not trigger an unrelated whole-stage run.
Do not recreate facts/capability/figure checks inside a writing session. Read existing
verified evidence; if it exposes a real upstream defect, report it with its scope.

## Receipts and bounded validation

- Exit codes are checker-specific, not a universal permission to redraw or
  skip. For `figure_pdf_quality_check.py`, 0 means the available checks passed,
  1 reports determined defects, and 2 reports unavailable required checking
  conditions (which may coexist with defects). Keep both diagnostics. On 2 or
  `[CHECK_UNAVAILABLE]`, do not redraw unrelated figures or rewrite the paper;
  let the runtime restore/recheck the environment. Never generalize exit 2/3
  from another program into success. Only explicitly advisory findings may
  proceed without a passed check; real defects and required unknowns remain.

- Structured task_notification.status and task_updated.patch.status are terminal
  receipts. A model result is the end of a turn, not proof that background work or
  product checks passed. A task that failed and was genuinely repaired is different
  from a task whose outcome is still unknown. Never invent a receipt from prose.
- Use existing validation scripts, not a new giant all-number/all-code audit for
  every run. Follow the current checklist. Distinguish rounded displays, exact
  calculations, units, derived quantities and extreme floating-point values.
- A short main.tex that includes complete chapters is valid. Source-file count,
  byte count, assumption count, paragraph length and formula count alone are not
  grounds to pad or rewrite. Check active included content and actual capabilities.
- Repeated question headings in analysis and model chapters belong to one question.
  Evaluate their combined content and real cross-references. Valid inline relations,
  alternative optimization notation, hypothesis labels and subsection numbering are
  not proof of missing mathematics. Prefer numbered displays for substantial models,
  but do not launch paid rewrites solely to satisfy lexical recognition or a title.
- A figure/table may be explained before, after, or in a referenced discussion;
  related figures may share an explanation. Do not force 120 characters between
  every pair. Missing substantive interpretation is reviewed in context.
- Keep detailed failed/unavailable check results when updating a final PDF snapshot.
  Hash/page-count consistency alone never means the paper passed all checks.
- On check unavailable, preserve files and stop paid content repair. Restore the
  checker or dependency and rerun only the affected check. Do not suppress the
  diagnostic or mark an unverified required check as passed.
- Only the runtime may classify a specifically optional editorial check as
  nonblocking when unavailable. Preserve that diagnostic; do not generalize this
  to core content, output structure, licensing, unknown checkers or execution receipts.
- A repair process timeout is an unfinished operation, not evidence that the paper
  failed its quality checks. Preserve the last artifacts and execution diagnostics;
  follow the runtime's bounded recovery/pause outcome. Never invent success or
  start duplicate commands whose previous completion is still unknown.

Batch related corrections. Do not run the same checker twice on unchanged files in one
review round. Use the workflow's existing bounded retry budget; an unchanged failure
after a focused repair needs a clear diagnostic, not an independent infinite loop.
