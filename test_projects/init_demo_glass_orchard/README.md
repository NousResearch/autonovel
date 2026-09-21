# Author OS Template

A reusable, author-led operating template for developing fantasy, science-fiction, and other novels with AI assistance.

This directory is **story-neutral**. It contains no Beast Tide canon, no inherited protagonist, no genre-specific ban list, and no approved prose. It is a reusable factory template with separate factory, author, optional series, and book scopes. Create one project copy per series or standalone novel; keep the factory layer unchanged.

## Design contract

The author owns premise, culture, voice, canon, structure, exceptions, acceptance, lock, and release. Agents may propose, diagnose, transform approved text within scope, and run mechanical checks. They may not silently promote a proposal, rewrite canon, overwrite approved prose, or declare a book finished because a score improved.

## Lifecycle

```text
idea
  -> foundation proposal
  -> author-approved foundation
  -> chapter brief approved
  -> draft candidate
  -> diagnostics
  -> approved revision scope
  -> revision candidate
  -> author review
  -> locked chapter
  -> release candidate
  -> author release approval
```

A project can enter at `existing_manuscript` when chapters already exist. Existing chapters must receive provenance and approval status; the system must not invent a history of approvals.

## Create a novel project

1. Copy this directory to a separate project workspace.
2. Fill `project.yaml` with identity, genre, chapter count, and provider settings.
3. Replace the blank templates in `project/` with author decisions.
4. Build the authority manifest before importing prose.
5. Run read-only inventory and reconciliation.
6. Approve foundation documents before drafting.

Suggested commands:

```text
python author_os.py init --title "My Novel" --genre fantasy --author "Author Name" --destination projects/my-novel
python author_os.py validate projects/my-novel
python author_os.py inventory projects/my-novel
python author_os.py inventory projects/my-novel --record-hashes
python author_os.py build-context projects/my-novel --pack foundation
python author_os.py run-diagnostic projects/my-novel --id diag-001 --lane editorial --target chapters/ch01/scene-01.md --report diagnostics/diag-001.md --provider provider-name --model model-name --parameters-json '{}'
python author_os.py export-obsidian projects/my-novel --note path/to/Project\ Hub.md
```

`inventory --record-hashes` is an explicit state-changing reconciliation step: it records the current SHA-256 of every authority source in `authority-manifest.yaml`. After an existing project is reconciled, later validation fails closed if any recorded source changes. Do not record hashes until the author has confirmed the source set and versions.

For an existing manuscript, first copy files into the project without overwriting anything, assign each source and chapter a stable manifest ID, record provenance and approval status as known (use `unknown` when unavailable), then run `validate`, `inventory`, and an explicit author review. Historical approvals must never be inferred from file age or filenames. Every diagnostic must have a project-relative target, context manifest, report, operation ID, provider, model, parameters, and hashes before validation accepts it.

`run-diagnostic` registers an externally-produced report; it does not silently generate or apply prose. `register-diagnostic` remains an equivalent compatibility alias.

## Directory contract

```text
author_os_template/
  README.md
  factory.yaml                  # reusable factory policy and operation contract
  project.yaml                  # book/project-specific configuration
  authority-manifest.yaml       # source roles and supersession
  context-packs.yaml            # task-specific loading rules
  author/
    author-profile.md           # durable author preferences, not immutable laws
  series/                       # optional shared world and long-arc scope
    series-bible.md
    continuity-bible.md
  catalog/
    idea-inbox.md
  genre-packs/                  # optional advisory genre/format modules
    README.md
    genre-pack-template.md
  project/
    brief.md                    # premise and reader promise
    voice-profile.md            # positive identity, examples, exceptions
    world.md                    # world/speculative setting
    characters.md               # cast, arcs, relationships
    outline.md                  # structure and chapter intentions
    canon.md                    # source-linked facts
    mystery-ledger.md           # plants, reader knowledge, payoffs
    state.md                    # entering/exiting chapter state
    culture-and-sensitivity.md  # project-specific cultural authority
    failure-modes.md            # observed project-specific drift
  schemas/
    finding.schema.yaml         # evidence-bearing diagnostic shape
    operation.schema.yaml       # reproducibility and approval receipt shape
  state/
    state.json                  # resumable lifecycle state
  operations/
    README.md                   # operation receipt contract
  chapters/
    README.md                   # version/provenance rules
  diagnostics/
    README.md                   # reviewer output contract
  candidates/
    README.md                   # immutable candidate rules
  release/
    README.md                   # approved-manifest release rules
```

## What is reusable versus project-specific

Reusable factory: lifecycle, provenance, approval gates, context assembly, deterministic checks, dependency invalidation, review records, release validation, and provider adapters.

Author scope: durable craft preferences, protected effects, feedback contract, exemplars, and recurring warnings. These remain editable preferences, not immutable laws.

Series scope: shared world, cosmology, culture, continuity, institutions, recurring cast, and long arcs. Optional for standalone novels.

Book/project scope: premise, reader promise, genre choices, voice, world additions, characters, mystery, structure, state, exceptions, and failure modes.

Never put project-specific bans, narrator vocabulary, cultural assumptions, or protagonist facts in reusable factory defaults.

## Acceptance principles

- A missing or failed operation stops advancement.
- A score is evidence, never an approval.
- Every finding cites an exact source revision and passage.
- `CUT`, `REWRITE`, `KEEP`, and `AUTHOR_DECISION` are different actions.
- Reader and model feedback are not interchangeable.
- A known exception is recorded explicitly; it is not labelled `CLEAN`.
- Approved source files are immutable. Reopening a lock requires a reason and invalidates dependent caches.
- Planned story and as-written story are separate records.

## Non-goals

This template does not promise bestseller status, replace human readers, discover the author's voice from an arbitrary AI draft, or autonomously decide when a novel is finished.
