# Release

A release candidate is built only from an explicit ordered chapter manifest of **locked** chapters. The command layer requires a separate author approval before a draft may be locked, and a separate author approval before a proposed release candidate becomes `author-approved`.

Before creating a candidate, the author records the intended full ordered chapter set in the project-configured `release.expected_chapter_manifest`. The JSON manifest contains its `project_id` and ordered `{path, sha256}` chapter entries. Candidate membership and order must match it exactly.

Validate:
- every listed chapter exists and its hash matches
- no chapter is missing, duplicated, or out of order
- metadata matches the approved project identity
- author has explicitly approved release through `approve-release`

Typesetting/export, proofing, accessibility, packaging, and distribution require separately implemented release checks. They are not validated by this minimal candidate-manifest governance gate.

A failed or partial export is not a release and must not advance project state.
