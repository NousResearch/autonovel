# Chapters

Use one directory per chapter so candidates and approvals remain separate.

```text
ch01/
  source.md                 # imported or approved prose; immutable once locked
  brief.md                  # approved chapter intention
  provenance.yaml           # source, revision, hash, import decision
  candidates/
    operation-001.md
  diagnostics/
    finding-001.yaml
  lock.yaml                 # present only after explicit author lock
```

Never overwrite `source.md`. A revision creates a candidate. A promotion copies or renames by explicit operation and records the previous hash.
