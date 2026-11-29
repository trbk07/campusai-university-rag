# Canonical repository

Commit and push this project to `https://github.com/trbk07/campusai-university-rag`.
Use `origin` for that repository. The historical financial-report repository
must not receive project pushes; its legacy remote is fetch-only.

# Project roadmap

Write repository-facing documentation, reports, release notes, and GitHub
metadata in English. Preserve original evidence, source text, and Vietnamese
admissions interface copy where their wording is part of the product or audit.

Keep `plan.md` at the repository root and tracked in Git throughout the project.
Consult it for the project roadmap and keep references to it current.
Do not move, rename, delete or exclude it during cleanup or restructuring.
The project owner will delete it themselves after the project is complete.

# Cleanup

After each task or phase, delete temporary files, abandoned drafts and generated
outputs that are no longer needed by the project or phase. Check references and
artifact bindings first. Retain source, configuration, tests and evidence needed
to reproduce or audit a result, including historical baseline artifacts.

# Web test evidence and video retention

For subsequent live web tests and accuracy measurements, retain actual browser
session video together with screenshots and trace evidence in the report. Keep
video files local and excluded from Git. After delivering the report, ask the
owner whether they have reviewed the video; delete videos only after the owner
explicitly confirms review. Keep compact results, recording metadata and audit
evidence after authorized video cleanup.

# Evaluation question reuse

The owner has locked previously attempted evaluation questions, including PASS,
FAIL, provider-error and interrupted attempts. Do not automatically resend them
or start another full Golden100 repetition. Check `question_lock_registry` in
`evaluation/results/campusai_100_remediation_20261103/results.json` and retained
attempt journals before any new live evaluation request. Review saved answers
offline; use genuinely unasked questions for further live checks. Do not combine
predictions from different candidates into a new accuracy score. An existing
question can be sent again only if the owner explicitly changes this instruction.

# Final Quality Recovery & Public Release guardrails

The owner-approved recovery phase is governed by root `plan.md` section 9 and
the following requirements:

- Optimize the real UET admissions experience. Prefer the smallest maintainable
  solution, challenge existing architecture, and remove complexity only when
  rollback and measurements support the change.
- Diagnose the failing layer before changing code: source coverage, retrieval,
  context/evidence packing, generation, completeness, abstention, validation,
  provider transport, or deployment. Every material experiment records its
  baseline, hypothesis, fixed cohort and rubric, result, error analysis, and
  keep/reject decision.
- Answers should be natural, direct, complete, and useful. Keep essential source,
  year, programme, number, condition, privacy, and citation checks; do not weaken
  grounding or citation integrity to raise answer rate.
- Preserve the UET undergraduate-admissions scope and approved interface.
  Learn from SEAS, ViettelPay Chatbot, and other credible projects only where
  their demonstrated methods fit this product. Avoid unrelated features,
  unproven heuristics, new frameworks, and unnecessary retrieval/ingestion work.
- Preserve source snapshots, Git identity, all historical results and journals,
  normalized question locks, and held-out isolation. Check the registry and all
  retained journals before each live cohort. Never replay a locked question,
  edit frozen gold after seeing outputs, tune on held-out data, cherry-pick, or
  pool scores from different candidates. Compare fresh, predeclared cohorts
  under equivalent distributions and a common rubric; call comparisons paired
  only when questions were validly paired.
- Hard limits for this phase: 20 effort-hours, three evidence-backed technical
  groups, 60 new native development turns, and two verified free-tier generation
  configurations including baseline. Count failed, refused, interrupted, and
  provider-error attempts. Do not extend the allowance automatically.
- AI quality/local product and public hosting are independent workstreams.
  Continue useful local work while hosting is unavailable. Use only lawful
  no-cost capacity and verified quotas; do not activate paid plans/trials,
  exceed quota, create accounts without authority, expose credentials, or use a
  static preview/fixture as proof of real inference.
- Reuse proven code, isolate rollback candidates, and remove legacy runtime
  paths only when evidence shows a product benefit. Keep `plan.md` tracked and
  update it after each verified milestone.
- Report evidence and limitations honestly. `DONE` requires every acceptance
  gate, a secure public HTTPS website performing real inference, and complete
  documentation; tests, code, or a planned URL alone are insufficient.
