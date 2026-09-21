# Factory decision gate

Use this directory only for reusable Factory changes: lifecycle tooling, provenance, context assembly, deterministic diagnostics, schemas, validation, or release checks. Do not use it to decide Book canon, voice, culture, prose, or release.

Before implementing a non-trivial Factory change:

1. Copy the required headings below into a project-relative Markdown brief.
2. State the observed problem, smallest viable change, alternatives, explicit exclusions, verification criteria, and rollback path.
3. Register it as a proposal with every affected Factory artifact and its pre-change hash:

```text
python author_os.py register-factory-decision PROJECT --id factory-change-001 --brief factory-decisions/factory-change-001.md --artifact factory.yaml
```

4. The author records approval or rejection. Approval authorises implementation; it does not itself modify Factory files.

```text
python author_os.py decide-factory-change PROJECT --id factory-change-001 --status approved --approval-reference decision-factory-001
```

5. After the approved change and its stated verification, hash-bind the changed artifacts. Validation rejects a changed registered Factory artifact until this step succeeds.

```text
python author_os.py complete-factory-change PROJECT --id factory-change-001
```

Required headings:

```markdown
# Concise change name

## Problem and evidence

## Smallest viable change

## Alternatives considered

## Explicit exclusions

## Verification and acceptance criteria

## Rollback path
```

Every claimed benefit must be tested through the stated verification path. A rejected or superseded brief remains an audit record; do not silently replace it.
