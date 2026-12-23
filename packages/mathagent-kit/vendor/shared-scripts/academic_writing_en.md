# Academic Writing Guide (English papers)

> **How to use.** This file is split into blocks that start with `## [layer:key]`. The backend assembles the blocks that match this paper's writing profile (genre, research type, discipline) into `WRITING_GUIDE.md` in the workspace root; read that file in full. If `WRITING_GUIDE.md` is missing, read every `[core:…]` block here plus the `[genre:…]` block for your venue, then `research_types.md` (research type) and, for humanities, `humanities_disciplines.md`.
>
> **Scope.** What to write, how to organize it, how to argue. Formatting follows the venue template; sentence-level AI-tell vocabulary is in the De-AI section of `writing_rules.md`.
>
> **Numbers are hints, not targets.** Word counts, page budgets and reference counts below are what to assume when nothing more specific is given; each cites its source. The user's instructions, the venue's call for papers and author guidelines, and an uploaded template override them. Never pad to reach a number and never cut required content to meet one.
>
> This guide merges the former `shared-references/writing-principles.md` and `venue-checklists.md` (which never reached the runtime) with three corrections: no example claims a "first" result, hedging is calibrated to evidence instead of removed, and wording is never inflated to make a contribution look bigger.

## [core:priority] Which rule wins

1. What the user wrote in the requirements or outline.
2. The venue's call for papers, author guide, checklist or uploaded template (`FORMAT_REQUIREMENTS.md`, `VENUE_CFP.md`, the template folder).
3. The writing profile in CLAUDE.md.
4. This guide.
5. Examples inside skills.

When two rules conflict, follow the higher one and say which rule you followed, and why, in the writing report.

## [core:spine] The argument spine: settle five things before drafting

A paper is a short, rigorous, evidence-backed argument organized around one main contribution, not a pile of experiments. The outline (`PAPER_PLAN.md`) must state:

| Element | What it says | Not acceptable |
|---|---|---|
| Problem | One sentence: in what setting, what do we want to find out, and why it matters | "We study X." |
| Gap | Which line of work, under which conditions, leaves what unresolved; name representative work | "Existing work is limited." |
| Contribution | What this paper does, **relative to whom**, along **which dimension** (problem, data, method, explanation, theory), backed by **which evidence** | "We propose a novel method that works better." |
| Evidence | A claims–evidence matrix: every claim maps to a result file, figure/table, or citation | Claims with no pointer, or "clearly" |
| Boundary | Where the conclusions hold and what they do not imply | Omitted, or "future work will explore more" |

- **One-sentence test.** If you cannot write the contribution as "We show that A improves B by X% on C under condition D" or "We identify failure mode E and introduce mechanism F that removes it in setting G", the framing has not converged. Fix the plan before drafting.
- Every section serves the same story. Experiments exist to test the claims, related work positions them, and the discussion bounds them.
- Before drafting, check the five fields in the outline. Do not invent a missing field inside the paper; write it into `OPEN_QUESTIONS.md` and use cautious wording in the text.
- Each claim in the matrix appears in the text next to its evidence. A claim with no evidence is either stated as a hypothesis or removed.

## [core:claims] Calibrate every claim to its evidence

- **Hedge exactly as much as the evidence warrants.** Over-hedging hides real results ("may potentially suggest"); under-hedging overclaims. Reserve "may", "suggests" and "is consistent with" for inference, extrapolation and mechanism; state measured results plainly.
- "Prove" is for mathematical proofs only. Empirical results "show", "indicate" or "support".
- Correlational designs (observational data, cross-sections, self-reports) do not license causal verbs ("causes", "drives", "leads to"). Causal language needs an identification strategy (randomization, instrumental variables, difference-in-differences, regression discontinuity), and the identifying assumptions must be stated.
- "Significant" means statistically significant. Give the test statistic, the exact p-value or a confidence interval nearby. Without a test, use "large" or "clear" and report the number.
- **"First", "novel", "state of the art", "unprecedented", "outperforms all methods".** Use these only when you can name the search scope and date (e.g. "to our knowledge, based on a search of ACL Anthology and arXiv up to September 2026"). Otherwise say what you compared against and on which metric.
- Do not inflate wording to make a contribution sound bigger. If the work combines or extends existing pieces, say so and state what the combination achieves; reviewers punish overclaiming far more than modest phrasing.

## [core:concepts] Concepts, terminology and mathematics

- Define each key concept at first use and keep one name per concept (do not alternate model / network / architecture, or sample / instance / example).
- Replace vague terms with specific ones: "accuracy / F1 / latency" instead of "performance"; "reduces error by 15%" instead of "improves".
- **Mathematics:**
  - State assumptions formally before the theorem.
  - Pair derivations with intuition.
  - Define every symbol at first use, and never reuse a symbol with a different meaning.
  - Tell the reader why an equation matters before presenting it.
- Internal pipeline names, file names and variable shorthands never appear in the paper.

## [core:integrity] Integrity rules (non-negotiable)

- **Numbers** come only from result and data files. Every number in the abstract and conclusion appears in the results.
- **Simulated or synthetic data.** If a dataset is simulated or synthetic, say so in the data or method section and give the generating mechanism: purpose, distributions and parameters, sample size, number of repetitions, random seed, script location. Repeat the disclosure in the abstract and in the affected captions. Do not describe such results as "empirical" or "real-world".
- **Direct quotations and page numbers** come only from sources the user uploaded or the tools retrieved. If a quote cannot be verified, paraphrase it and drop the page number, or cite it as "quoted in".
- **References** come only from tool results or user-provided material; never from memory. "Prior work shows" must be followed by a citation that supports that specific statement.
- **Author-only fields.** Funding numbers, ethics approvals, trial registrations, author contributions (CRediT), competing interests and personal details are "[to be completed by the authors]". The same goes for the anonymity-breaking parts of camera-ready versions.
- **The paper is a finished text for readers.** Do not write notes such as "to be confirmed by the author", and do not mention the user, uploaded material, the workspace, internal file names (user_data, OPEN_QUESTIONS.md, DATA.md) or the search process. Items the author must confirm go only into `OPEN_QUESTIONS.md`; the text states them in cautious final wording. Author-only information uses the bracketed placeholder above. The user's notes on the data or material are not references: cite the original sources they describe, and name a dataset rather than its file path.

## [core:paragraphs] Paragraphs and sentences

- **One paragraph, one job.** The first sentence states the point, the middle supports it, the last sentence reinforces it or hands off to the next paragraph. Do not bury the key sentence in the middle. There is no required sentence count.
- **No bullet lists in body text.** To enumerate, write one framing sentence with inline (i), (ii), (iii); items that need development get their own paragraphs, linked by logic ("Because…", "In contrast…", "Building on this…"). Do not chain paragraphs with "First… Second… Finally…".
- **Sentence clarity** (after Gopen & Swan):
  - Keep subject and verb close.
  - Put context at the start and the important new information at the end.
  - Move from old information to new.
  - Put actions in verbs ("we analyzed", not "we performed an analysis").
  - Replace an ambiguous "this/it" with a noun.
  - Delete low-information fillers: actually, very, basically, essentially, "It is worth noting that", "Notably,", "Importantly,".
- Do not open with a sentence that fits any paper in the field ("In recent years, deep learning has…", "Large language models have achieved remarkable success…").

## [core:figures] Figures, tables and text

- **Cite every figure and table in the text**, and say four things: which claim it supports, the key number, what it is compared with, and what follows from it. Two floats are always separated by text.
- **Figure 1** usually explains the core idea or shows the comparison that justifies the paper. Design it early.
- **Captions** name what is shown, in a short phrase that stays within the compile check's limit for the caption body (about 14 words). What the reader should notice goes in the sentence that cites the figure. Follow the venue template if it requires more.
- **Accessibility:** colorblind-safe palettes, no red–green pairs, readable in grayscale, line styles and markers in addition to color, vector output.
- Data figures come only from real data; schematics show relations, not invented numbers.

## [core:selfcheck] Self-check after drafting

Answer yes or no; fix every "no".

1. Does every contribution state relative to whom, along which dimension, and with which evidence?
2. Is the main contribution clear by the end of the Introduction?
3. Does Related Work compare and position rather than summarize paper by paper?
4. Do the experiments test the stated claims? Are baselines tuned with the same budget? Are runs, variance and its source reported?
5. Does the Discussion (or an equivalent part of Results) give the main finding, a possible mechanism flagged as inference, the comparison with prior work, limitations tied to specific claims, and the implications within the evidence?
6. Is the Conclusion more than a restatement of the abstract or the contributions list?
7. Is every "first", "significant", "prove" and "causes" justified?
8. Does every number in the abstract and conclusion appear in the results?
9. Are quotations, data and author-only fields sourced or marked as pending?
10. Are the venue-required sections present (see the genre block)?

## [section:title] Title

State the specific object and the key idea or finding. Avoid "A Study of…" and "Towards…" unless the venue's style favors them, and avoid hype words. Finalize the title after the results are in. Venue-specific limits are in the genre block.

## [section:abstract] Abstract

- Write it last, from the finished text.
- **ML venues** (five parts, after Farquhar):
  1. what was achieved;
  2. why the problem matters and is hard;
  3. how it was approached;
  4. what evidence supports the claim;
  5. the one number or result to remember.

  Usually 150–250 words in one paragraph (venue rules apply).
- **Journals:** follow the journal. Many use an unstructured single paragraph covering objective, methods, results and conclusions; medicine and some others require structured headings. Some (e.g. IEEE) cap the abstract at about 250 words in one paragraph.
- **Self-containment:** no undefined acronyms, no reliance on citations (except the Nature summary paragraph, see the genre block), and at least one quantitative result when the paper has one.

## [section:keywords] Keywords

Choose terms a reader would search for (object, method, key finding), avoid generic words, and follow the venue's count and vocabulary (e.g. IEEE Index Terms).

## [section:introduction] Introduction

- **Structure** (Create-a-Research-Space):
  1. establish the problem and why it matters now, citing only directly relevant work;
  2. show the gap, i.e. what prior work tried and why it is insufficient;
  3. occupy the gap: what this paper does differently, the key insight, and two to four specific, falsifiable contributions written inline as (i), (ii), (iii).
- **ML conference papers** may preview the headline result in the contribution sentences; the numbers must match the results section exactly.
- **Journals in medicine, the life sciences and most social sciences** do not report the study's results in the Introduction (ICMJE); end with the objective or hypotheses.
- **Length:** in conference papers the Introduction usually fits in about 1–1.5 pages, and the method should start by page 2–3.
- **Roadmap:** an optional one-sentence roadmap is fine at conferences; journals usually omit it.

## [section:thesis_intro] Introduction chapter of a thesis or dissertation

- Order: background and the problem → literature review with critique, organized by theme rather than by country or year → research questions, objectives and scope → methods and the overall research design → contributions (as confirmed by the author; otherwise state them in cautious final wording, list them in `OPEN_QUESTIONS.md`, and add no note about confirmation to the text) → thesis structure.
- Every theme in the review ends with what remains unresolved; the last part of the review leads directly to the thesis's research questions.
- The introduction only surveys; a full literature review belongs in a dedicated chapter when the field needs one.

## [section:literature] Related work

- Organize by method family or research question, not paper by paper.
- Coverage: name representative work for every line of research the paper directly engages (problem, method, data or object). Search in English and, where the field has them, in other languages. If several query variants still return nothing for a direction, record what was searched in `OPEN_QUESTIONS.md` instead of claiming that little work exists. Paper counts are not a target, but a related-work section too thin to support the stated gap means the search is not finished.
- For each group, state what it achieves, where it falls short for the problem at hand, and how this paper differs. Name the closest work explicitly and compare honestly.
- Do not cite only work you outperform, and do not omit strong competing approaches. A comparison table helps when several dimensions matter.
- Citations must come from verified sources; "[VERIFY]" entries are pending, not final.

## [section:hypotheses] Theory and hypotheses (empirical papers)

Derive the mechanism first, then state H1, H2, … so that each follows from the derivation. Keep variable names consistent, and test every hypothesis in the results, reporting supported, partially supported or not supported.

## [section:methods] Method

- Describe the method so that a peer could reproduce it: formal problem definition, notation, algorithm or model, design choices and why they were made, complexity where relevant.
- Report only what was fixed before the study; what was learned during the study belongs in the results.
- The reporting depth for each research type (experiments, algorithms, simulation, clinical, econometric, survey, qualitative, theoretical) is in `research_types.md`.

## [section:results] Experiments and results

- **Setup:**
  - datasets and splits;
  - metrics;
  - baselines and how they were tuned (same tuning budget as the proposed method);
  - how hyperparameters were selected;
  - number of runs and the source of variance (seeds, splits, initialization);
  - compute (hardware, time).
- **Order:** main result first, then comparisons, then ablations that attribute the gain to specific components, then analysis and failure cases.
- **Reporting:** report means with variability (standard deviation or confidence intervals), state which one the error bars show, and never report only the best run. Report negative results honestly.
- In the text, state the point a table supports and its key numbers instead of reciting every cell. Interpretation length follows the information, not a fixed number of paragraphs.

## [section:discussion] Discussion

1. One-sentence summary of the main finding.
2. Possible mechanism, flagged as inference.
3. Agreement and disagreement with prior work, with citations.
4. Limitations tied to the specific claims they affect.
5. Implications within the evidence.

Separate statistical from practical significance. In conference papers this content may live in an analysis subsection plus a dedicated Limitations section.

## [section:conclusion] Conclusion

- State the overall conclusion and what it implies. **Do not restate the abstract or rephrase the contribution list.**
- Mention the most important limitation and a concrete next step.
- Introduce no new results.

## [section:contributions] Contributions

Each contribution names the reference point (which prior work or which setting), the dimension, and the evidence (section, table or figure). Avoid counting contributions for their own sake: two solid ones beat four thin ones.

## [section:limitations] Limitations

- Write a dedicated section where the venue expects one: ACL Rolling Review desk-rejects papers without it, and the NeurIPS checklist asks for it.
- Name which assumption or data constraint limits which claim, and what would be needed to remove it. Generic statements ("more experiments are needed") do not count.

## [section:acknowledgments] Acknowledgments and statements

- **Anonymous submissions** carry no acknowledgments, grant numbers, or self-identifying links. Refer to your own prior work in the third person.
- Provide the statements the venue requires (see the genre block) with author-only content left as "[to be completed by the authors]": impact statement, ethics, reproducibility, data and code availability, LLM-use disclosure, CRediT, funding, competing interests.
- AI tools are never authors. Their use is disclosed where the venue asks.

## [section:appendix] Appendix

Proofs, extra experiments, implementation details, dataset documentation. The main paper must stand on its own: the core results and the claims they support stay in the body.

## [genre:ml_conf] Machine-learning conference paper (ICLR, NeurIPS, ICML, ACL, CVPR …)

- **Skeleton:** Introduction → Related Work → Method → Experiments (setup, main results, ablations, analysis) → Limitations (dedicated section) → Conclusion; required statements per venue; appendix.
- **Venue specifics** (2026 rules, check the current call; page counts are main-body references only):

| Venue | Main body (reference) | Required beyond the main body |
|---|---|---|
| NeurIPS | 9 pages | Paper Checklist (mandatory; removing it leads to desk rejection) |
| ICML | 8 pages | Impact Statement (main track) |
| ICLR | 9 pages | Reproducibility and ethics statements recommended; a dedicated section if LLMs contributed substantially |
| ACL ARR | 8 pages (long), 4 pages (short) | Limitations section (missing it leads to desk rejection) |
| CVPR | 8 pages | — |

- **Double-blind:** anonymize the PDF, code links and acknowledgments.
- **Common failures:** claims in the abstract larger than the evidence; untuned baselines; single-run results; missing limitations; contribution bullets that cannot be falsified.

## [genre:conf_en] Conference paper outside the ML venues (IEEE, Springer LNCS and similar)

- **Skeleton:** Introduction → Related Work → Method (or System Design) → Experiments or Evaluation → Discussion and Limitations → Conclusion; references; an appendix only if the venue allows it.
- **Venue specifics:**
  - follow the venue template for the page budget (references are often counted), the abstract limit (IEEE commonly about 150–250 words) and the keywords or Index Terms;
  - review mode: double-blind only when the call for papers says so;
  - Springer LNCS papers usually need a "Disclosure of Interests" statement in the final version.
- **Evaluation:** report setups, baselines and repeated runs as in `research_types.md`, even when the page budget is tight; move secondary results to an appendix or technical report rather than dropping the variance.
- **Common failures:** a contribution list that restates the method; an evaluation without a baseline; a conclusion that repeats the abstract.

## [genre:journal_en] English-language journal article

- **Skeleton:** IMRaD (Introduction, Methods, Results, Discussion) plus Conclusion, unless the journal uses another structure. Methods can be placed after the Discussion in some journals.
- **Journal specifics:**
  - follow the journal's abstract format (structured or not) and word limit;
  - IEEE caps the abstract at about 250 words in one paragraph and puts funding in a first-page footnote rather than the acknowledgments;
  - Elsevier asks for Highlights (3–5 bullet points, each at most 85 characters) and a CRediT author statement;
  - data availability, code availability (when custom code is central), funding, competing interests (even when none), ethics and generative-AI declarations are commonly required. All of these are author-provided.
- Field norms for the research design are in `research_types.md`; for medicine, follow the reporting guideline for the study design.

## [genre:nature] Nature-style article (Nature)

- **Summary paragraph:** about 200 words or fewer, referenced, written for readers outside the field: basic introduction → background → "Here we show…" → implications.
- **Main text:** about 2,500 words with 4 display items (6-page article), or about 4,300 words with 5–6 display items (8-page article). Results are written under subheadings in the past tense, usually one figure per subsection, followed by a Discussion that widens back to the field.
- **Methods:** placed after the main text, online only, usually up to about 3,000 words.
- **Limits:** about 50 main-text references at most; figure legends under about 250–300 words; Extended Data up to 10 items; title about 75 characters or fewer. All limits are upper bounds, not targets.
- **Statements:** a Reporting Summary is required for life, behavioural and ecological sciences; data and code availability, author contributions, competing interests. Author-provided content stays "[to be completed by the authors]".
- **Core scientific argument:** the main claims follow the user-confirmed claims or the claims ledger. Do not invent a new headline result.

## [genre:nc] Nature Communications article

- Abstract up to 200 words, unreferenced.
- Main text up to about 5,000 words; title up to about 15 words.
- Methods under 3,000 words; each figure legend up to 350 words.
- About 70 references at most; up to 10 display items (at most 4 when the main text is under 2,000 words).
- No footnotes.
- Otherwise follow the Nature block above for structure and statements.
