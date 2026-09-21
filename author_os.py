#!/usr/bin/env python3
"""Small, deterministic command layer for an Author OS project."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

import yaml


class ProjectError(Exception):
    """A project failed a deterministic validation check."""


FACTORY_DECISION_HEADINGS = (
    "## Problem and evidence",
    "## Smallest viable change",
    "## Alternatives considered",
    "## Explicit exclusions",
    "## Verification and acceptance criteria",
    "## Rollback path",
)
FACTORY_BASELINE_VERSION = 4
FACTORY_REPOSITORY_ARTIFACTS = frozenset({
    ".github/workflows/author-os.yml",
    "author_os.py",
    "author_os_template/README.md",
    "author_os_template/agent-lanes.yaml",
    "author_os_template/authority-manifest.yaml",
    "author_os_template/context-packs.yaml",
    "author_os_template/factory.yaml",
    "author_os_template/project.yaml",
    "author_os_template/release/README.md",
    "author_os_template/schemas/finding.schema.yaml",
    "author_os_template/schemas/operation.schema.yaml",
    "author_os_template/state/state.json",
    "pyproject.toml",
    "tests/test_author_os_cli.py",
    "uv.lock",
})


def completion_evidence() -> dict:
    """Return the deterministic registration checks shared by operation receipts."""
    return {
        "verifier": "deterministic",
        "checks": ["required input and output artifacts exist", "recorded artifact hashes match at registration"],
        "observed_results": ["all required artifacts existed", "all recorded hashes matched at registration"],
    }


def validate_completion_evidence(operation_id: str, evidence: object) -> None:
    if not isinstance(evidence, dict):
        raise ProjectError(f"missing completion evidence: {operation_id}")
    if evidence.get("verifier") not in {"deterministic", "independent-reviewer", "author"}:
        raise ProjectError(f"invalid completion evidence verifier: {operation_id}")
    for field in ("checks", "observed_results"):
        values = evidence.get(field)
        if not isinstance(values, list) or not values or any(not isinstance(value, str) or not value.strip() for value in values):
            raise ProjectError(f"invalid completion evidence {field}: {operation_id}")


def load_yaml(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as handle:
            value = yaml.safe_load(handle)
    except FileNotFoundError as exc:
        raise ProjectError(f"missing: {path.relative_to(path.parent.parent)}") from exc
    except yaml.YAMLError as exc:
        raise ProjectError(f"invalid YAML: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ProjectError(f"invalid mapping: {path}")
    return value


def load_project(root: Path) -> tuple[dict, dict, dict]:
    project = load_yaml(root / "project.yaml")
    manifest = load_yaml(root / "authority-manifest.yaml")
    try:
        state = json.loads((root / "state" / "state.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ProjectError(f"missing: {root / 'state/state.json'}") from exc
    except json.JSONDecodeError as exc:
        raise ProjectError(f"invalid JSON: {root / 'state/state.json'}: {exc}") from exc
    return project, manifest, state


def validate(root: Path) -> tuple[dict, dict, dict]:
    project, manifest, state = load_project(root)
    project_id = project.get("project_id")
    if not project_id:
        raise ProjectError("missing project_id in project.yaml")
    if project.get("execution_mode", "author-led") not in {"author-led", "sandbox"}:
        raise ProjectError("invalid project execution mode")
    for label, document in (("authority-manifest.yaml", manifest), ("state/state.json", state)):
        if document.get("project_id") != project_id:
            raise ProjectError(f"project_id mismatch: {label}")

    if not isinstance(manifest.get("sources"), list):
        raise ProjectError("authority-manifest.yaml sources must be a list")
    manifest_ids = set()
    for collection_name, collection in (("source", manifest["sources"]), ("chapter", manifest.get("chapters", []))):
        if not isinstance(collection, list):
            raise ProjectError(f"authority manifest {collection_name}s must be a list")
        ids = []
        for item in collection:
            if not isinstance(item, dict) or not item.get("id"):
                raise ProjectError(f"invalid {collection_name} entry")
            if item["id"] in ids:
                raise ProjectError(f"duplicate {collection_name} id: {item['id']}")
            if item["id"] in manifest_ids:
                raise ProjectError(f"duplicate project id: {item['id']}")
            ids.append(item["id"])
            manifest_ids.add(item["id"])

    required_paths = {project.get("author_profile", "")}
    required_paths.update(path for path in project.get("profiles", {}).values() if path)
    missing = []
    for relative in required_paths:
        path = project_path(root, relative, "project profile")
        if not path.is_file():
            missing.append(str(path))
    for entry in manifest["sources"]:
        path = project_path(root, entry.get("path", ""), "authority source")
        if not path.is_file():
            missing.append(str(path))
        expected_source_hash = entry.get("sha256")
        if expected_source_hash and path.is_file() and sha256(path) != expected_source_hash:
            raise ProjectError(f"authority source hash mismatch: {entry.get('path')}")
    if missing:
        for path in missing:
            print(f"missing: {path}")
        raise ProjectError(f"{len(missing)} required path(s) missing")
    for chapter in manifest.get("chapters", []):
        chapter_path = project_path(root, chapter.get("path", ""), "chapter")
        if not chapter_path.is_file():
            raise ProjectError(f"missing chapter: {chapter.get('path')}")
        expected_hash = chapter.get("sha256")
        if expected_hash and sha256(chapter_path) != expected_hash:
            raise ProjectError(f"hash mismatch: {chapter.get('path')}")
    state_chapters = state.get("chapters", [])
    if not isinstance(state_chapters, list):
        raise ProjectError("state chapters must be a list")
    state_chapter_ids = set()
    lifecycle_approval_references = set()
    for chapter in state_chapters:
        if not isinstance(chapter, dict) or not chapter.get("id"):
            raise ProjectError("state chapter entry must have an id")
        if chapter["id"] in state_chapter_ids:
            raise ProjectError(f"duplicate chapter id: {chapter['id']}")
        state_chapter_ids.add(chapter["id"])
        if chapter.get("status") in {"author-approved", "locked"}:
            matching_manifest = next((item for item in manifest.get("chapters", []) if item.get("path") == chapter.get("path")), None)
            if not matching_manifest or matching_manifest.get("status") != chapter.get("status"):
                raise ProjectError(f"chapter lifecycle status mismatch: {chapter['id']}")
            for prefix in ("approval",) if chapter.get("status") == "author-approved" else ("approval", "lock"):
                reference = chapter.get(f"{prefix}_reference")
                reference_hash = chapter.get(f"{prefix}_reference_sha256")
                manifest_reference = matching_manifest.get(f"{prefix}_reference")
                manifest_hash = matching_manifest.get(f"{prefix}_reference_sha256")
                if not reference or not reference_hash or reference != manifest_reference or reference_hash != manifest_hash:
                    raise ProjectError(f"chapter {prefix} reference mismatch: {chapter['id']}")
                approval_artifact(root, reference, reference_hash)
                if reference in lifecycle_approval_references:
                    raise ProjectError("duplicate lifecycle approval reference")
                lifecycle_approval_references.add(reference)
    ideas = state.get("ideas", [])
    if not isinstance(ideas, list):
        raise ProjectError("ideas must be a list")
    idea_ids = set()
    for idea in ideas:
        idea_id = idea.get("id") if isinstance(idea, dict) else None
        if not idea_id or idea_id in idea_ids:
            raise ProjectError(f"invalid or duplicate idea id: {idea_id}")
        idea_ids.add(idea_id)
        proposal_path = project_path(root, idea.get("proposal", ""), "idea proposal")
        if not proposal_path.is_file():
            raise ProjectError(f"missing idea proposal: {idea.get('proposal')}")
        if sha256(proposal_path) != idea.get("proposal_sha256"):
            raise ProjectError(f"idea proposal hash mismatch: {idea_id}")
        if idea.get("status") not in {"proposed", "approved", "rejected"}:
            raise ProjectError(f"invalid idea status: {idea_id}")
        if idea.get("status") != "proposed" and not idea.get("approval_reference"):
            raise ProjectError(f"idea decision missing approval reference: {idea_id}")
    for collection, label in (("worldbuilding", "worldbuilding proposal"),):
        records = state.get(collection, [])
        if not isinstance(records, list):
            raise ProjectError(f"{collection} must be a list")
        ids = set()
        for record in records:
            record_id = record.get("id") if isinstance(record, dict) else None
            if not record_id or record_id in ids:
                raise ProjectError(f"invalid or duplicate {collection} id: {record_id}")
            ids.add(record_id)
            path = project_path(root, record.get("proposal", ""), label)
            if not path.is_file() or sha256(path) != record.get("proposal_sha256"):
                raise ProjectError(f"{collection} proposal hash mismatch: {record_id}")
            if record.get("status") != "proposed":
                raise ProjectError(f"invalid {collection} status: {record_id}")
    for collection, source_key, output_key in (("audience_hypotheses", "input", "report"), ("story_anatomy", "source", "report"), ("chapter_contexts", "chapter", "context"), ("scene_indexes", "chapter", "index")):
        records = state.get(collection, [])
        if not isinstance(records, list):
            raise ProjectError(f"{collection} must be a list")
        ids = set()
        for record in records:
            record_id = record.get("id") if isinstance(record, dict) else None
            if not record_id or record_id in ids:
                raise ProjectError(f"invalid or duplicate {collection} id: {record_id}")
            ids.add(record_id)
            for key in (source_key, output_key):
                path = project_path(root, record.get(key, ""), f"{collection} {key}")
                if not path.is_file() or sha256(path) != record.get(f"{key}_sha256"):
                    readable_collection = collection.replace("_", " ")
                    raise ProjectError(f"{readable_collection} {key} hash mismatch: {record_id}")
            if record.get("status") != "proposed":
                raise ProjectError(f"invalid {collection} status: {record_id}")
    mechanical_lints = state.get("mechanical_lints", [])
    if not isinstance(mechanical_lints, list):
        raise ProjectError("mechanical lints must be a list")
    lint_ids = set()
    for record in mechanical_lints:
        record_id = record.get("id") if isinstance(record, dict) else None
        if not record_id or record_id in lint_ids:
            raise ProjectError(f"invalid or duplicate mechanical lint id: {record_id}")
        lint_ids.add(record_id)
        for key in ("target", "controls", "report"):
            path = project_path(root, record.get(key, ""), f"mechanical lint {key}")
            if not path.is_file() or sha256(path) != record.get(f"{key}_sha256"):
                raise ProjectError(f"mechanical lints {key} hash mismatch: {record_id}")
        if record.get("status") != "proposed":
            raise ProjectError(f"invalid mechanical lint status: {record_id}")
    writing_requests = state.get("ai_writing_requests", [])
    if not isinstance(writing_requests, list):
        raise ProjectError("AI writing requests must be a list")
    request_ids = set()
    valid_writing_modes = {"draft", "rewrite", "expand", "compress", "alternatives"}
    for request in writing_requests:
        request_id = request.get("id") if isinstance(request, dict) else None
        if not request_id or request_id in request_ids:
            raise ProjectError(f"invalid or duplicate AI writing request id: {request_id}")
        request_ids.add(request_id)
        if request.get("mode") not in valid_writing_modes or request.get("output_policy") != "candidate_only":
            raise ProjectError(f"invalid AI writing request policy: {request_id}")
        if not isinstance(request.get("objective"), str) or not request["objective"].strip():
            raise ProjectError(f"missing AI writing objective: {request_id}")
        for field in ("allowed_changes", "protected"):
            values = request.get(field)
            if not isinstance(values, list) or not values or any(not isinstance(value, str) or not value.strip() for value in values):
                raise ProjectError(f"invalid AI writing {field}: {request_id}")
        target_path = project_path(root, request.get("target", ""), "AI writing target")
        if request.get("mode") == "draft" and request.get("target_status") == "planned":
            if target_path.exists() or request.get("target_sha256") is not None:
                raise ProjectError(f"AI writing planned target changed: {request_id}")
            if any(request.get(field) is not None for field in ("selection_reference", "selection_reference_sha256", "selected_candidate_id", "selected_candidate_sha256")):
                raise ProjectError(f"AI writing planned target has selection record: {request_id}")
        elif not target_path.is_file() or sha256(target_path) != request.get("target_sha256"):
            raise ProjectError(f"AI writing target hash mismatch: {request_id}")
        sources = request.get("source_context")
        if not isinstance(sources, list) or not sources:
            raise ProjectError(f"AI writing source context missing: {request_id}")
        source_paths = set()
        for source in sources:
            if not isinstance(source, dict):
                raise ProjectError(f"invalid AI writing source context: {request_id}")
            source_path = canonical_project_relative(root, source.get("path", ""), "AI writing source")
            path = project_path(root, source_path, "AI writing source")
            if source_path in source_paths or not path.is_file() or sha256(path) != source.get("sha256"):
                raise ProjectError(f"AI writing source hash mismatch: {request_id}")
            source_paths.add(source_path)
        if request.get("status") not in {"authorized", "revoked"}:
            raise ProjectError(f"invalid AI writing request status: {request_id}")
        approval_artifact(root, request.get("approval_reference", ""), request.get("approval_reference_sha256"))
    writing_candidates = state.get("ai_writing_candidates", [])
    if not isinstance(writing_candidates, list):
        raise ProjectError("AI writing candidates must be a list")
    candidate_ids = set()
    for candidate in writing_candidates:
        candidate_id = candidate.get("id") if isinstance(candidate, dict) else None
        if not candidate_id or candidate_id in candidate_ids:
            raise ProjectError(f"invalid or duplicate AI writing candidate id: {candidate_id}")
        candidate_ids.add(candidate_id)
        if candidate.get("request_id") not in request_ids:
            raise ProjectError(f"unknown AI writing request: {candidate_id}")
        candidate_relative = canonical_project_relative(root, candidate.get("candidate", ""), "AI writing candidate")
        candidate_path = project_path(root, candidate_relative, "AI writing candidate")
        if not candidate_path.is_file() or not Path(candidate_relative).parts or Path(candidate_relative).parts[0] != "candidates" or sha256(candidate_path) != candidate.get("candidate_sha256"):
            raise ProjectError(f"AI writing candidate hash mismatch: {candidate_id}")
        if not isinstance(candidate.get("provider"), str) or not candidate["provider"] or not isinstance(candidate.get("model"), str) or not candidate["model"] or not isinstance(candidate.get("parameters"), dict):
            raise ProjectError(f"invalid AI writing candidate provenance: {candidate_id}")
        if candidate.get("status") not in {"proposed", "accepted", "rejected", "needs-revision"}:
            raise ProjectError(f"invalid AI writing candidate status: {candidate_id}")
        if candidate.get("status") != "proposed":
            approval_artifact(root, candidate.get("approval_reference", ""), candidate.get("approval_reference_sha256"))
    candidates_by_id = {candidate["id"]: candidate for candidate in writing_candidates}
    for request in writing_requests:
        if request.get("target_status") != "selected":
            continue
        selection_reference = request.get("selection_reference")
        selection_hash = request.get("selection_reference_sha256")
        selected_candidate = candidates_by_id.get(request.get("selected_candidate_id"))
        if not selection_reference or not selection_hash or not selected_candidate:
            raise ProjectError(f"AI writing selection record missing: {request['id']}")
        if selected_candidate.get("request_id") != request["id"] or selected_candidate.get("status") != "accepted" or selected_candidate.get("candidate_sha256") != request.get("selected_candidate_sha256") or request.get("target_sha256") != selected_candidate.get("candidate_sha256"):
            raise ProjectError(f"AI writing selection candidate mismatch: {request['id']}")
        _, actual_selection_hash = approval_artifact(root, selection_reference, selection_hash)
        selection_text = project_path(root, selection_reference, "selection reference").read_text(encoding="utf-8")
        if actual_selection_hash != selection_hash or selected_candidate["id"] not in selection_text or selected_candidate["candidate_sha256"] not in selection_text:
            raise ProjectError(f"AI writing selection reference mismatch: {request['id']}")
        if selection_reference in lifecycle_approval_references:
            raise ProjectError("duplicate lifecycle approval reference")
        lifecycle_approval_references.add(selection_reference)
    sandbox_runs = state.get("sandbox_runs", [])
    if not isinstance(sandbox_runs, list):
        raise ProjectError("sandbox runs must be a list")
    sandbox_run_ids = set()
    for run in sandbox_runs:
        run_id = run.get("id") if isinstance(run, dict) else None
        if not isinstance(run_id, str) or not run_id.strip() or run_id in sandbox_run_ids:
            raise ProjectError(f"invalid or duplicate sandbox run id: {run_id}")
        sandbox_run_ids.add(run_id)
        if run.get("status") not in {"active", "rolled_back"}:
            raise ProjectError(f"invalid sandbox run status: {run_id}")
        selection = run.get("selection")
        source_hashes = run.get("source_hashes")
        if not isinstance(selection, dict) or not isinstance(source_hashes, dict):
            raise ProjectError(f"sandbox run record missing: {run_id}")
        required_selection = ("request_id", "chapter_id", "path", "sha256", "candidate_id", "candidate_sha256", "selection_reference", "selection_reference_sha256")
        if any(not selection.get(key) for key in required_selection):
            raise ProjectError(f"sandbox run selection missing: {run_id}")
        if source_hashes.get("candidate") != selection["candidate_sha256"] or source_hashes.get("selection_reference") != selection["selection_reference_sha256"]:
            raise ProjectError(f"sandbox run source hashes mismatch: {run_id}")
        candidate = candidates_by_id.get(selection["candidate_id"])
        request = next((item for item in writing_requests if item.get("id") == selection["request_id"]), None)
        if not candidate or not request or candidate.get("candidate_sha256") != selection["candidate_sha256"]:
            raise ProjectError(f"sandbox run source mismatch: {run_id}")
        approval_artifact(root, selection["selection_reference"], selection["selection_reference_sha256"])
        prior_pointer = run.get("prior_current_story_state")
        prior_pointer_hash = run.get("prior_current_story_state_sha256")
        if prior_pointer is None:
            if prior_pointer_hash is not None:
                raise ProjectError(f"sandbox run prior pointer mismatch: {run_id}")
        elif not isinstance(prior_pointer, dict) or not isinstance(prior_pointer_hash, str) or not prior_pointer_hash:
            raise ProjectError(f"sandbox run prior pointer mismatch: {run_id}")
        if run.get("status") == "rolled_back":
            rollback_reference = run.get("rollback_reference")
            rollback_hash = run.get("rollback_reference_sha256")
            approval_artifact(root, rollback_reference, rollback_hash)
            if rollback_reference in lifecycle_approval_references:
                raise ProjectError("duplicate lifecycle approval reference")
            lifecycle_approval_references.add(rollback_reference)
    if "story_state_snapshots" in state or "current_story_state" in state:
        raise ProjectError("legacy story-state fields are unsupported; migrate to story_states and state/current-story-state.json")
    story_states = state.get("story_states", [])
    if not isinstance(story_states, list):
        raise ProjectError("story states must be a list")
    state_ids = set()
    approved_story_states = []
    for record in story_states:
        record_id = record.get("id") if isinstance(record, dict) else None
        if not record_id or record_id in state_ids:
            raise ProjectError(f"invalid or duplicate story state id: {record_id}")
        state_ids.add(record_id)
        source_chapters = record.get("source_chapters")
        if not isinstance(source_chapters, list) or not source_chapters:
            raise ProjectError(f"story state source chapters missing: {record_id}")
        source_paths = set()
        for source in source_chapters:
            if not isinstance(source, dict):
                raise ProjectError(f"invalid story state source chapter: {record_id}")
            canonical_source = canonical_project_relative(root, source.get("path", ""), "story state chapter")
            chapter_path = project_path(root, canonical_source, "story state chapter")
            matching_state = next((item for item in state_chapters if item.get("path") == canonical_source), None)
            matching_manifest = next((item for item in manifest.get("chapters", []) if item.get("path") == canonical_source), None)
            if canonical_source in source_paths or source.get("path") != canonical_source or not matching_state or not matching_manifest:
                raise ProjectError(f"unregistered story state chapter: {record_id}")
            if not chapter_path.is_file() or sha256(chapter_path) != source.get("sha256") or source.get("sha256") != matching_state.get("sha256") or source.get("sha256") != matching_manifest.get("sha256"):
                raise ProjectError(f"story state chapter hash mismatch: {record_id}")
            source_paths.add(canonical_source)
        snapshot_path = project_path(root, record.get("snapshot", ""), "story state snapshot")
        if not snapshot_path.is_file() or sha256(snapshot_path) != record.get("snapshot_sha256"):
            raise ProjectError(f"story state snapshot hash mismatch: {record_id}")
        if record.get("status") not in {"proposed", "author-approved", "invalidated"}:
            raise ProjectError(f"invalid story state status: {record_id}")
        if record.get("status") == "author-approved":
            if not record.get("approval_reference") or not record.get("approval_reference_sha256"):
                raise ProjectError(f"story state confirmation missing approval reference: {record_id}")
            approval_artifact(root, record["approval_reference"], record["approval_reference_sha256"])
            approved_story_states.append(record)
        if record.get("status") == "invalidated":
            invalidation = record.get("invalidation")
            if not isinstance(invalidation, dict):
                raise ProjectError(f"story state invalidation missing: {record_id}")
            source = next((item for item in source_chapters if item.get("path") == invalidation.get("reopened_chapter_path")), None)
            if not source or invalidation.get("reopened_chapter_sha256") != source.get("sha256"):
                raise ProjectError(f"story state invalidation source mismatch: {record_id}")
            reference = invalidation.get("reference")
            reference_hash = invalidation.get("reference_sha256")
            approval_artifact(root, reference, reference_hash)
            require_decision_binding(root, reference, invalidation.get("reopened_chapter_id", ""), source["sha256"], "chapter", "chapter")
        sandbox_run_id = record.get("sandbox_run_id")
        if sandbox_run_id is not None and sandbox_run_id not in sandbox_run_ids:
            raise ProjectError(f"unknown sandbox run for story state: {record_id}")
    current_state_path = root / "state" / "current-story-state.json"
    if current_state_path.exists():
        try:
            current_state = json.loads(current_state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProjectError(f"invalid current story state pointer: {exc.msg}") from exc
        current_id = current_state.get("story_state_id")
        current_record = next((record for record in approved_story_states if record.get("id") == current_id), None)
        if not current_record or current_state.get("snapshot") != current_record.get("snapshot") or current_state.get("snapshot_sha256") != current_record.get("snapshot_sha256") or current_state.get("approval_reference") != current_record.get("approval_reference") or current_state.get("approval_reference_sha256") != current_record.get("approval_reference_sha256"):
            raise ProjectError("current story state pointer mismatch")
    elif approved_story_states:
        raise ProjectError("missing current story state pointer")
    release_candidates = state.get("release_candidates", [])
    if not isinstance(release_candidates, list):
        raise ProjectError("release candidates must be a list")
    release_ids = set()
    for candidate in release_candidates:
        candidate_id = candidate.get("id") if isinstance(candidate, dict) else None
        if not candidate_id or candidate_id in release_ids:
            raise ProjectError(f"invalid or duplicate release candidate id: {candidate_id}")
        release_ids.add(candidate_id)
        release_path = project_path(root, candidate.get("manifest", ""), "release manifest")
        if not release_path.is_file() or sha256(release_path) != candidate.get("manifest_sha256"):
            raise ProjectError(f"release manifest hash mismatch: {candidate_id}")
        try:
            release_manifest = json.loads(release_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProjectError(f"invalid release manifest: {candidate_id}") from exc
        chapters = candidate.get("chapters")
        expected_chapters = project.get("manuscript", {}).get("expected_chapters")
        if not isinstance(expected_chapters, int) or expected_chapters <= 0 or state.get("expected_chapters") != expected_chapters:
            raise ProjectError("release chapter count is not a positive project/state match")
        scope_path, scope_hash, scope_chapters = expected_release_scope(root, project)
        if candidate.get("expected_chapter_manifest") != {"path": scope_path, "sha256": scope_hash}:
            raise ProjectError(f"release expected chapter manifest mismatch: {candidate_id}")
        if release_manifest.get("id") != candidate_id or release_manifest.get("project_id") != state.get("project_id"):
            raise ProjectError(f"release manifest identity mismatch: {candidate_id}")
        if not isinstance(chapters, list) or chapters != scope_chapters or len(chapters) != expected_chapters or release_manifest.get("chapters") != chapters:
            raise ProjectError(f"invalid release chapters: {candidate_id}")
        if candidate.get("status") not in {"proposed", "author-approved", "invalidated"}:
            raise ProjectError(f"invalid release candidate status: {candidate_id}")
        if candidate.get("status") == "author-approved":
            if not candidate.get("approval_reference") or not candidate.get("approval_reference_sha256"):
                raise ProjectError(f"release approval missing reference: {candidate_id}")
            approval_artifact(root, candidate["approval_reference"], candidate["approval_reference_sha256"])
            if candidate["approval_reference"] in lifecycle_approval_references:
                raise ProjectError("duplicate lifecycle approval reference")
            lifecycle_approval_references.add(candidate["approval_reference"])
        if candidate.get("status") == "invalidated":
            reference = candidate.get("invalidation_reference")
            reference_hash = candidate.get("invalidation_reference_sha256")
            if not reference or not reference_hash:
                raise ProjectError(f"release invalidation missing reference: {candidate_id}")
            approval_artifact(root, reference, reference_hash)
            require_decision_binding(root, reference, candidate_id, candidate["manifest_sha256"], "release", "release manifest")
        seen_release_chapters = set()
        for chapter in chapters:
            if not isinstance(chapter, dict) or chapter.get("path") in seen_release_chapters:
                raise ProjectError(f"invalid release chapter: {candidate_id}")
            seen_release_chapters.add(chapter["path"])
            matching_state = next((item for item in state_chapters if item.get("path") == chapter.get("path")), None)
            matching_manifest = next((item for item in manifest.get("chapters", []) if item.get("path") == chapter.get("path")), None)
            if not matching_state or not matching_manifest or (candidate.get("status") != "invalidated" and (matching_state.get("status") != "locked" or matching_manifest.get("status") != "locked")) or chapter.get("sha256") != matching_state.get("sha256") or chapter.get("sha256") != matching_manifest.get("sha256"):
                raise ProjectError(f"release chapter is not locked and hash-bound: {candidate_id}")
    operations = state.get("operations", [])
    if not isinstance(operations, list):
        raise ProjectError("state operations must be a list")
    operations_by_id = {}
    for operation in operations:
        operation_id = operation.get("id") if isinstance(operation, dict) else None
        if not operation_id or operation_id in operations_by_id:
            raise ProjectError(f"invalid or duplicate operation id: {operation_id}")
        operations_by_id[operation_id] = operation
    for operation_id, operation in operations_by_id.items():
        validate_completion_evidence(operation_id, operation.get("completion_evidence"))
        if operation.get("kind") == "diagnostic":
            continue
        if operation.get("kind") not in {"audience_hypothesis", "story_anatomy"}:
            raise ProjectError(f"invalid operation kind: {operation_id}")
        if not isinstance(operation.get("provider"), str) or not operation["provider"]:
            raise ProjectError(f"missing operation provider: {operation_id}")
        if not isinstance(operation.get("model"), str) or not operation["model"]:
            raise ProjectError(f"missing operation model: {operation_id}")
        if not isinstance(operation.get("parameters"), dict):
            raise ProjectError(f"invalid operation parameters: {operation_id}")
        outputs = operation.get("output_artifacts")
        if not isinstance(outputs, list) or not outputs:
            raise ProjectError(f"invalid operation outputs: {operation_id}")
        for artifact in outputs:
            artifact_path = project_path(root, artifact.get("path", ""), "operation output") if isinstance(artifact, dict) else None
            if not artifact_path or not artifact_path.is_file() or sha256(artifact_path) != artifact.get("sha256"):
                raise ProjectError(f"operation output hash mismatch: {operation_id}")
    factory_decisions = state.get("factory_decisions", [])
    if not isinstance(factory_decisions, list):
        raise ProjectError("factory decisions must be a list")
    factory_decision_ids = set()
    for decision in factory_decisions:
        decision_id = decision.get("id") if isinstance(decision, dict) else None
        if not decision_id or decision_id in factory_decision_ids:
            raise ProjectError(f"invalid or duplicate factory decision id: {decision_id}")
        factory_decision_ids.add(decision_id)
        brief_path = project_path(root, decision.get("brief", ""), "factory decision brief")
        if not brief_path.is_file() or sha256(brief_path) != decision.get("brief_sha256"):
            raise ProjectError(f"factory decision brief hash mismatch: {decision_id}")
        brief_text = brief_path.read_text(encoding="utf-8")
        if any(heading not in brief_text for heading in FACTORY_DECISION_HEADINGS):
            raise ProjectError(f"factory decision brief incomplete: {decision_id}")
        artifacts = decision.get("artifacts")
        if not isinstance(artifacts, list) or not artifacts:
            raise ProjectError(f"factory decision artifacts missing: {decision_id}")
        artifact_identities = set()
        for artifact in artifacts:
            if not isinstance(artifact, dict):
                raise ProjectError(f"invalid factory decision artifact: {decision_id}")
            scope = artifact.get("scope", "project")
            if scope not in {"project", "repository"}:
                raise ProjectError(f"invalid factory decision artifact: {decision_id}")
            if scope == "project":
                path = canonical_project_relative(root, artifact.get("path", ""), "factory decision artifact")
                artifact_path = project_path(root, path, "factory decision artifact")
            else:
                path = artifact.get("path")
                if not isinstance(path, str) or path not in FACTORY_REPOSITORY_ARTIFACTS:
                    raise ProjectError(f"invalid factory decision artifact: {decision_id}")
                artifact_path = Path(__file__).resolve().parent / path
            if (scope, path) in artifact_identities or not artifact_path.is_file() or not artifact.get("before_sha256"):
                raise ProjectError(f"invalid factory decision artifact: {decision_id}")
            artifact_identities.add((scope, path))
        if decision.get("status") not in {"proposed", "approved", "implemented", "rejected"}:
            raise ProjectError(f"invalid factory decision status: {decision_id}")
        if decision.get("status") != "proposed":
            reference = decision.get("approval_reference")
            reference_hash = decision.get("approval_reference_sha256")
            if not reference or not reference_hash:
                raise ProjectError(f"factory decision missing approval reference: {decision_id}")
            approval_artifact(root, reference, reference_hash)
            require_decision_binding(root, reference, decision_id, decision["brief_sha256"], "factory change", "brief")
            if reference in lifecycle_approval_references:
                raise ProjectError("duplicate lifecycle approval reference")
            lifecycle_approval_references.add(reference)
    validate_factory_artifacts(root, state)
    rereview_policy = load_yaml(root / "factory.yaml").get("rereview_policy", {})
    max_rereviews = rereview_policy.get("max_materially_similar_cycles", 3)
    if not isinstance(max_rereviews, int) or max_rereviews < 1:
        raise ProjectError("invalid re-review maximum")
    rereviews = state.get("rereviews", [])
    if not isinstance(rereviews, list):
        raise ProjectError("rereviews must be a list")
    rereview_ids = set()
    rereviews_by_key = {}
    for rereview in rereviews:
        rereview_id = rereview.get("id") if isinstance(rereview, dict) else None
        if not rereview_id or rereview_id in rereview_ids:
            raise ProjectError(f"invalid or duplicate rereview id: {rereview_id}")
        rereview_ids.add(rereview_id)
        target = canonical_project_relative(root, rereview.get("target", ""), "rereview target")
        finding_class = rereview.get("finding_class")
        if not isinstance(finding_class, str):
            raise ProjectError(f"invalid rereview finding class: {rereview_id}")
        finding_class = canonical_finding_class(finding_class)
        target_path = project_path(root, target, "rereview target")
        report_path = project_path(root, rereview.get("report", ""), "rereview report")
        if not target_path.is_file() or sha256(target_path) != rereview.get("target_sha256"):
            raise ProjectError(f"rereview target hash mismatch: {rereview_id}")
        if not report_path.is_file() or sha256(report_path) != rereview.get("report_sha256"):
            raise ProjectError(f"rereview report hash mismatch: {rereview_id}")
        key = (target, finding_class)
        rereviews_by_key.setdefault(key, []).append(rereview)
    for records in rereviews_by_key.values():
        records.sort(key=lambda record: record.get("cycle", 0))
        if len(records) > max_rereviews:
            raise ProjectError("rereview circuit breaker exceeded")
        for expected_cycle, record in enumerate(records, start=1):
            if record.get("cycle") != expected_cycle:
                raise ProjectError(f"invalid rereview cycle: {record.get('id')}")
            expected_status = "blocked_on_author" if expected_cycle == max_rereviews else "proposed"
            if record.get("status") != expected_status:
                raise ProjectError(f"invalid rereview status: {record.get('id')}")
    referenced_non_diagnostic_operations = {}
    for record in state.get("audience_hypotheses", []):
        operation_id = record.get("operation_id")
        operation = operations_by_id.get(operation_id)
        if not operation or operation.get("kind") != "audience_hypothesis":
            raise ProjectError(f"missing audience hypothesis operation: {record.get('id')}")
        if operation.get("input_artifact") != {"path": record.get("input"), "sha256": record.get("input_sha256")}:
            raise ProjectError(f"audience hypothesis input receipt mismatch: {record.get('id')}")
        if {"path": record.get("report"), "sha256": record.get("report_sha256")} not in operation.get("output_artifacts", []):
            raise ProjectError(f"audience hypothesis output receipt mismatch: {record.get('id')}")
        referenced_non_diagnostic_operations[operation_id] = referenced_non_diagnostic_operations.get(operation_id, 0) + 1
    for record in state.get("story_anatomy", []):
        if record.get("use") != "private_craft_analysis" or record.get("may_generate_prose") is not False or record.get("may_promote_canon") is not False:
            raise ProjectError(f"invalid story anatomy authority boundary: {record.get('id')}")
        operation_id = record.get("operation_id")
        operation = operations_by_id.get(operation_id)
        if not operation or operation.get("kind") != "story_anatomy":
            raise ProjectError(f"missing story anatomy operation: {record.get('id')}")
        if operation.get("input_artifact") != {"path": record.get("source"), "sha256": record.get("source_sha256")}:
            raise ProjectError(f"story anatomy input receipt mismatch: {record.get('id')}")
        if {"path": record.get("report"), "sha256": record.get("report_sha256")} not in operation.get("output_artifacts", []):
            raise ProjectError(f"story anatomy output receipt mismatch: {record.get('id')}")
        referenced_non_diagnostic_operations[operation_id] = referenced_non_diagnostic_operations.get(operation_id, 0) + 1
    for operation_id, operation in operations_by_id.items():
        if operation.get("kind") in {"audience_hypothesis", "story_anatomy"} and referenced_non_diagnostic_operations.get(operation_id) != 1:
            raise ProjectError(f"orphan or multiply referenced operation: {operation_id}")
    lanes = {}
    diagnostics = state.get("diagnostics", [])
    if not isinstance(diagnostics, list):
        raise ProjectError("state diagnostics must be a list")
    if diagnostics or any(item.get("kind") == "diagnostic" for item in operations):
        lanes = load_yaml(root / "agent-lanes.yaml").get("lanes", {})
        if not isinstance(lanes, dict):
            raise ProjectError("agent-lanes.yaml lanes must be a mapping")
    diagnostic_ids = set()
    referenced_operation_ids = set()
    for diagnostic in diagnostics:
        if not isinstance(diagnostic, dict) or not diagnostic.get("id"):
            raise ProjectError("diagnostic entry must have an id")
        if diagnostic["id"] in diagnostic_ids:
            raise ProjectError(f"duplicate diagnostic id: {diagnostic['id']}")
        diagnostic_ids.add(diagnostic["id"])
        if diagnostic.get("lane") not in lanes:
            raise ProjectError(f"unknown diagnostic lane: {diagnostic.get('lane')}")
        if not diagnostic.get("operation_id"):
            raise ProjectError(f"diagnostic missing operation receipt: {diagnostic['id']}")
        referenced_operation_ids.add(diagnostic["operation_id"])
        target_path = project_path(root, diagnostic.get("target", ""), "diagnostic target")
        if not target_path.is_file():
            raise ProjectError(f"missing diagnostic target: {diagnostic.get('target')}")
        expected_target_hash = diagnostic.get("target_sha256")
        if expected_target_hash and sha256(target_path) != expected_target_hash:
            raise ProjectError(f"diagnostic target hash mismatch: {diagnostic.get('target')}")
        report_path = project_path(root, diagnostic.get("report", ""), "diagnostic report")
        if not report_path.is_file():
            raise ProjectError(f"missing diagnostic report: {diagnostic.get('report')}")
        expected_report_hash = diagnostic.get("report_sha256")
        if expected_report_hash and sha256(report_path) != expected_report_hash:
            raise ProjectError(f"diagnostic report hash mismatch: {diagnostic.get('report')}")
        diagnostic_status = diagnostic.get("status")
        if diagnostic_status not in {"proposed", "accepted", "rejected", "needs-reframing", "invalidated"}:
            raise ProjectError(f"invalid diagnostic status: {diagnostic.get('id')}")
        if diagnostic_status in {"accepted", "rejected", "needs-reframing"}:
            reference = diagnostic.get("approval_reference")
            reference_hash = diagnostic.get("approval_reference_sha256")
            if not reference or not reference_hash:
                raise ProjectError(f"diagnostic decision missing approval reference: {diagnostic.get('id')}")
            approval_artifact(root, reference, reference_hash)
            if reference in lifecycle_approval_references:
                raise ProjectError("duplicate lifecycle approval reference")
            lifecycle_approval_references.add(reference)
        if diagnostic_status == "invalidated":
            invalidation = diagnostic.get("invalidation")
            if not isinstance(invalidation, dict):
                raise ProjectError(f"diagnostic invalidation missing: {diagnostic.get('id')}")
            reference = invalidation.get("reference")
            reference_hash = invalidation.get("reference_sha256")
            approval_artifact(root, reference, reference_hash)
            require_decision_binding(root, reference, invalidation.get("reopened_chapter_id", ""), invalidation.get("reopened_chapter_sha256", ""), "chapter", "chapter")
        context_path = project_path(root, diagnostic.get("context_manifest", ""), "diagnostic context")
        if not context_path.is_file():
            raise ProjectError(f"missing diagnostic context: {diagnostic.get('context_manifest')}")
        expected_context_hash = diagnostic.get("context_sha256")
        if expected_context_hash and sha256(context_path) != expected_context_hash:
            raise ProjectError(f"diagnostic context hash mismatch: {diagnostic.get('context_manifest')}")
        operation_id = diagnostic.get("operation_id")
        if operation_id is None:
            continue  # Legacy reports remain hash-verified but lack an operation receipt.
        operation = operations_by_id.get(operation_id)
        if not operation:
            raise ProjectError(f"missing diagnostic operation: {operation_id}")
        if operation.get("kind") != "diagnostic":
            raise ProjectError(f"invalid diagnostic operation kind: {operation_id}")
        if operation.get("lane") != diagnostic.get("lane"):
            raise ProjectError(f"diagnostic operation lane mismatch: {operation_id}")
        if not isinstance(operation.get("provider"), str) or not operation["provider"]:
            raise ProjectError(f"missing diagnostic provider: {operation_id}")
        if not isinstance(operation.get("model"), str) or not operation["model"]:
            raise ProjectError(f"missing diagnostic model: {operation_id}")
        if operation.get("status") not in {"completed", "failed", "proposed", "invalidated"}:
            raise ProjectError(f"invalid diagnostic operation status: {operation_id}")
        if (diagnostic_status == "invalidated") != (operation.get("status") == "invalidated"):
            raise ProjectError(f"diagnostic operation invalidation mismatch: {operation_id}")
        if diagnostic_status == "invalidated" and operation.get("invalidation") != diagnostic.get("invalidation"):
            raise ProjectError(f"diagnostic operation invalidation evidence mismatch: {operation_id}")
        if not isinstance(operation.get("parameters"), dict):
            raise ProjectError(f"invalid diagnostic parameters: {operation_id}")
        input_manifest = operation.get("input_manifest")
        if input_manifest != {"path": diagnostic.get("context_manifest"), "sha256": expected_context_hash}:
            raise ProjectError(f"diagnostic input manifest mismatch: {operation_id}")
        target_artifact = operation.get("target_artifact")
        expected_target_artifact = {"path": diagnostic.get("target"), "sha256": expected_target_hash}
        if target_artifact != expected_target_artifact:
            raise ProjectError(f"diagnostic target receipt mismatch: {operation_id}")
        outputs = operation.get("output_artifacts")
        if not isinstance(outputs, list):
            raise ProjectError(f"invalid diagnostic outputs: {operation_id}")
        expected_output = {"path": diagnostic.get("report"), "sha256": expected_report_hash}
        for artifact in outputs:
            if not isinstance(artifact, dict):
                raise ProjectError(f"invalid operation output: {operation_id}")
            artifact_path = project_path(root, artifact.get("path", ""), "operation output")
            if not artifact_path.is_file():
                raise ProjectError(f"missing operation output: {artifact.get('path')}")
            if sha256(artifact_path) != artifact.get("sha256"):
                raise ProjectError(f"operation output hash mismatch: {artifact.get('path')}")
        if expected_output not in outputs:
            raise ProjectError(f"diagnostic output receipt missing: {operation_id}")
    for operation in operations:
        if operation.get("kind") == "diagnostic":
            if operation.get("lane") not in lanes:
                raise ProjectError(f"unknown diagnostic lane: {operation.get('lane')}")
            if operation.get("id") not in referenced_operation_ids:
                raise ProjectError(f"orphan diagnostic operation: {operation.get('id')}")
    return project, manifest, state


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def project_path(root: Path, relative: str, label: str) -> Path:
    candidate = Path(relative)
    if not relative or candidate.is_absolute() or ".." in candidate.parts:
        raise ProjectError(f"invalid {label} path: {relative}")
    resolved_root = root.resolve()
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise ProjectError(f"{label} path escapes project: {relative}") from exc
    return resolved


def canonical_project_relative(root: Path, relative: str, label: str) -> str:
    return project_path(root, relative, label).relative_to(root.resolve()).as_posix()


def resolve_factory_artifact(root: Path, artifact: object, baseline_version: int) -> tuple[str, str, Path]:
    if not isinstance(artifact, dict):
        raise ProjectError("invalid factory artifact")
    scope = artifact.get("scope", "project")
    if scope not in {"project", "repository"}:
        raise ProjectError(f"invalid factory artifact scope: {scope}")
    if baseline_version >= 2 and "scope" not in artifact:
        raise ProjectError("factory baseline v2+ artifact scope is required")
    if scope == "project":
        path = canonical_project_relative(root, artifact.get("path", ""), "factory artifact")
        return scope, path, project_path(root, path, "factory artifact")
    path = artifact.get("path")
    if not isinstance(path, str) or path not in FACTORY_REPOSITORY_ARTIFACTS:
        raise ProjectError(f"unsupported repository factory artifact: {path}")
    repository_root = Path(__file__).resolve().parent
    resolved = (repository_root / path).resolve()
    try:
        resolved.relative_to(repository_root)
    except ValueError as exc:
        raise ProjectError(f"repository factory artifact path escapes repository: {path}") from exc
    return scope, path, resolved


def factory_baseline_version(state: dict) -> int:
    baseline_version = state.get("factory_baseline_version", 1)
    if type(baseline_version) is not int or baseline_version not in {1, 2, 3, FACTORY_BASELINE_VERSION}:
        raise ProjectError("unsupported factory baseline version")
    return baseline_version


def validate_factory_artifacts(root: Path, state: dict) -> None:
    factory_artifacts = state.get("factory_artifacts")
    if not isinstance(factory_artifacts, list) or not factory_artifacts:
        raise ProjectError("factory artifacts must be a non-empty list")
    baseline_version = factory_baseline_version(state)
    identities = set()
    for artifact in factory_artifacts:
        scope, path, artifact_file = resolve_factory_artifact(root, artifact, baseline_version)
        identity = (scope, path)
        if identity in identities:
            raise ProjectError(f"duplicate factory artifact: {scope}:{path}")
        identities.add(identity)
        if not artifact_file.is_file() or sha256(artifact_file) != artifact.get("sha256"):
            raise ProjectError(f"factory artifact hash mismatch: {path}")


def canonical_finding_class(value: str) -> str:
    normalized = re.sub(r"\s+", "", value).casefold()
    if not normalized:
        raise ProjectError("rereview finding class must not be empty")
    return normalized


def cmd_validate(root: Path) -> int:
    project, manifest, _ = validate(root)
    print("validation: PASS")
    print(f"project: {project['title']}")
    print(f"project_id: {project['project_id']}")
    print(f"authority_sources: {len(manifest['sources'])}")
    return 0


def cmd_status(root: Path) -> int:
    project, manifest, state = validate(root)
    print(f"project: {project['title']}")
    print(f"project_id: {project['project_id']}")
    print(f"lifecycle: {state.get('lifecycle', 'unknown')}")
    print(f"expected_chapters: {project.get('manuscript', {}).get('expected_chapters')}")
    print(f"chapters_recorded: {len(state.get('chapters', []))}")
    print(f"open_decisions: {len(manifest.get('open_decisions', []))}")
    return 0


def cmd_inventory(root: Path, record_hashes: bool = False) -> int:
    # Explicit reconciliation is the one operation permitted to repair stale authority hashes.
    _, manifest, _ = load_project(root)
    hash_rows = []
    for entry in manifest["sources"]:
        path = project_path(root, entry["path"], "authority source")
        digest = sha256(path)
        hash_rows.append((entry, digest))
        print(f"{entry['id']} | {entry['path']} | sha256:{digest}")
    if record_hashes:
        for entry, digest in hash_rows:
            entry["sha256"] = digest
        manifest_path = root / "authority-manifest.yaml"
        manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        validate(root)
        print("authority_hashes: recorded")
    print(f"authority_sources: {len(manifest['sources'])}")
    return 0


def cmd_build_context(root: Path, pack: str) -> int:
    _, _, state = validate(root)
    context = load_yaml(root / "context-packs.yaml")
    packs = context.get("packs", {})
    if pack not in packs:
        raise ProjectError(f"unknown context pack: {pack}")
    definition = packs[pack]
    required = list(definition.get("required", []))
    declared_target = definition.get("target")
    if declared_target is not None:
        if not isinstance(declared_target, str) or not declared_target.strip():
            raise ProjectError(f"context pack target must be a non-empty path: {pack}")
        target_path = project_path(root, declared_target, "context target")
        if not target_path.is_file():
            raise ProjectError(f"context target file missing: {declared_target}")
    else:
        target_path = None
    if definition.get("requires_current_story_state"):
        pointer_path = root / "state" / "current-story-state.json"
        if not pointer_path.is_file():
            raise ProjectError("context pack requires an approved current story state")
        try:
            pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProjectError(f"invalid current story state pointer: {exc.msg}") from exc
        snapshot = next((item for item in state.get("story_states", []) if item.get("id") == pointer.get("story_state_id")), None)
        if snapshot is None or snapshot.get("status") != "author-approved":
            raise ProjectError("context pack requires an approved current story state")
        if snapshot.get("snapshot") not in required:
            raise ProjectError("context pack must explicitly include the approved current story state")
    placeholders = {"target_candidate", "approved_revision_scope", "diagnostic_findings", "applicable_control_profile", "approved_chapter_manifest", "approved_metadata"}
    missing_required = []
    for relative in required:
        if relative in placeholders:
            continue
        path = project_path(root, relative, "context")
        if not path.is_file():
            missing_required.append(relative)
    if missing_required:
        raise ProjectError(f"required context file missing: {', '.join(missing_required)}")
    selected = required + list(definition.get("optional", []))
    files = []
    for relative in selected:
        if relative.startswith("selected_") or relative in {"target_candidate", "approved_revision_scope", "diagnostic_findings", "applicable_control_profile", "approved_chapter_manifest", "approved_metadata"}:
            continue
        path = project_path(root, relative, "context")
        if path.is_file():
            files.append({"path": relative, "sha256": sha256(path)})
    manifest = {
        "schema_version": 1,
        "builder_version": "author-os-cli/0.1",
        "project_id": load_yaml(root / "project.yaml")["project_id"],
        "pack": pack,
        "files": files,
        "excluded_by_default": definition.get("exclude_by_default", []),
    }
    if target_path is not None:
        manifest["target_artifact"] = {"path": declared_target, "sha256": sha256(target_path)}
    if definition.get("input_roles"):
        manifest["input_roles"] = definition["input_roles"]
    target = root / "state" / f"context-{pack}.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"context: {pack}")
    print(f"files: {len(files)}")
    print(f"manifest: {target}")
    return 0


def cmd_register_diagnostic(
    root: Path,
    diagnostic_id: str,
    lane: str,
    target: str,
    report: str,
    provider: str,
    model: str,
    parameters_json: str,
    context_pack: str = "diagnostic",
) -> int:
    """Register an externally-produced diagnostic without altering its prose."""
    _, _, state = validate(root)
    if not diagnostic_id.strip():
        raise ProjectError("diagnostic id must not be empty")
    if any(item.get("id") == diagnostic_id for item in state.get("diagnostics", [])):
        raise ProjectError(f"diagnostic id already exists: {diagnostic_id}")
    if not isinstance(provider, str) or not provider.strip():
        raise ProjectError("diagnostic provider must not be empty")
    if not isinstance(model, str) or not model.strip():
        raise ProjectError("diagnostic model must not be empty")
    try:
        parameters = json.loads(parameters_json)
    except json.JSONDecodeError as exc:
        raise ProjectError(f"invalid diagnostic parameters JSON: {exc.msg}") from exc
    if not isinstance(parameters, dict):
        raise ProjectError("diagnostic parameters JSON must be an object")

    lanes = load_yaml(root / "agent-lanes.yaml").get("lanes", {})
    if lane not in lanes:
        raise ProjectError(f"unknown diagnostic lane: {lane}")
    target_path = project_path(root, target, "diagnostic target")
    report_path = project_path(root, report, "diagnostic report")
    if not target_path.is_file():
        raise ProjectError(f"missing diagnostic target: {target}")
    if not report_path.is_file():
        raise ProjectError(f"missing diagnostic report: {report}")

    cmd_build_context(root, context_pack)
    context_path = root / "state" / f"context-{context_pack}.json"
    context_manifest = json.loads(context_path.read_text(encoding="utf-8"))
    declared_target = context_manifest.get("target_artifact", {}).get("path")
    target_hash = sha256(target_path)
    included_target = next((item for item in context_manifest.get("files", []) if item.get("path") == target), None)
    if declared_target != target or not included_target or included_target.get("sha256") != target_hash:
        raise ProjectError("diagnostic context pack must explicitly bind the target path and hash")
    operation_id = f"operation-{diagnostic_id}"
    if any(item.get("id") == operation_id for item in state.get("operations", [])):
        raise ProjectError(f"operation id already exists: {operation_id}")
    report_hash = sha256(report_path)
    context_hash = sha256(context_path)
    state.setdefault("operations", []).append(
        {
            "id": operation_id,
            "kind": "diagnostic",
            "lane": lane,
            "provider": provider,
            "model": model,
            "parameters": parameters,
            "input_manifest": {"path": f"state/context-{context_pack}.json", "sha256": context_hash},
            "target_artifact": {"path": target, "sha256": target_hash},
            "output_artifacts": [{"path": report, "sha256": report_hash}],
            "completion_evidence": completion_evidence(),
            "approval_reference": None,
            "status": "completed",
        }
    )
    state.setdefault("diagnostics", []).append(
        {
            "id": diagnostic_id,
            "lane": lane,
            "target": target,
            "report": report,
            "report_sha256": report_hash,
            "target_sha256": target_hash,
            "context_manifest": f"state/context-{context_pack}.json",
            "context_sha256": context_hash,
            "operation_id": operation_id,
            "status": "proposed",
        }
    )
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered diagnostic: {diagnostic_id}")
    print(f"operation: {operation_id}")
    print("status: proposed")
    return 0


def cmd_decide_diagnostic(root: Path, diagnostic_id: str, status: str, approval_reference: str) -> int:
    """Record an author disposition for a diagnostic without changing prose or canon."""
    _, _, state = validate(root)
    if status not in {"accepted", "rejected", "needs-reframing"}:
        raise ProjectError("diagnostic decision status must be accepted, rejected, or needs-reframing")
    diagnostic = next((item for item in state.get("diagnostics", []) if item.get("id") == diagnostic_id), None)
    if not diagnostic or diagnostic.get("status") != "proposed":
        raise ProjectError(f"diagnostic is unavailable for decision: {diagnostic_id}")
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    reject_reused_approval(state, approval_reference)
    diagnostic["status"] = status
    diagnostic["approval_reference"] = approval_reference
    diagnostic["approval_reference_sha256"] = approval_hash
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"decided diagnostic: {diagnostic_id}")
    print(f"status: {status}")
    print("prose_and_canon: unchanged")
    return 0


def cmd_request_ai_writing(
    root: Path,
    request_id: str,
    mode: str,
    target: str,
    objective: str,
    allowed_changes: list[str],
    protected: list[str],
    sources: list[str],
    approval_reference: str,
) -> int:
    """Authorize one bounded AI-writing request; output remains candidate-only."""
    _, _, state = validate(root)
    if not request_id.strip() or any(item.get("id") == request_id for item in state.get("ai_writing_requests", [])):
        raise ProjectError(f"invalid or duplicate AI writing request id: {request_id}")
    if mode not in {"draft", "rewrite", "expand", "compress", "alternatives"}:
        raise ProjectError("AI writing mode must be draft, rewrite, expand, compress, or alternatives")
    if not objective.strip() or not allowed_changes or not protected or not sources:
        raise ProjectError("AI writing objective, allowed changes, protected scope, and source context are required")
    if any(not item.strip() for item in [*allowed_changes, *protected]):
        raise ProjectError("AI writing scope entries must not be empty")
    target = canonical_project_relative(root, target, "AI writing target")
    target_path = project_path(root, target, "AI writing target")
    if target_path.is_file():
        target_sha256 = sha256(target_path)
        target_status = "existing"
    elif mode == "draft" and Path(target).parts and Path(target).parts[0] == "chapters":
        target_sha256 = None
        target_status = "planned"
    else:
        raise ProjectError(f"missing AI writing target: {target}")
    recorded_sources = []
    for source in sources:
        canonical = canonical_project_relative(root, source, "AI writing source")
        path = project_path(root, canonical, "AI writing source")
        if not path.is_file() or canonical in {item["path"] for item in recorded_sources}:
            raise ProjectError(f"invalid or duplicate AI writing source: {source}")
        recorded_sources.append({"path": canonical, "sha256": sha256(path)})
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    reject_reused_approval(state, approval_reference)
    state.setdefault("ai_writing_requests", []).append({
        "id": request_id,
        "mode": mode,
        "target": target,
        "target_sha256": target_sha256,
        "target_status": target_status,
        "objective": objective,
        "allowed_changes": allowed_changes,
        "protected": protected,
        "source_context": recorded_sources,
        "output_policy": "candidate_only",
        "status": "authorized",
        "approval_reference": approval_reference,
        "approval_reference_sha256": approval_hash,
    })
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"authorized AI writing request: {request_id}\noutput_policy: candidate_only")
    return 0


def cmd_register_ai_candidate(root: Path, candidate_id: str, request_id: str, candidate: str, provider: str, model: str, parameters_json: str) -> int:
    """Register external AI prose as a proposal; it cannot change working prose."""
    _, _, state = validate(root)
    if not candidate_id.strip() or any(item.get("id") == candidate_id for item in state.get("ai_writing_candidates", [])):
        raise ProjectError(f"invalid or duplicate AI writing candidate id: {candidate_id}")
    request = next((item for item in state.get("ai_writing_requests", []) if item.get("id") == request_id), None)
    if not request or request.get("status") != "authorized":
        raise ProjectError(f"AI writing request is unavailable: {request_id}")
    if not provider.strip() or not model.strip():
        raise ProjectError("AI writing candidate provider and model are required")
    try:
        parameters = json.loads(parameters_json)
    except json.JSONDecodeError as exc:
        raise ProjectError(f"invalid AI writing candidate parameters JSON: {exc.msg}") from exc
    if not isinstance(parameters, dict):
        raise ProjectError("AI writing candidate parameters JSON must be an object")
    candidate = canonical_project_relative(root, candidate, "AI writing candidate")
    candidate_path = project_path(root, candidate, "AI writing candidate")
    if not candidate_path.is_file() or Path(candidate).parts[0] != "candidates":
        raise ProjectError("AI writing candidate must be an existing file under candidates/")
    state.setdefault("ai_writing_candidates", []).append({
        "id": candidate_id,
        "request_id": request_id,
        "candidate": candidate,
        "candidate_sha256": sha256(candidate_path),
        "provider": provider,
        "model": model,
        "parameters": parameters,
        "status": "proposed",
        "approval_reference": None,
        "approval_reference_sha256": None,
    })
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered AI writing candidate: {candidate_id}\nstatus: proposed")
    return 0


def cmd_decide_ai_candidate(root: Path, candidate_id: str, status: str, approval_reference: str) -> int:
    """Record an author disposition without copying candidate prose into a chapter."""
    _, _, state = validate(root)
    if status not in {"accepted", "rejected", "needs-revision"}:
        raise ProjectError("AI writing candidate decision must be accepted, rejected, or needs-revision")
    candidate = next((item for item in state.get("ai_writing_candidates", []) if item.get("id") == candidate_id), None)
    if not candidate or candidate.get("status") != "proposed":
        raise ProjectError(f"AI writing candidate is unavailable for decision: {candidate_id}")
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    reject_reused_approval(state, approval_reference)
    candidate["status"] = status
    candidate["approval_reference"] = approval_reference
    candidate["approval_reference_sha256"] = approval_hash
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"decided AI writing candidate: {candidate_id}\nstatus: {status}\nworking_prose: unchanged")
    return 0


def cmd_select_ai_candidate(root: Path, candidate_id: str, destination: str, selection_reference: str, sandbox_run_id: str | None = None) -> int:
    """Atomically select one accepted candidate into a previously planned draft target."""
    project, manifest, state = validate(root)
    sandbox = project.get("execution_mode", "author-led") == "sandbox"
    if sandbox and (not sandbox_run_id or not sandbox_run_id.strip()):
        raise ProjectError("sandbox selection requires a non-empty sandbox run id")
    if not sandbox and sandbox_run_id is not None:
        raise ProjectError("sandbox run id is only available in sandbox mode")
    if sandbox and any(item.get("id") == sandbox_run_id for item in state.get("sandbox_runs", [])):
        raise ProjectError(f"sandbox run id already exists: {sandbox_run_id}")
    candidate = next((item for item in state.get("ai_writing_candidates", []) if item.get("id") == candidate_id), None)
    if not candidate or candidate.get("status") != "accepted":
        raise ProjectError(f"AI writing candidate is unavailable for selection: {candidate_id}")
    request = next((item for item in state.get("ai_writing_requests", []) if item.get("id") == candidate.get("request_id")), None)
    if not request or request.get("status") != "authorized" or request.get("output_policy") != "candidate_only":
        raise ProjectError(f"AI writing request is unavailable for selection: {candidate.get('request_id')}")
    destination = canonical_project_relative(root, destination, "selection destination")
    if not Path(destination).parts or Path(destination).parts[0] != "chapters":
        raise ProjectError("selection destination must be under chapters/")
    target_path = project_path(root, destination, "selection destination")
    if target_path.exists() or request.get("mode") != "draft" or request.get("target_status") != "planned" or request.get("target") != destination or request.get("target_sha256") is not None:
        raise ProjectError("AI writing request is not a planned destination selection")
    if any(item.get("path") == destination for item in state.get("chapters", [])) or any(item.get("path") == destination for item in manifest.get("chapters", [])):
        raise ProjectError(f"selection destination already has a chapter record: {destination}")
    selection_reference, selection_hash = approval_artifact(root, selection_reference)
    reject_reused_approval(state, selection_reference)
    candidate_path = project_path(root, candidate["candidate"], "AI writing candidate")
    candidate_hash = sha256(candidate_path)
    if candidate_hash != candidate.get("candidate_sha256"):
        raise ProjectError(f"AI writing candidate hash mismatch: {candidate_id}")
    selection_text = project_path(root, selection_reference, "selection reference").read_text(encoding="utf-8")
    if candidate_id not in selection_text or candidate_hash not in selection_text:
        raise ProjectError("selection reference must name the candidate id and candidate hash")
    chapter_id = f"selected-{candidate_id}"
    if any(item.get("id") == chapter_id for item in state.get("chapters", [])) or any(item.get("id") == chapter_id for item in manifest.get("chapters", [])):
        raise ProjectError(f"selection chapter id already exists: {chapter_id}")

    next_state = json.loads(json.dumps(state))
    next_manifest = yaml.safe_load(yaml.safe_dump(manifest, sort_keys=False))
    next_request = next(item for item in next_state["ai_writing_requests"] if item["id"] == request["id"])
    next_request.update({
        "target_status": "selected",
        "target_sha256": candidate_hash,
        "selected_candidate_id": candidate_id,
        "selected_candidate_sha256": candidate_hash,
        "selection_reference": selection_reference,
        "selection_reference_sha256": selection_hash,
    })
    chapter_record = {
        "id": chapter_id,
        "path": destination,
        "revision": 1,
        "status": "draft",
        "canon_status": "not-canon",
        "sha256": candidate_hash,
        "source_candidate_id": candidate_id,
        "source_candidate_sha256": candidate_hash,
        "selection_reference": selection_reference,
        "selection_reference_sha256": selection_hash,
    }
    next_state.setdefault("chapters", []).append(chapter_record)
    next_manifest.setdefault("chapters", []).append(chapter_record.copy())
    if sandbox:
        pointer_path = root / "state" / "current-story-state.json"
        prior_pointer = json.loads(pointer_path.read_text(encoding="utf-8")) if pointer_path.is_file() else None
        next_state.setdefault("sandbox_runs", []).append({
            "id": sandbox_run_id,
            "status": "active",
            "prior_current_story_state": prior_pointer,
            "prior_current_story_state_sha256": sha256(pointer_path) if pointer_path.is_file() else None,
            "selection": {
                "request_id": request["id"], "chapter_id": chapter_id, "path": destination,
                "sha256": candidate_hash, "candidate_id": candidate_id,
                "candidate_sha256": candidate_hash, "selection_reference": selection_reference,
                "selection_reference_sha256": selection_hash,
            },
            "story_state_ids": [],
            "source_hashes": {"candidate": candidate_hash, "selection_reference": selection_hash},
        })
        next_state["chapters"][-1]["sandbox_run_id"] = sandbox_run_id
        next_manifest["chapters"][-1]["sandbox_run_id"] = sandbox_run_id
    state_payload = json.dumps(next_state, indent=2) + "\n"
    manifest_payload = yaml.safe_dump(next_manifest, sort_keys=False)
    created_parent = not target_path.parent.exists()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    staged_paths = []
    rollback_paths = {}
    committed = []

    def stage(parent: Path, payload: bytes) -> Path:
        handle = tempfile.NamedTemporaryFile(dir=parent, delete=False)
        try:
            handle.write(payload)
        finally:
            handle.close()
        return Path(handle.name)

    finals = (target_path, root / "state" / "state.json", root / "authority-manifest.yaml")
    try:
        staged_paths = [
            stage(target_path.parent, candidate_path.read_bytes()),
            stage(root / "state", state_payload.encode("utf-8")),
            stage(root, manifest_payload.encode("utf-8")),
        ]
        rollback_paths = {
            root / "state" / "state.json": stage(root / "state", (root / "state" / "state.json").read_bytes()),
            root / "authority-manifest.yaml": stage(root, (root / "authority-manifest.yaml").read_bytes()),
        }
        for staged, final in zip(staged_paths, finals):
            os.replace(staged, final)
            committed.append(final)
    except OSError as exc:
        for staged in staged_paths:
            staged.unlink(missing_ok=True)
        for final in reversed(committed):
            if final == target_path:
                final.unlink(missing_ok=True)
            else:
                os.replace(rollback_paths[final], final)
        for rollback in rollback_paths.values():
            rollback.unlink(missing_ok=True)
        if created_parent and target_path.parent.exists():
            target_path.parent.rmdir()
        raise ProjectError(f"atomic candidate selection failed: {exc}") from exc
    for rollback in rollback_paths.values():
        rollback.unlink(missing_ok=True)
    print(f"selected AI writing candidate: {candidate_id}\ndestination: {destination}\nstatus: draft")
    return 0


def cmd_register_idea(root: Path, idea_id: str, proposal: str) -> int:
    """Register an ideation candidate without promoting it into project canon."""
    _, _, state = validate(root)
    if not idea_id.strip():
        raise ProjectError("idea id must not be empty")
    if any(item.get("id") == idea_id for item in state.get("ideas", [])):
        raise ProjectError(f"idea id already exists: {idea_id}")
    proposal_path = project_path(root, proposal, "idea proposal")
    if not proposal_path.is_file():
        raise ProjectError(f"missing idea proposal: {proposal}")
    state.setdefault("ideas", []).append(
        {"id": idea_id, "proposal": proposal, "proposal_sha256": sha256(proposal_path),
         "status": "proposed", "approval_reference": None}
    )
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered idea: {idea_id}")
    print("status: proposed")
    return 0


def cmd_decide_idea(root: Path, idea_id: str, status: str, approval_reference: str) -> int:
    """Record an author decision while leaving any project premise/canon unchanged."""
    _, _, state = validate(root)
    if status not in {"approved", "rejected"}:
        raise ProjectError("idea decision status must be approved or rejected")
    if not approval_reference.strip():
        raise ProjectError("approval reference must not be empty")
    idea = next((item for item in state.get("ideas", []) if item.get("id") == idea_id), None)
    if not idea:
        raise ProjectError(f"unknown idea id: {idea_id}")
    if idea.get("status") != "proposed":
        raise ProjectError(f"idea is already decided: {idea_id}")
    idea["status"] = status
    idea["approval_reference"] = approval_reference
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"decided idea: {idea_id}")
    print(f"status: {status}")
    return 0


def cmd_register_factory_decision(
    root: Path, decision_id: str, brief: str, artifacts: list[str], repository_artifacts: list[str]
) -> int:
    """Register a complete Factory-change brief before implementation or promotion."""
    _, _, state = validate(root)
    if not decision_id.strip() or any(item.get("id") == decision_id for item in state.get("factory_decisions", [])):
        raise ProjectError(f"invalid or duplicate factory decision id: {decision_id}")
    if not artifacts and not repository_artifacts:
        raise ProjectError("factory decision must name at least one Factory artifact")
    brief_path = project_path(root, brief, "factory decision brief")
    if not brief_path.is_file():
        raise ProjectError(f"missing factory decision brief: {brief}")
    brief_text = brief_path.read_text(encoding="utf-8")
    missing = [heading for heading in FACTORY_DECISION_HEADINGS if heading not in brief_text]
    if missing:
        raise ProjectError(f"factory decision brief incomplete: {', '.join(missing)}")
    recorded_artifacts = []
    for artifact in artifacts:
        canonical = canonical_project_relative(root, artifact, "factory decision artifact")
        path = project_path(root, canonical, "factory decision artifact")
        if not path.is_file() or canonical in {item["path"] for item in recorded_artifacts}:
            raise ProjectError(f"invalid or duplicate factory decision artifact: {artifact}")
        recorded_artifacts.append({"scope": "project", "path": canonical, "before_sha256": sha256(path)})
    for artifact in repository_artifacts:
        if artifact not in FACTORY_REPOSITORY_ARTIFACTS:
            raise ProjectError(f"unsupported repository factory artifact: {artifact}")
        path = Path(__file__).resolve().parent / artifact
        if not path.is_file() or any(item["path"] == artifact and item["scope"] == "repository" for item in recorded_artifacts):
            raise ProjectError(f"invalid or duplicate repository factory decision artifact: {artifact}")
        recorded_artifacts.append({"scope": "repository", "path": artifact, "before_sha256": sha256(path)})
    state.setdefault("factory_decisions", []).append({
        "id": decision_id,
        "brief": brief,
        "brief_sha256": sha256(brief_path),
        "artifacts": recorded_artifacts,
        "status": "proposed",
        "approval_reference": None,
    })
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered factory decision: {decision_id}\nstatus: proposed")
    return 0


def cmd_decide_factory_change(root: Path, decision_id: str, status: str, approval_reference: str) -> int:
    """Record the author's decision on a Factory change without making the change."""
    _, _, state = validate(root)
    if status not in {"approved", "rejected"}:
        raise ProjectError("factory decision status must be approved or rejected")
    decision = next((item for item in state.get("factory_decisions", []) if item.get("id") == decision_id), None)
    if not decision or decision.get("status") != "proposed":
        raise ProjectError(f"factory decision is unavailable for approval: {decision_id}")
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    require_decision_binding(root, approval_reference, decision_id, decision["brief_sha256"], "factory change", "brief")
    reject_reused_approval(state, approval_reference)
    decision["status"] = status
    decision["approval_reference"] = approval_reference
    decision["approval_reference_sha256"] = approval_hash
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"decided factory change: {decision_id}\nstatus: {status}")
    return 0


def cmd_reconcile_factory_decision_approval(root: Path, decision_id: str) -> int:
    """Hash-bind one legacy Factory approval without altering its decision or scope."""
    _, _, state = load_project(root)
    state_path = root / "state" / "state.json"
    original_state = state_path.read_bytes()
    decision = next((item for item in state.get("factory_decisions", []) if item.get("id") == decision_id), None)
    if not decision or decision.get("status") not in {"approved", "implemented"}:
        raise ProjectError(f"factory decision is unavailable for approval reconciliation: {decision_id}")
    if decision.get("approval_reference_sha256") is not None:
        raise ProjectError(f"factory decision approval is already hash-bound: {decision_id}")
    brief_path = project_path(root, decision.get("brief", ""), "factory decision brief")
    if not brief_path.is_file() or sha256(brief_path) != decision.get("brief_sha256"):
        raise ProjectError(f"factory decision brief hash mismatch: {decision_id}")
    reference, reference_hash = approval_artifact(root, decision.get("approval_reference", ""))
    require_decision_binding(root, reference, decision_id, decision["brief_sha256"], "factory change", "brief")
    decision["approval_reference"] = reference
    decision["approval_reference_sha256"] = reference_hash
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    try:
        validate(root)
    except ProjectError:
        state_path.write_bytes(original_state)
        raise
    print(f"reconciled factory decision approval: {decision_id}")
    return 0


def cmd_migrate_factory_baseline(root: Path) -> int:
    """Explicitly upgrade a legacy Factory baseline to the complete v3 scope."""
    _, _, state = load_project(root)
    baseline_version = factory_baseline_version(state)
    if baseline_version == FACTORY_BASELINE_VERSION:
        validate(root)
        identities = {
            resolve_factory_artifact(root, artifact, baseline_version)[:2]
            for artifact in state["factory_artifacts"]
        }
        required = {("repository", path) for path in FACTORY_REPOSITORY_ARTIFACTS}
        if not required.issubset(identities):
            raise ProjectError("factory baseline v4 is incomplete; refusing implicit migration")
        print("factory baseline: v4 already current")
        return 0
    if baseline_version not in {1, 2, 3}:
        raise ProjectError("unsupported factory baseline version")
    validate(root)
    migrated = []
    for artifact in state["factory_artifacts"]:
        scope, path, artifact_file = resolve_factory_artifact(root, artifact, baseline_version)
        if scope == "project":
            migrated.append({"scope": "project", "path": path, "sha256": sha256(artifact_file)})
    migrated.extend(
        {"scope": "repository", "path": path, "sha256": sha256(Path(__file__).resolve().parent / path)}
        for path in sorted(FACTORY_REPOSITORY_ARTIFACTS)
    )
    state["factory_baseline_version"] = FACTORY_BASELINE_VERSION
    state["factory_artifacts"] = migrated
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    validate(root)
    print("factory baseline: migrated to v4")
    return 0


def cmd_complete_factory_change(root: Path, decision_id: str) -> int:
    """Hash-bind an approved Factory change after its stated verification succeeds."""
    _, _, state = load_project(root)
    decision = next((item for item in state.get("factory_decisions", []) if item.get("id") == decision_id), None)
    if not decision or decision.get("status") != "approved":
        raise ProjectError(f"factory decision is unavailable for completion: {decision_id}")
    baseline_version = factory_baseline_version(state)
    baseline = {
        resolve_factory_artifact(root, item, baseline_version)[:2]: item
        for item in state.get("factory_artifacts", [])
        if isinstance(item, dict)
    }
    if not baseline:
        raise ProjectError("factory artifact baseline is required before completing a factory change")
    for artifact in decision["artifacts"]:
        scope = artifact.get("scope", "project")
        if scope == "project":
            path = canonical_project_relative(root, artifact.get("path", ""), "factory decision artifact")
            artifact_path = project_path(root, path, "factory decision artifact")
        elif scope == "repository" and artifact.get("path") in FACTORY_REPOSITORY_ARTIFACTS:
            path = artifact["path"]
            artifact_path = Path(__file__).resolve().parent / path
        else:
            raise ProjectError(f"invalid factory decision artifact: {decision_id}")
        current_hash = sha256(artifact_path)
        identity = (scope, path)
        if identity not in baseline or baseline[identity].get("sha256") != artifact.get("before_sha256"):
            raise ProjectError(f"factory decision baseline mismatch: {path}")
        if current_hash == artifact["before_sha256"]:
            raise ProjectError(f"factory artifact unchanged: {path}")
        artifact["after_sha256"] = current_hash
        baseline[identity]["sha256"] = current_hash
    decision["status"] = "implemented"
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    validate(root)
    print(f"completed factory change: {decision_id}\nstatus: implemented")
    return 0


def cmd_register_rereview(root: Path, rereview_id: str, target: str, finding_class: str, report: str) -> int:
    """Register a bounded materially-similar re-review and stop at the author gate."""
    _, _, state = validate(root)
    if not rereview_id.strip() or any(item.get("id") == rereview_id for item in state.get("rereviews", [])):
        raise ProjectError(f"invalid or duplicate rereview id: {rereview_id}")
    if not isinstance(finding_class, str):
        raise ProjectError("rereview finding class must be a string")
    target = canonical_project_relative(root, target, "rereview target")
    finding_class = canonical_finding_class(finding_class)
    target_path = project_path(root, target, "rereview target")
    report_path = project_path(root, report, "rereview report")
    if not target_path.is_file() or not report_path.is_file():
        raise ProjectError("rereview target and report must exist")
    max_rereviews = load_yaml(root / "factory.yaml").get("rereview_policy", {}).get("max_materially_similar_cycles", 3)
    matching = []
    for item in state.get("rereviews", []):
        item_class = item.get("finding_class")
        if not isinstance(item_class, str):
            raise ProjectError(f"invalid rereview finding class: {item.get('id')}")
        item_target = canonical_project_relative(root, item.get("target", ""), "rereview target")
        if item_target == target and canonical_finding_class(item_class) == finding_class:
            matching.append(item)
    if len(matching) >= max_rereviews:
        raise ProjectError("rereview circuit breaker reached; preserve the prior evidence and obtain an author decision before reopening")
    cycle = len(matching) + 1
    status = "blocked_on_author" if cycle == max_rereviews else "proposed"
    state.setdefault("rereviews", []).append({
        "id": rereview_id,
        "target": target,
        "target_sha256": sha256(target_path),
        "finding_class": finding_class,
        "report": report,
        "report_sha256": sha256(report_path),
        "cycle": cycle,
        "status": status,
    })
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered rereview: {rereview_id}\ncycle: {cycle}\nstatus: {status}")
    return 0


def cmd_register_audience_hypothesis(root: Path, record_id: str, input_path: str, report: str, provider: str, model: str, parameters_json: str) -> int:
    _, _, state = validate(root)
    try:
        parameters = json.loads(parameters_json)
    except json.JSONDecodeError as exc:
        raise ProjectError(f"invalid audience parameters JSON: {exc.msg}") from exc
    if not isinstance(parameters, dict):
        raise ProjectError("audience parameters JSON must be an object")
    if any(item.get("id") == record_id for item in state.get("audience_hypotheses", [])):
        raise ProjectError(f"audience hypothesis id already exists: {record_id}")
    source = project_path(root, input_path, "audience input")
    output = project_path(root, report, "audience report")
    if not source.is_file() or not output.is_file():
        raise ProjectError("audience input and report must exist")
    operation_id = f"operation-{record_id}"
    state.setdefault("operations", []).append({"id": operation_id, "kind": "audience_hypothesis", "provider": provider, "model": model, "parameters": parameters, "input_artifact": {"path": input_path, "sha256": sha256(source)}, "output_artifacts": [{"path": report, "sha256": sha256(output)}], "completion_evidence": completion_evidence(), "approval_reference": None, "status": "completed"})
    state.setdefault("audience_hypotheses", []).append({"id": record_id, "input": input_path, "input_sha256": sha256(source), "report": report, "report_sha256": sha256(output), "operation_id": operation_id, "evidence_kind": "simulated_hypothesis", "status": "proposed"})
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered audience hypothesis: {record_id}\nstatus: proposed")
    return 0


def cmd_register_worldbuilding(root: Path, record_id: str, proposal: str) -> int:
    _, _, state = validate(root)
    if any(item.get("id") == record_id for item in state.get("worldbuilding", [])):
        raise ProjectError(f"worldbuilding id already exists: {record_id}")
    path = project_path(root, proposal, "worldbuilding proposal")
    if not path.is_file():
        raise ProjectError(f"missing worldbuilding proposal: {proposal}")
    state.setdefault("worldbuilding", []).append({"id": record_id, "proposal": proposal, "proposal_sha256": sha256(path), "status": "proposed", "approval_reference": None})
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered worldbuilding proposal: {record_id}\nstatus: proposed")
    return 0


def cmd_build_scene_index(root: Path, chapter: str) -> int:
    _, _, state = validate(root)
    source = project_path(root, chapter, "scene-index chapter")
    if not source.is_file():
        raise ProjectError(f"missing chapter: {chapter}")
    text = source.read_text(encoding="utf-8")
    frontmatter = dict(re.findall(r"^([a-z_]+):[ \t]*(.+)$", text, re.MULTILINE)) if text.startswith("---") else {}
    index_path = root / "state" / "scene-index.json"
    payload = {"schema_version": 1, "builder_version": "author-os-cli/0.2", "scenes": [{"id": f"{Path(chapter).stem}-as-written", "source": chapter, "source_sha256": sha256(source), "chapter": frontmatter.get("chapter"), "scene": frontmatter.get("scene"), "pov": frontmatter.get("pov"), "canon_status": frontmatter.get("canon_status", "unknown"), "evidence": {"line_start": 1, "line_end": len(text.splitlines())}, "status": "as_written_index"}]}
    index_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    record_id = f"scene-index-{Path(chapter).stem}"
    state["scene_indexes"] = [item for item in state.get("scene_indexes", []) if item.get("id") != record_id]
    state["scene_indexes"].append({"id": record_id, "chapter": chapter, "chapter_sha256": sha256(source), "index": "state/scene-index.json", "index_sha256": sha256(index_path), "status": "proposed"})
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"scene index: {index_path}")
    return 0


def cmd_register_chapter_context(root: Path, chapter: str, context: str) -> int:
    _, _, state = validate(root)
    source, output = project_path(root, chapter, "chapter context chapter"), project_path(root, context, "chapter context")
    if not source.is_file() or not output.is_file():
        raise ProjectError("chapter and context must exist")
    record_id = f"chapter-context-{Path(chapter).stem}"
    state["chapter_contexts"] = [item for item in state.get("chapter_contexts", []) if item.get("id") != record_id]
    state["chapter_contexts"].append({"id": record_id, "chapter": chapter, "chapter_sha256": sha256(source), "context": context, "context_sha256": sha256(output), "status": "proposed"})
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered chapter context: {record_id}\nstatus: proposed")
    return 0


def cmd_build_chapter_context(root: Path, chapter: str) -> int:
    """Build a lean, hash-bearing context manifest without loading future prose."""
    validate(root)
    target = project_path(root, chapter, "chapter context chapter")
    if not target.is_file():
        raise ProjectError(f"missing chapter: {chapter}")
    selected = [chapter, "author/author-profile.md", "project/brief.md", "project/voice-profile.md", "project/canon.md", "project/state.md", "state/current-story-state.json", "project/outline.md", "project/mystery-ledger.md", "project/culture-and-sensitivity.md", "project/failure-modes.md"]
    files = [{"path": item, "sha256": sha256(project_path(root, item, "chapter context"))} for item in selected if project_path(root, item, "chapter context").is_file()]
    manifest = {"schema_version": 1, "builder_version": "author-os-cli/0.2", "project_id": load_yaml(root / "project.yaml")["project_id"], "target_chapter": chapter, "files": files, "excluded_by_default": ["future_chapter_prose", "unresolved_proposals", "full_worldbuilding_dump"]}
    output = root / "state" / f"chapter-context-{Path(chapter).stem}.json"
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"chapter context: {output}")
    return 0


def cmd_register_structural_review(root: Path, review_id: str, lane: str, target: str, report: str, provider: str, model: str, parameters_json: str) -> int:
    return cmd_register_diagnostic(root, review_id, lane, target, report, provider, model, parameters_json)


def cmd_register_story_anatomy(root: Path, record_id: str, source_path: str, report: str, provider: str, model: str, parameters_json: str) -> int:
    """Register private, abstract craft analysis; it can never become prose or canon."""
    _, _, state = validate(root)
    if not record_id.strip():
        raise ProjectError("story anatomy id must not be empty")
    if any(item.get("id") == record_id for item in state.get("story_anatomy", [])):
        raise ProjectError(f"story anatomy id already exists: {record_id}")
    try:
        parameters = json.loads(parameters_json)
    except json.JSONDecodeError as exc:
        raise ProjectError(f"invalid story anatomy parameters JSON: {exc.msg}") from exc
    if not isinstance(parameters, dict):
        raise ProjectError("story anatomy parameters JSON must be an object")
    source = project_path(root, source_path, "story anatomy source")
    output = project_path(root, report, "story anatomy report")
    if not source.is_file() or not output.is_file():
        raise ProjectError("story anatomy source and report must exist")
    operation_id = f"operation-{record_id}"
    if any(item.get("id") == operation_id for item in state.get("operations", [])):
        raise ProjectError(f"operation id already exists: {operation_id}")
    source_hash, report_hash = sha256(source), sha256(output)
    state.setdefault("operations", []).append({
        "id": operation_id, "kind": "story_anatomy", "provider": provider, "model": model,
        "parameters": parameters, "input_artifact": {"path": source_path, "sha256": source_hash},
        "output_artifacts": [{"path": report, "sha256": report_hash}], "completion_evidence": completion_evidence(), "approval_reference": None,
        "status": "completed",
    })
    state.setdefault("story_anatomy", []).append({
        "id": record_id, "source": source_path, "source_sha256": source_hash,
        "report": report, "report_sha256": report_hash, "operation_id": operation_id,
        "use": "private_craft_analysis", "may_generate_prose": False, "may_promote_canon": False,
        "status": "proposed",
    })
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered story anatomy: {record_id}\nstatus: proposed")
    return 0


def cmd_lint_prose(root: Path, record_id: str, target: str, controls: str, report: str) -> int:
    """Run deterministic, project-configured prose linting; never score or rewrite prose."""
    _, _, state = validate(root)
    if not record_id.strip() or any(item.get("id") == record_id for item in state.get("mechanical_lints", [])):
        raise ProjectError(f"invalid or duplicate mechanical lint id: {record_id}")
    target_path = project_path(root, target, "mechanical lint target")
    controls_path = project_path(root, controls, "mechanical lint controls")
    report_path = project_path(root, report, "mechanical lint report")
    if not target_path.is_file() or not controls_path.is_file():
        raise ProjectError("mechanical lint target and controls must exist")
    config = load_yaml(controls_path)
    phrases = config.get("flag_phrases", [])
    threshold = config.get("sentence_starter_repeat_threshold", 3)
    if not isinstance(phrases, list) or not isinstance(threshold, int) or threshold < 2:
        raise ProjectError("invalid mechanical lint controls")
    text = target_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    findings = []
    for item in phrases:
        if not isinstance(item, dict) or not all(isinstance(item.get(key), str) and item[key] for key in ("id", "phrase", "rationale")):
            raise ProjectError("invalid flag phrase control")
        for line_number, line in enumerate(lines, start=1):
            if item["phrase"].casefold() in line.casefold():
                findings.append({"rule_id": item["id"], "severity": item.get("severity", "advisory"), "line_start": line_number, "line_end": line_number, "excerpt": line.strip(), "rationale": item["rationale"], "false_positive_risk": "Phrase may be intentional or culturally/character-specifically appropriate."})
    starters = []
    for line_number, line in enumerate(lines, start=1):
        match = re.match(r"\s*([A-Za-z][A-Za-z'-]*)", line)
        if match:
            starters.append((match.group(1).casefold(), line_number, line.strip()))
    index = 0
    while index < len(starters):
        end = index + 1
        while end < len(starters) and starters[end][0] == starters[index][0]:
            end += 1
        if end - index >= threshold:
            findings.append({"rule_id": "repeated_sentence_starter", "severity": "advisory", "line_start": starters[index][1], "line_end": starters[end - 1][1], "excerpt": starters[index][2], "rationale": f"'{starters[index][0]}' starts {end - index} consecutive nonblank lines.", "false_positive_risk": "Repetition may be deliberate rhythm, voice, or anaphora."})
        index = end
    payload = {"schema_version": 1, "tool": "author-os mechanical prose lint", "verdict": "diagnostic_only", "target": {"path": target, "sha256": sha256(target_path)}, "controls": {"path": controls, "sha256": sha256(controls_path)}, "findings": findings, "notes": ["No quality score is produced.", "No prose is changed.", "Findings require author judgement in context."]}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    state.setdefault("mechanical_lints", []).append({"id": record_id, "target": target, "target_sha256": sha256(target_path), "controls": controls, "controls_sha256": sha256(controls_path), "report": report, "report_sha256": sha256(report_path), "status": "proposed"})
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"mechanical lint: {record_id}\nfindings: {len(findings)}\nstatus: proposed")
    return 0


def load_story_state_snapshot(path: Path) -> None:
    if not path.read_text(encoding="utf-8").strip():
        raise ProjectError("story state snapshot must not be empty")


def cmd_register_story_state(root: Path, record_id: str, chapters: list[str], snapshot: str, sandbox_run_id: str | None = None) -> int:
    project, manifest, state = validate(root)
    if sandbox_run_id is not None:
        if project.get("execution_mode", "author-led") != "sandbox":
            raise ProjectError("sandbox run id is only available in sandbox mode")
        run = next((item for item in state.get("sandbox_runs", []) if item.get("id") == sandbox_run_id), None)
        if not run or run.get("status") != "active":
            raise ProjectError(f"sandbox run is unavailable: {sandbox_run_id}")
    if not record_id.strip() or any(item.get("id") == record_id for item in state.get("story_states", [])):
        raise ProjectError(f"invalid or duplicate story state id: {record_id}")
    snapshot_path = project_path(root, snapshot, "story state snapshot")
    if not chapters or not snapshot_path.is_file():
        raise ProjectError("story state chapter and snapshot must exist")
    sources = []
    for chapter in chapters:
        state_chapter, _ = chapter_records(root, state, manifest, chapter)
        canonical_chapter = state_chapter["path"]
        chapter_path = project_path(root, canonical_chapter, "story state chapter")
        if any(source["path"] == canonical_chapter for source in sources):
            raise ProjectError("story state chapter and snapshot must exist")
        sources.append({"path": canonical_chapter, "sha256": sha256(chapter_path)})
    load_story_state_snapshot(snapshot_path)
    record = {"id": record_id, "source_chapters": sources, "snapshot": snapshot, "snapshot_sha256": sha256(snapshot_path), "status": "proposed", "approval_reference": None}
    if sandbox_run_id is not None:
        record["sandbox_run_id"] = sandbox_run_id
        run["story_state_ids"].append(record_id)
    state.setdefault("story_states", []).append(record)
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"registered story state: {record_id}\nstatus: proposed")
    return 0


def cmd_rollback_sandbox_run(root: Path, run_id: str, rollback_reference: str) -> int:
    """Remove only hash-bound sandbox-derived working records."""
    project, manifest, state = validate(root)
    if project.get("execution_mode", "author-led") != "sandbox":
        raise ProjectError("sandbox rollback requires sandbox mode")
    run = next((item for item in state.get("sandbox_runs", []) if item.get("id") == run_id), None)
    if not run or run.get("status") != "active":
        raise ProjectError(f"sandbox run is unavailable for rollback: {run_id}")
    rollback_reference, rollback_hash = approval_artifact(root, rollback_reference)
    reject_reused_approval(state, rollback_reference)
    if any(rollback_reference == item.get("rollback_reference") for item in state.get("sandbox_runs", [])):
        raise ProjectError("rollback decision artifact is already used by a lifecycle gate")
    selection = run["selection"]
    rollback_text = project_path(root, rollback_reference, "rollback reference").read_text(encoding="utf-8")
    if run_id not in rollback_text or selection["sha256"] not in rollback_text:
        raise ProjectError("rollback reference must name the sandbox run id and target hash")
    target = project_path(root, selection["path"], "sandbox working target")
    if not target.is_file() or sha256(target) != selection["sha256"]:
        raise ProjectError("sandbox working target hash mismatch")
    request = next((item for item in state.get("ai_writing_requests", []) if item.get("id") == selection["request_id"]), None)
    state_chapter = next((item for item in state.get("chapters", []) if item.get("id") == selection["chapter_id"]), None)
    manifest_chapter = next((item for item in manifest.get("chapters", []) if item.get("id") == selection["chapter_id"]), None)
    if not request or not state_chapter or not manifest_chapter or state_chapter.get("sandbox_run_id") != run_id or manifest_chapter.get("sandbox_run_id") != run_id:
        raise ProjectError("sandbox run declared records mismatch")
    if request.get("target_status") != "selected" or request.get("target") != selection["path"] or request.get("target_sha256") != selection["sha256"] or request.get("selected_candidate_id") != selection["candidate_id"]:
        raise ProjectError("sandbox selection record is stale")
    if state_chapter.get("sha256") != selection["sha256"] or manifest_chapter.get("sha256") != selection["sha256"]:
        raise ProjectError("sandbox chapter record is stale")
    pointer_path = root / "state" / "current-story-state.json"
    if run.get("prior_current_story_state") is None:
        if pointer_path.exists():
            raise ProjectError("sandbox current story state pointer changed")
    elif not pointer_path.is_file() or sha256(pointer_path) != run.get("prior_current_story_state_sha256"):
        raise ProjectError("sandbox current story state pointer changed")
    derived_states = [item for item in state.get("story_states", []) if item.get("sandbox_run_id") == run_id]
    if {item["id"] for item in derived_states} != set(run.get("story_state_ids", [])) or any(item.get("status") != "proposed" for item in derived_states):
        raise ProjectError("sandbox story state records mismatch")

    next_state = json.loads(json.dumps(state))
    next_manifest = yaml.safe_load(yaml.safe_dump(manifest, sort_keys=False))
    next_request = next(item for item in next_state["ai_writing_requests"] if item.get("id") == selection["request_id"])
    next_request.update({"target_status": "planned", "target_sha256": None})
    for key in ("selected_candidate_id", "selected_candidate_sha256", "selection_reference", "selection_reference_sha256"):
        next_request.pop(key, None)
    next_state["chapters"] = [item for item in next_state["chapters"] if item.get("id") != selection["chapter_id"]]
    next_manifest["chapters"] = [item for item in next_manifest["chapters"] if item.get("id") != selection["chapter_id"]]
    next_state["story_states"] = [item for item in next_state.get("story_states", []) if item.get("sandbox_run_id") != run_id]
    next_run = next(item for item in next_state["sandbox_runs"] if item.get("id") == run_id)
    next_run.update({"status": "rolled_back", "rollback_reference": rollback_reference, "rollback_reference_sha256": rollback_hash})
    backup_target = target.with_name(f".{target.name}.rollback")
    try:
        os.replace(target, backup_target)
        (root / "state" / "state.json").write_text(json.dumps(next_state, indent=2) + "\n", encoding="utf-8")
        (root / "authority-manifest.yaml").write_text(yaml.safe_dump(next_manifest, sort_keys=False), encoding="utf-8")
        backup_target.unlink()
    except OSError as exc:
        if backup_target.exists():
            os.replace(backup_target, target)
        raise ProjectError(f"atomic sandbox rollback failed: {exc}") from exc
    print(f"rolled back sandbox run: {run_id}\nworking_prose: removed\nevidence: preserved")
    return 0


def cmd_confirm_story_state(root: Path, record_id: str, approval_reference: str) -> int:
    project, _, state = validate(root)
    if project.get("execution_mode", "author-led") == "sandbox":
        raise ProjectError("sandbox mode blocks story-state confirmation")
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    record = next((item for item in state.get("story_states", []) if item.get("id") == record_id), None)
    if not record or record.get("status") != "proposed":
        raise ProjectError(f"story state is unavailable for confirmation: {record_id}")
    require_decision_binding(root, approval_reference, record_id, record["snapshot_sha256"], "story state")
    reject_reused_approval(state, approval_reference)
    record["status"] = "author-approved"
    record["approval_reference"] = approval_reference
    record["approval_reference_sha256"] = approval_hash
    pointer = {"schema_version": 1, "story_state_id": record_id, "snapshot": record["snapshot"], "snapshot_sha256": record["snapshot_sha256"], "approval_reference": approval_reference, "approval_reference_sha256": approval_hash}
    (root / "state" / "current-story-state.json").write_text(json.dumps(pointer, indent=2) + "\n", encoding="utf-8")
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"confirmed story state: {record_id}")
    return 0


def chapter_records(root: Path, state: dict, manifest: dict, chapter: str) -> tuple[dict, dict]:
    canonical = canonical_project_relative(root, chapter, "chapter")
    state_record = next((item for item in state.get("chapters", []) if item.get("path") == canonical), None)
    manifest_record = next((item for item in manifest.get("chapters", []) if item.get("path") == canonical), None)
    if not state_record or not manifest_record:
        raise ProjectError(f"unregistered chapter: {canonical}")
    chapter_path = project_path(root, canonical, "chapter")
    if not chapter_path.is_file() or sha256(chapter_path) != state_record.get("sha256") or sha256(chapter_path) != manifest_record.get("sha256"):
        raise ProjectError(f"chapter hash mismatch: {canonical}")
    return state_record, manifest_record


def write_project_state(root: Path, state: dict, manifest: dict) -> None:
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    (root / "authority-manifest.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")


def approval_artifact(root: Path, reference: str, expected_hash: str | None = None) -> tuple[str, str]:
    canonical = canonical_project_relative(root, reference, "approval reference")
    path = project_path(root, canonical, "approval reference")
    if not path.is_file() or not path.read_text(encoding="utf-8").strip():
        raise ProjectError("approval reference must name a non-empty in-project decision artifact")
    actual_hash = sha256(path)
    if expected_hash is not None and actual_hash != expected_hash:
        raise ProjectError(f"approval reference hash mismatch: {canonical}")
    return canonical, actual_hash


def require_decision_binding(
    root: Path, reference: str, record_id: str, artifact_hash: str, label: str, artifact_label: str = "snapshot",
) -> None:
    """Require an author decision to identify the immutable artifact it promotes."""
    text = project_path(root, reference, "approval reference").read_text(encoding="utf-8")
    if record_id not in text or artifact_hash not in text:
        raise ProjectError(f"approval reference must name the {label} id and {artifact_label} hash")


def reject_reused_approval(state: dict, reference: str) -> None:
    for chapter in state.get("chapters", []):
        if reference in {chapter.get("approval_reference"), chapter.get("lock_reference")}:
            raise ProjectError("approval decision artifact is already used by a lifecycle gate")
    for candidate in state.get("release_candidates", []):
        if reference == candidate.get("approval_reference"):
            raise ProjectError("approval decision artifact is already used by a lifecycle gate")
    for request in state.get("ai_writing_requests", []):
        if reference in {request.get("approval_reference"), request.get("selection_reference")}:
            raise ProjectError("approval decision artifact is already used by a lifecycle gate")
    for candidate in state.get("ai_writing_candidates", []):
        if reference == candidate.get("approval_reference"):
            raise ProjectError("approval decision artifact is already used by a lifecycle gate")
    for diagnostic in state.get("diagnostics", []):
        if reference == diagnostic.get("approval_reference"):
            raise ProjectError("approval decision artifact is already used by a lifecycle gate")
    for decision in state.get("factory_decisions", []):
        if reference == decision.get("approval_reference"):
            raise ProjectError("approval decision artifact is already used by a lifecycle gate")


def cmd_approve_chapter(root: Path, chapter: str, approval_reference: str) -> int:
    project, manifest, state = validate(root)
    if project.get("execution_mode", "author-led") == "sandbox":
        raise ProjectError("sandbox mode blocks chapter approval")
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    reject_reused_approval(state, approval_reference)
    state_record, manifest_record = chapter_records(root, state, manifest, chapter)
    if state_record.get("status") != "draft" or manifest_record.get("status") != "draft":
        raise ProjectError("only draft chapters may be approved")
    require_decision_binding(root, approval_reference, state_record["id"], state_record["sha256"], "chapter", "chapter")
    for record in (state_record, manifest_record):
        record["status"] = "author-approved"
        record["canon_status"] = "author-approved"
        record["approval_reference"] = approval_reference
        record["approval_reference_sha256"] = approval_hash
    write_project_state(root, state, manifest)
    print(f"approved chapter: {chapter}")
    return 0


def cmd_lock_chapter(root: Path, chapter: str, approval_reference: str) -> int:
    project, manifest, state = validate(root)
    if project.get("execution_mode", "author-led") == "sandbox":
        raise ProjectError("sandbox mode blocks chapter lock")
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    reject_reused_approval(state, approval_reference)
    state_record, manifest_record = chapter_records(root, state, manifest, chapter)
    if state_record.get("status") != "author-approved" or manifest_record.get("status") != "author-approved":
        raise ProjectError("only author-approved chapters may be locked")
    require_decision_binding(root, approval_reference, state_record["id"], state_record["sha256"], "chapter", "chapter")
    for record in (state_record, manifest_record):
        record["status"] = "locked"
        record["lock_reference"] = approval_reference
        record["lock_reference_sha256"] = approval_hash
    write_project_state(root, state, manifest)
    print(f"locked chapter: {chapter}")
    return 0


def cmd_reopen_chapter(root: Path, chapter: str, approval_reference: str) -> int:
    """Reopen locked prose only with an author decision and explicit release invalidation."""
    project, manifest, state = validate(root)
    if project.get("execution_mode", "author-led") == "sandbox":
        raise ProjectError("sandbox mode blocks chapter reopening")
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    reject_reused_approval(state, approval_reference)
    state_record, manifest_record = chapter_records(root, state, manifest, chapter)
    if state_record.get("status") != "locked" or manifest_record.get("status") != "locked":
        raise ProjectError("only locked chapters may be reopened")
    require_decision_binding(root, approval_reference, state_record["id"], state_record["sha256"], "chapter", "chapter")
    dependent_releases = [
        candidate for candidate in state.get("release_candidates", [])
        if any(item.get("path") == state_record["path"] for item in candidate.get("chapters", []))
    ]
    if any(candidate.get("status") == "author-approved" for candidate in dependent_releases):
        raise ProjectError("cannot reopen a chapter in an author-approved release candidate")
    for candidate in dependent_releases:
        if candidate.get("status") == "proposed":
            require_decision_binding(root, approval_reference, candidate["id"], candidate["manifest_sha256"], "release", "release manifest")
            candidate["status"] = "invalidated"
            candidate["invalidation_reference"] = approval_reference
            candidate["invalidation_reference_sha256"] = approval_hash
    invalidated_story_states = []
    for story_state in state.get("story_states", []):
        if story_state.get("status") != "author-approved":
            continue
        if any(source.get("path") == state_record["path"] and source.get("sha256") == state_record["sha256"] for source in story_state.get("source_chapters", [])):
            story_state["status"] = "invalidated"
            story_state["invalidation"] = {
                "reopened_chapter_id": state_record["id"],
                "reopened_chapter_path": state_record["path"],
                "reopened_chapter_sha256": state_record["sha256"],
                "reference": approval_reference,
                "reference_sha256": approval_hash,
            }
            invalidated_story_states.append(story_state["id"])
    invalidated_diagnostics = []
    for diagnostic in state.get("diagnostics", []):
        context_path = project_path(root, diagnostic.get("context_manifest", ""), "diagnostic context")
        context = json.loads(context_path.read_text(encoding="utf-8"))
        context_depends_on_chapter = any(
            item.get("path") == state_record["path"] and item.get("sha256") == state_record["sha256"]
            for item in context.get("files", [])
        )
        if diagnostic.get("status") != "invalidated" and (diagnostic.get("target") == state_record["path"] or context_depends_on_chapter):
            invalidation = {
                "reopened_chapter_id": state_record["id"],
                "reopened_chapter_path": state_record["path"],
                "reopened_chapter_sha256": state_record["sha256"],
                "reference": approval_reference,
                "reference_sha256": approval_hash,
            }
            diagnostic["status"] = "invalidated"
            diagnostic["invalidation"] = invalidation
            operation = next((item for item in state.get("operations", []) if item.get("id") == diagnostic.get("operation_id")), None)
            if operation:
                operation["status"] = "invalidated"
                operation["invalidation"] = invalidation
            invalidated_diagnostics.append(diagnostic["id"])
    for record in (state_record, manifest_record):
        record["status"] = "draft"
        record["canon_status"] = "not-canon"
        record.pop("lock_reference", None)
        record.pop("lock_reference_sha256", None)
    write_project_state(root, state, manifest)
    pointer_path = root / "state" / "current-story-state.json"
    if pointer_path.is_file():
        pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
        if pointer.get("story_state_id") in invalidated_story_states:
            pointer_path.unlink()
    print(f"reopened chapter: {chapter}\ndependent release candidates invalidated: {sum(item.get('status') == 'invalidated' for item in dependent_releases)}\ndependent story states invalidated: {len(invalidated_story_states)}\ndependent diagnostics invalidated: {len(invalidated_diagnostics)}")
    return 0


def expected_release_scope(root: Path, project: dict) -> tuple[str, str, list[dict]]:
    reference = project.get("release", {}).get("expected_chapter_manifest")
    if not isinstance(reference, str) or not reference:
        raise ProjectError("release expected chapter manifest is required")
    canonical = canonical_project_relative(root, reference, "release expected chapter manifest")
    path = project_path(root, canonical, "release expected chapter manifest")
    if not path.is_file():
        raise ProjectError("release expected chapter manifest is required")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProjectError(f"invalid release expected chapter manifest: {exc.msg}") from exc
    chapters = payload.get("chapters") if payload.get("project_id") == project.get("project_id") else None
    if not isinstance(chapters, list) or not chapters:
        raise ProjectError("invalid release expected chapter manifest")
    return canonical, sha256(path), chapters


def cmd_create_release_candidate(root: Path, record_id: str, chapters: list[str]) -> int:
    project, manifest, state = validate(root)
    if project.get("execution_mode", "author-led") == "sandbox":
        raise ProjectError("sandbox mode blocks release-candidate creation")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", record_id):
        raise ProjectError("release candidate id must contain only lowercase letters, numbers, and hyphens")
    if any(item.get("id") == record_id for item in state.get("release_candidates", [])):
        raise ProjectError(f"release candidate id already exists: {record_id}")
    entries = []
    for chapter in chapters:
        state_record, manifest_record = chapter_records(root, state, manifest, chapter)
        if state_record.get("status") != "locked" or manifest_record.get("status") != "locked":
            raise ProjectError("release candidates require locked chapters")
        canonical_chapter = state_record["path"]
        if any(item["path"] == canonical_chapter for item in entries):
            raise ProjectError("release candidates cannot repeat chapters")
        entries.append({"path": canonical_chapter, "sha256": state_record["sha256"]})
    if not entries:
        raise ProjectError("release candidates require at least one chapter")
    expected_chapters = project.get("manuscript", {}).get("expected_chapters")
    if not isinstance(expected_chapters, int) or expected_chapters <= 0 or state.get("expected_chapters") != expected_chapters:
        raise ProjectError("release chapter count is not a positive project/state match")
    if len(entries) != expected_chapters:
        raise ProjectError("release candidate must contain the complete configured chapter count")
    scope_path, scope_hash, scope_chapters = expected_release_scope(root, project)
    if entries != scope_chapters:
        raise ProjectError("release candidate chapters must exactly match the expected chapter manifest")
    release_relative = f"release/{record_id}.json"
    release_path = project_path(root, release_relative, "release manifest")
    release_path.parent.mkdir(parents=True, exist_ok=True)
    release_path.write_text(json.dumps({"schema_version": 1, "id": record_id, "project_id": state["project_id"], "chapters": entries}, indent=2) + "\n", encoding="utf-8")
    state.setdefault("release_candidates", []).append({"id": record_id, "manifest": release_relative, "manifest_sha256": sha256(release_path), "expected_chapter_manifest": {"path": scope_path, "sha256": scope_hash}, "chapters": entries, "status": "proposed", "approval_reference": None})
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"created release candidate: {record_id}\nstatus: proposed")
    return 0


def cmd_approve_release(root: Path, record_id: str, approval_reference: str) -> int:
    project, _, state = validate(root)
    if project.get("execution_mode", "author-led") == "sandbox":
        raise ProjectError("sandbox mode blocks release approval")
    approval_reference, approval_hash = approval_artifact(root, approval_reference)
    reject_reused_approval(state, approval_reference)
    candidate = next((item for item in state.get("release_candidates", []) if item.get("id") == record_id), None)
    if not candidate or candidate.get("status") != "proposed":
        raise ProjectError(f"release candidate is unavailable for approval: {record_id}")
    require_decision_binding(root, approval_reference, record_id, candidate["manifest_sha256"], "release", "release manifest")
    candidate["status"] = "author-approved"
    candidate["approval_reference"] = approval_reference
    candidate["approval_reference_sha256"] = approval_hash
    (root / "state" / "state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"approved release candidate: {record_id}")
    return 0


def cmd_export_obsidian(root: Path, note_path: Path) -> int:
    project, manifest, state = validate(root)
    if not note_path.is_file():
        raise ProjectError(f"missing Obsidian note: {note_path}")
    content = note_path.read_text(encoding="utf-8")
    begin = "<!-- AUTHOR_OS_STATUS:BEGIN -->"
    end = "<!-- AUTHOR_OS_STATUS:END -->"
    begin_count = content.count(begin)
    end_count = content.count(end)
    if begin_count != end_count or begin_count > 1:
        raise ProjectError("Obsidian status markers must be one paired set")
    authority_hashes = [
        f"  - `{entry['id']}`: `{sha256(project_path(root, entry['path'], 'authority source'))}`"
        for entry in manifest.get("sources", [])
    ]
    context_manifests = []
    for context_path in sorted((root / "state").glob("context-*.json")):
        context_manifests.append(
            f"  - `{context_path.name}`: `{sha256(context_path)}`"
        )
    generated = "\n".join(
        [
            begin,
            "## Machine-verified status",
            "",
            f"- Project: {project['title']}",
            f"- Project ID: `{project['project_id']}`",
            f"- lifecycle: `{state.get('lifecycle', 'unknown')}`",
            f"- expected_chapters: `{project.get('manuscript', {}).get('expected_chapters')}`",
            f"- chapters_recorded: `{len(state.get('chapters', []))}`",
            f"- authority_sources: `{len(manifest.get('sources', []))}`",
            f"- open_decisions: `{len(manifest.get('open_decisions', []))}`",
            f"- repository_validation: `PASS`",
            f"- Repository: `{root}`",
            "- authority_hashes:",
            *authority_hashes,
            "- context_manifests:",
            *(context_manifests or ["  - none"]),
            "",
            "This section is generated by `author_os export-obsidian`. Do not edit inside the markers.",
            end,
        ]
    )
    if begin_count == 0:
        updated = content.rstrip() + "\n\n" + generated + "\n"
    else:
        pattern = re.compile(re.escape(begin) + r".*?" + re.escape(end), re.DOTALL)
        updated = pattern.sub(lambda _: generated, content, count=1)
    note_path.write_text(updated, encoding="utf-8")
    print(f"exported: {note_path}")
    print(f"project_id: {project['project_id']}")
    return 0


def cmd_init(destination: Path, title: str, genre: str, author: str, project_id: str | None) -> int:
    if destination.exists():
        raise ProjectError(f"destination already exists: {destination}")
    template = Path(__file__).resolve().parent / "author_os_template"
    if not template.is_dir():
        raise ProjectError(f"template not found: {template}")
    if not title.strip():
        raise ProjectError("title must not be empty")
    if not genre.strip():
        raise ProjectError("genre must not be empty")
    if not author.strip():
        raise ProjectError("author must not be empty")
    stable_id = project_id or re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", stable_id):
        raise ProjectError("project_id must contain only lowercase letters, numbers, and hyphens")
    try:
        shutil.copytree(template, destination)
    except OSError as exc:
        raise ProjectError(f"could not initialize destination: {exc}") from exc
    project_path = destination / "project.yaml"
    project = load_yaml(project_path)
    project.update({"project_id": stable_id, "title": title, "author": author, "status": "idea"})
    project["genre"]["primary"] = genre
    project["genre"]["secondary"] = []
    project["genre"]["packs"] = []
    project["genre"]["reader_promise"] = ""
    project["manuscript"]["expected_chapters"] = None
    project_path.write_text(yaml.safe_dump(project, sort_keys=False), encoding="utf-8")

    manifest_path = destination / "authority-manifest.yaml"
    manifest = load_yaml(manifest_path)
    manifest["project_id"] = stable_id
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")

    state_path = destination / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state.update({
        "project_id": stable_id,
        "lifecycle": "idea",
        "expected_chapters": None,
        "factory_artifacts": [{"path": "factory.yaml", "sha256": sha256(destination / "factory.yaml")}],
    })
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"initialised: {title}")
    print(f"project_id: {stable_id}")
    print(f"destination: {destination}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="author_os")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "status", "inventory"):
        command = subparsers.add_parser(name)
        command.add_argument("project", type=Path)
        if name == "inventory":
            command.add_argument("--record-hashes", action="store_true")
    command = subparsers.add_parser("build-context")
    command.add_argument("project", type=Path)
    command.add_argument("--pack", required=True)
    command = subparsers.add_parser("request-ai-writing")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--mode", required=True)
    command.add_argument("--target", required=True)
    command.add_argument("--objective", required=True)
    command.add_argument("--allowed-change", action="append", required=True)
    command.add_argument("--protected", action="append", required=True)
    command.add_argument("--source", action="append", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("register-ai-candidate")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--request-id", required=True)
    command.add_argument("--candidate", required=True)
    command.add_argument("--provider", required=True)
    command.add_argument("--model", required=True)
    command.add_argument("--parameters-json", required=True)
    command = subparsers.add_parser("decide-ai-candidate")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--status", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("select-ai-candidate")
    command.add_argument("project", type=Path)
    command.add_argument("--id", "--candidate-id", dest="candidate_id", required=True)
    command.add_argument("--destination", required=True)
    command.add_argument("--selection-reference", "--selection-decision-reference", dest="selection_reference", required=True)
    command.add_argument("--sandbox-run-id")
    for name in ("register-diagnostic", "run-diagnostic"):
        command = subparsers.add_parser(name)
        command.add_argument("project", type=Path)
        command.add_argument("--id", required=True)
        command.add_argument("--lane", required=True)
        command.add_argument("--target", required=True)
        command.add_argument("--report", required=True)
        command.add_argument("--provider", required=True)
        command.add_argument("--model", required=True)
        command.add_argument("--parameters-json", required=True)
        command.add_argument("--context-pack", default="diagnostic")
    command = subparsers.add_parser("decide-diagnostic")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--status", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("register-idea")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--proposal", required=True)
    command = subparsers.add_parser("decide-idea")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--status", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("register-factory-decision")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--brief", required=True)
    command.add_argument("--artifact", action="append", default=[])
    command.add_argument("--repository-artifact", action="append", default=[])
    command = subparsers.add_parser("decide-factory-change")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--status", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("reconcile-factory-decision-approval")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command = subparsers.add_parser("complete-factory-change")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command = subparsers.add_parser("migrate-factory-baseline")
    command.add_argument("project", type=Path)
    command = subparsers.add_parser("register-rereview")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--target", required=True)
    command.add_argument("--finding-class", required=True)
    command.add_argument("--report", required=True)
    command = subparsers.add_parser("register-audience-hypothesis")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--input", required=True)
    command.add_argument("--report", required=True)
    command.add_argument("--provider", required=True)
    command.add_argument("--model", required=True)
    command.add_argument("--parameters-json", required=True)
    command = subparsers.add_parser("register-worldbuilding")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--proposal", required=True)
    command = subparsers.add_parser("build-scene-index")
    command.add_argument("project", type=Path)
    command.add_argument("--chapter", required=True)
    command = subparsers.add_parser("register-chapter-context")
    command.add_argument("project", type=Path)
    command.add_argument("--chapter", required=True)
    command.add_argument("--context", required=True)
    command = subparsers.add_parser("build-chapter-context")
    command.add_argument("project", type=Path)
    command.add_argument("--chapter", required=True)
    command = subparsers.add_parser("register-structural-review")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--lane", required=True)
    command.add_argument("--target", required=True)
    command.add_argument("--report", required=True)
    command.add_argument("--provider", required=True)
    command.add_argument("--model", required=True)
    command.add_argument("--parameters-json", required=True)
    command = subparsers.add_parser("register-story-anatomy")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--source", required=True)
    command.add_argument("--report", required=True)
    command.add_argument("--provider", required=True)
    command.add_argument("--model", required=True)
    command.add_argument("--parameters-json", required=True)
    command = subparsers.add_parser("lint-prose")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--target", required=True)
    command.add_argument("--controls", required=True)
    command.add_argument("--report", required=True)
    command = subparsers.add_parser("register-story-state")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--chapter", action="append", required=True)
    command.add_argument("--snapshot", required=True)
    command.add_argument("--sandbox-run-id")
    command = subparsers.add_parser("rollback-sandbox-run")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--rollback-reference", required=True)
    command = subparsers.add_parser("confirm-story-state")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("approve-chapter")
    command.add_argument("project", type=Path)
    command.add_argument("--chapter", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("lock-chapter")
    command.add_argument("project", type=Path)
    command.add_argument("--chapter", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("reopen-chapter")
    command.add_argument("project", type=Path)
    command.add_argument("--chapter", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("create-release-candidate")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--chapter", action="append", required=True)
    command = subparsers.add_parser("approve-release")
    command.add_argument("project", type=Path)
    command.add_argument("--id", required=True)
    command.add_argument("--approval-reference", required=True)
    command = subparsers.add_parser("init")
    command.add_argument("--title", required=True)
    command.add_argument("--genre", required=True)
    command.add_argument("--author", required=True)
    command.add_argument("--project-id")
    command.add_argument("--destination", type=Path, required=True)
    command = subparsers.add_parser("export-obsidian")
    command.add_argument("project", type=Path)
    command.add_argument("--note", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init":
            return cmd_init(args.destination.resolve(), args.title, args.genre, args.author, args.project_id)
        root = args.project.resolve()
        if args.command == "export-obsidian":
            return cmd_export_obsidian(root, args.note.resolve())
        if args.command == "validate":
            return cmd_validate(root)
        if args.command == "status":
            return cmd_status(root)
        if args.command == "inventory":
            return cmd_inventory(root, args.record_hashes)
        if args.command == "request-ai-writing":
            return cmd_request_ai_writing(root, args.id, args.mode, args.target, args.objective, args.allowed_change, args.protected, args.source, args.approval_reference)
        if args.command == "register-ai-candidate":
            return cmd_register_ai_candidate(root, args.id, args.request_id, args.candidate, args.provider, args.model, args.parameters_json)
        if args.command == "decide-ai-candidate":
            return cmd_decide_ai_candidate(root, args.id, args.status, args.approval_reference)
        if args.command == "select-ai-candidate":
            return cmd_select_ai_candidate(root, args.candidate_id, args.destination, args.selection_reference, args.sandbox_run_id)
        if args.command in {"register-diagnostic", "run-diagnostic"}:
            return cmd_register_diagnostic(
                root,
                args.id,
                args.lane,
                args.target,
                args.report,
                args.provider,
                args.model,
                args.parameters_json,
                args.context_pack,
            )
        if args.command == "decide-diagnostic":
            return cmd_decide_diagnostic(root, args.id, args.status, args.approval_reference)
        if args.command == "register-idea":
            return cmd_register_idea(root, args.id, args.proposal)
        if args.command == "decide-idea":
            return cmd_decide_idea(root, args.id, args.status, args.approval_reference)
        if args.command == "register-factory-decision":
            return cmd_register_factory_decision(root, args.id, args.brief, args.artifact, args.repository_artifact)
        if args.command == "decide-factory-change":
            return cmd_decide_factory_change(root, args.id, args.status, args.approval_reference)
        if args.command == "reconcile-factory-decision-approval":
            return cmd_reconcile_factory_decision_approval(root, args.id)
        if args.command == "complete-factory-change":
            return cmd_complete_factory_change(root, args.id)
        if args.command == "migrate-factory-baseline":
            return cmd_migrate_factory_baseline(root)
        if args.command == "register-rereview":
            return cmd_register_rereview(root, args.id, args.target, args.finding_class, args.report)
        if args.command == "register-audience-hypothesis":
            return cmd_register_audience_hypothesis(root, args.id, args.input, args.report, args.provider, args.model, args.parameters_json)
        if args.command == "register-worldbuilding":
            return cmd_register_worldbuilding(root, args.id, args.proposal)
        if args.command == "build-scene-index":
            return cmd_build_scene_index(root, args.chapter)
        if args.command == "register-chapter-context":
            return cmd_register_chapter_context(root, args.chapter, args.context)
        if args.command == "build-chapter-context":
            return cmd_build_chapter_context(root, args.chapter)
        if args.command == "register-structural-review":
            return cmd_register_structural_review(root, args.id, args.lane, args.target, args.report, args.provider, args.model, args.parameters_json)
        if args.command == "register-story-anatomy":
            return cmd_register_story_anatomy(root, args.id, args.source, args.report, args.provider, args.model, args.parameters_json)
        if args.command == "lint-prose":
            return cmd_lint_prose(root, args.id, args.target, args.controls, args.report)
        if args.command == "register-story-state":
            return cmd_register_story_state(root, args.id, args.chapter, args.snapshot, args.sandbox_run_id)
        if args.command == "rollback-sandbox-run":
            return cmd_rollback_sandbox_run(root, args.id, args.rollback_reference)
        if args.command == "confirm-story-state":
            return cmd_confirm_story_state(root, args.id, args.approval_reference)
        if args.command == "approve-chapter":
            return cmd_approve_chapter(root, args.chapter, args.approval_reference)
        if args.command == "lock-chapter":
            return cmd_lock_chapter(root, args.chapter, args.approval_reference)
        if args.command == "reopen-chapter":
            return cmd_reopen_chapter(root, args.chapter, args.approval_reference)
        if args.command == "create-release-candidate":
            return cmd_create_release_candidate(root, args.id, args.chapter)
        if args.command == "approve-release":
            return cmd_approve_release(root, args.id, args.approval_reference)
        return cmd_build_context(root, args.pack)
    except ProjectError as exc:
        print(f"validation: FAIL\nerror: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
