# Release

A release candidate is built only from an explicit ordered chapter manifest whose revisions are approved or locked.

Validate:
- every listed chapter exists and its hash matches
- no chapter is missing, duplicated, or out of order
- metadata matches the approved project identity
- typesetting/export completed successfully
- proofing and accessibility checks have reports
- output artifacts point back to source revisions
- author has explicitly approved release

A failed or partial export is not a release and must not advance project state.
