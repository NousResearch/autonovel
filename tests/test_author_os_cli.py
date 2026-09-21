import json
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "test_projects" / "author_os_smoke_test"
CLI = ROOT / "author_os.py"


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(CLI), *args, str(PROJECT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def write_approval(project: Path, name: str) -> str:
    relative = f"decisions/{name}.md"
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {name}\n\nAuthor-approved decision.\n", encoding="utf-8")
    return relative


def write_story_state_approval(project: Path, name: str, state_id: str, snapshot: Path) -> str:
    relative = f"decisions/{name}.md"
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    snapshot_hash = __import__("hashlib").sha256(snapshot.read_bytes()).hexdigest()
    path.write_text(
        f"# {name}\n\nAuthor approves story state: {state_id}\nSnapshot hash: {snapshot_hash}\n",
        encoding="utf-8",
    )
    return relative


def write_chapter_approval(project: Path, name: str, chapter_path: str) -> str:
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    chapter = next(item for item in state["chapters"] if item["path"] == chapter_path)
    relative = f"decisions/{name}.md"
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"# {name}\n\nAuthor approves chapter: {chapter['id']}\nChapter hash: {chapter['sha256']}\n",
        encoding="utf-8",
    )
    return relative


def write_release_approval(project: Path, name: str, release_id: str) -> str:
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    candidate = next(item for item in state["release_candidates"] if item["id"] == release_id)
    relative = f"decisions/{name}.md"
    path = project / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"# {name}\n\nAuthor approves release: {release_id}\nRelease manifest hash: {candidate['manifest_sha256']}\n",
        encoding="utf-8",
    )
    return relative


def test_validate_accepts_complete_project():
    result = run_cli("validate")
    assert result.returncode == 0
    assert "validation: PASS" in result.stdout
    assert "smoke-test-salt-meridian" in result.stdout


def test_synthetic_release_rehearsal_fixture_is_valid_and_non_book_specific():
    fixture = ROOT / "test_projects" / "author_os_release_rehearsal"

    result = run_cli_project("validate", fixture)

    assert result.returncode == 0, result.stdout
    project = yaml.safe_load((fixture / "project.yaml").read_text(encoding="utf-8"))
    assert project["project_id"] == "synthetic-release-rehearsal"
    assert "covenant" not in (fixture / "README.md").read_text(encoding="utf-8").lower()


def test_ci_validates_synthetic_release_fixture_not_private_pilot():
    workflow = (ROOT / ".github" / "workflows" / "author-os.yml").read_text(encoding="utf-8")

    assert "test_projects/author_os_release_rehearsal" in workflow
    assert "covenant-cycle-broken-covenants-pilot" not in workflow


def test_status_reports_lifecycle_and_decisions():
    result = run_cli("status")
    assert result.returncode == 0
    assert "lifecycle: foundation" in result.stdout
    assert "open_decisions: 1" in result.stdout


def test_inventory_reports_hashed_authority_sources():
    result = run_cli("inventory")
    assert result.returncode == 0
    assert "authority_sources: 11" in result.stdout
    assert "sha256:" in result.stdout


def test_build_context_writes_hashable_manifest(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    result = subprocess.run(
        [sys.executable, str(CLI), "build-context", str(project), "--pack", "foundation"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    manifest_path = project / "state" / "context-foundation.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["pack"] == "foundation"
    assert manifest["files"]
    assert all(item["sha256"] for item in manifest["files"])


def test_validate_rejects_missing_authority_path(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    (project / "project" / "brief.md").unlink()
    result = subprocess.run(
        [sys.executable, str(CLI), "validate", str(project)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "missing" in result.stdout.lower()


def test_init_creates_valid_project_from_template(tmp_path):
    destination = tmp_path / "new-book"
    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "init",
            "--title",
            "The Glass Orchard",
            "--genre",
            "fantasy",
            "--author",
            "Leon",
            "--project-id",
            "glass-orchard",
            "--destination",
            str(destination),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "initialised: The Glass Orchard" in result.stdout
    check = subprocess.run(
        [sys.executable, str(CLI), "validate", str(destination)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert check.returncode == 0
    project = yaml.safe_load((destination / "project.yaml").read_text(encoding="utf-8"))
    assert project["title"] == "The Glass Orchard"
    assert project["genre"]["primary"] == "fantasy"
    assert project["project_id"] == "glass-orchard"


def test_init_refuses_existing_destination(tmp_path):
    destination = tmp_path / "existing"
    destination.mkdir()
    (destination / "keep.txt").write_text("do not overwrite", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "init",
            "--title",
            "Another Book",
            "--genre",
            "fantasy",
            "--author",
            "Leon",
            "--destination",
            str(destination),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "already exists" in result.stdout.lower()
    assert (destination / "keep.txt").read_text(encoding="utf-8") == "do not overwrite"


def test_export_obsidian_updates_only_generated_section(tmp_path):
    note = tmp_path / "Project Hub.md"
    note.write_text(
        "# Project Hub\n\nHuman-authored decision remains here.\n\n"
        "<!-- AUTHOR_OS_STATUS:BEGIN -->\nold\n<!-- AUTHOR_OS_STATUS:END -->\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "export-obsidian",
            str(PROJECT),
            "--note",
            str(note),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    content = note.read_text(encoding="utf-8")
    assert "Human-authored decision remains here." in content
    assert "lifecycle: `foundation`" in content
    assert "open_decisions: `1`" in content
    assert "authority_hashes:" in content
    assert "context_manifests:" in content
    assert content.count("AUTHOR_OS_STATUS:BEGIN") == 1
    assert "old" not in content


def test_export_obsidian_rejects_unpaired_markers(tmp_path):
    note = tmp_path / "Project Hub.md"
    note.write_text("# Project Hub\n\n<!-- AUTHOR_OS_STATUS:BEGIN -->\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "export-obsidian",
            str(PROJECT),
            "--note",
            str(note),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "paired" in result.stdout.lower()


def test_validate_rejects_tampered_chapter_hash(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    chapter = project / "chapters" / "ch01" / "scene-01-draft.md"
    chapter.write_text(chapter.read_text(encoding="utf-8") + "\nchanged\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CLI), "validate", str(project)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "hash mismatch" in result.stdout.lower()


def test_build_context_rejects_missing_required_input(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    context_path = project / "context-packs.yaml"
    context = yaml.safe_load(context_path.read_text(encoding="utf-8"))
    context["packs"]["test_required"] = {"required": ["nonexistent-required.md"], "optional": []}
    context_path.write_text(yaml.safe_dump(context, sort_keys=False), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CLI), "build-context", str(project), "--pack", "test_required"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "required context file missing" in result.stdout.lower()


def test_validate_rejects_tampered_diagnostic_report(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    report = project / "diagnostics" / "editorial-diagnosis-ch01-scene01.md"
    report.write_text(report.read_text(encoding="utf-8") + "\nchanged\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CLI), "validate", str(project)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "diagnostic report hash mismatch" in result.stdout.lower()


def test_validate_rejects_missing_diagnostic_report(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    (project / "diagnostics" / "adversarial-reader-ch01-scene01.md").unlink()
    result = subprocess.run(
        [sys.executable, str(CLI), "validate", str(project)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "missing diagnostic report" in result.stdout.lower()


def test_register_diagnostic_records_reproducible_receipt(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    (project / "context-packs.yaml").write_text("""schema_version: 1
packs:
  diagnostic-targeted:
    target: chapters/ch01/scene-01-draft.md
    required:
      - chapters/ch01/scene-01-draft.md
      - project/canon.md
      - project/state.md
""", encoding="utf-8")
    report = project / "diagnostics" / "new-editorial-report.md"
    report.write_text("# Editorial report\n\nA proposal, not canon.\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "register-diagnostic",
            str(project),
            "--id",
            "diag-new-editorial",
            "--lane",
            "editorial",
            "--target",
            "chapters/ch01/scene-01-draft.md",
            "--report",
            "diagnostics/new-editorial-report.md",
            "--provider",
            "local-reviewer",
            "--model",
            "review-model-1",
            "--parameters-json",
            '{"temperature": 0}',
            "--context-pack",
            "diagnostic-targeted",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    diagnostic = next(item for item in state["diagnostics"] if item["id"] == "diag-new-editorial")
    operation = next(item for item in state["operations"] if item["id"] == diagnostic["operation_id"])
    assert diagnostic["status"] == "proposed"
    assert diagnostic["report_sha256"]
    assert operation["provider"] == "local-reviewer"
    assert operation["model"] == "review-model-1"
    assert operation["parameters"] == {"temperature": 0}
    assert operation["input_manifest"]["path"] == "state/context-diagnostic-targeted.json"
    assert operation["output_artifacts"] == [{"path": "diagnostics/new-editorial-report.md", "sha256": diagnostic["report_sha256"]}]
    check = subprocess.run(
        [sys.executable, str(CLI), "validate", str(project)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert check.returncode == 0, check.stdout


def test_decide_diagnostic_records_hash_bound_author_disposition(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    decision_reference = write_approval(project, "decision-diagnostic-editorial")
    result = run_cli_project(
        "decide-diagnostic", project,
        "--id", "diag-ch01-scene01-editorial",
        "--status", "accepted",
        "--approval-reference", decision_reference,
    )
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    diagnostic = next(item for item in state["diagnostics"] if item["id"] == "diag-ch01-scene01-editorial")
    assert diagnostic["status"] == "accepted"
    assert diagnostic["approval_reference"] == decision_reference
    assert diagnostic["approval_reference_sha256"]
    assert run_cli_project("validate", project).returncode == 0


def test_register_diagnostic_rejects_context_pack_without_explicit_target_binding(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    (project / "context-packs.yaml").write_text("""schema_version: 1
packs:
  diagnostic:
    required:
      - project/canon.md
""", encoding="utf-8")
    report = project / "diagnostics" / "new-editorial-report.md"
    report.write_text("# Editorial report\n\nA proposal, not canon.\n", encoding="utf-8")
    result = run_cli_project(
        "register-diagnostic", project, "--id", "diag-unbound", "--lane", "editorial",
        "--target", "chapters/ch01/scene-01-draft.md", "--report", "diagnostics/new-editorial-report.md",
        "--provider", "local-reviewer", "--model", "review-model-1", "--parameters-json", "{}",
    )
    assert result.returncode != 0
    assert "explicitly bind the target" in result.stdout.lower()


def test_validate_rejects_tampered_registered_diagnostic_receipt(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    report = project / "diagnostics" / "new-editorial-report.md"
    report.write_text("# Editorial report\n", encoding="utf-8")
    registered = subprocess.run(
        [
            sys.executable, str(CLI), "register-diagnostic", str(project),
            "--id", "diag-new-editorial", "--lane", "editorial",
            "--target", "chapters/ch01/scene-01-draft.md",
            "--report", "diagnostics/new-editorial-report.md",
            "--provider", "local-reviewer", "--model", "review-model-1",
            "--parameters-json", "{}",
        ],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert registered.returncode == 0, registered.stdout
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["operations"][-1]["output_artifacts"][0]["sha256"] = "tampered"
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    check = subprocess.run(
        [sys.executable, str(CLI), "validate", str(project)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert check.returncode != 0
    assert "operation output hash mismatch" in check.stdout.lower()


def test_run_diagnostic_alias_registers_target_hash(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    report = project / "diagnostics" / "new-reader-report.md"
    report.write_text("# Reader report\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable, str(CLI), "run-diagnostic", str(project),
            "--id", "diag-new-reader", "--lane", "adversarial_reader",
            "--target", "chapters/ch01/scene-01-draft.md",
            "--report", "diagnostics/new-reader-report.md",
            "--provider", "local-reviewer", "--model", "review-model-1",
            "--parameters-json", "{}",
        ],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    diagnostic = next(item for item in state["diagnostics"] if item["id"] == "diag-new-reader")
    assert diagnostic["target_sha256"]
    assert subprocess.run([sys.executable, str(CLI), "validate", str(project)], cwd=ROOT).returncode == 0


def test_register_diagnostic_uses_explicit_context_pack(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    packs_path = project / "context-packs.yaml"
    packs = yaml.safe_load(packs_path.read_text(encoding="utf-8"))
    packs["packs"]["ch01-revelation"] = {
        "required": ["chapters/ch01/scene-01-draft.md", "project/outline.md"],
        "optional": [],
        "target": "chapters/ch01/scene-01-draft.md",
        "exclude_by_default": ["future_chapter_prose"],
    }
    packs_path.write_text(yaml.safe_dump(packs, sort_keys=False), encoding="utf-8")
    report = project / "diagnostics" / "ch01-revelation.md"
    report.write_text("# Revelation report\n\nProposal only.\n", encoding="utf-8")

    result = run_cli_project(
        "run-diagnostic", project,
        "--id", "diag-ch01-revelation", "--lane", "revelation_foreshadowing",
        "--target", "chapters/ch01/scene-01-draft.md",
        "--report", "diagnostics/ch01-revelation.md",
        "--provider", "local-reviewer", "--model", "review-model-1",
        "--parameters-json", "{}", "--context-pack", "ch01-revelation",
    )
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    diagnostic = next(item for item in state["diagnostics"] if item["id"] == "diag-ch01-revelation")
    operation = next(item for item in state["operations"] if item["id"] == diagnostic["operation_id"])
    assert diagnostic["context_manifest"] == "state/context-ch01-revelation.json"
    assert operation["input_manifest"]["path"] == "state/context-ch01-revelation.json"
    manifest = json.loads((project / diagnostic["context_manifest"]).read_text(encoding="utf-8"))
    assert manifest["target_artifact"]["path"] == "chapters/ch01/scene-01-draft.md"


def test_register_diagnostic_rejects_path_traversal(tmp_path):
    project = tmp_path / "project"
    import shutil

    shutil.copytree(PROJECT, project)
    result = subprocess.run(
        [
            sys.executable, str(CLI), "register-diagnostic", str(project),
            "--id", "diag-traversal", "--lane", "editorial",
            "--target", "../outside.md", "--report", "diagnostics/new.md",
            "--provider", "local-reviewer", "--model", "review-model-1",
            "--parameters-json", "{}",
        ],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "path" in result.stdout.lower()


def run_cli_project(*args, cwd=ROOT):
    return subprocess.run([sys.executable, str(CLI), *map(str, args)], cwd=cwd, capture_output=True, text=True)


def test_sandbox_mode_blocks_chapter_and_story_state_promotion(tmp_path):
    import shutil

    project = tmp_path / "sandbox-project"
    shutil.copytree(PROJECT, project)
    project_file = project / "project.yaml"
    project_file.write_text(project_file.read_text(encoding="utf-8") + "\nexecution_mode: sandbox\n", encoding="utf-8")

    snapshot = project / "candidates" / "sandbox-state.md"
    snapshot.write_text("# Sandbox state\n\n- Proposed only.\n", encoding="utf-8")
    assert run_cli_project(
        "register-story-state", project, "--id", "sandbox-state-ch01",
        "--chapter", "chapters/ch01/scene-01-draft.md", "--snapshot", "candidates/sandbox-state.md",
    ).returncode == 0

    approval = write_approval(project, "decision-sandbox-promotion")
    for command in (
        ("approve-chapter", "--chapter", "chapters/ch01/scene-01-draft.md", "--approval-reference", approval),
        ("lock-chapter", "--chapter", "chapters/ch01/scene-01-draft.md", "--approval-reference", approval),
        ("confirm-story-state", "--id", "sandbox-state-ch01", "--approval-reference", approval),
    ):
        result = run_cli_project(*command, project)
        assert result.returncode != 0
        assert "sandbox" in (result.stdout + result.stderr).lower()

    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["chapters"][0]["status"] == "draft"
    assert state["story_states"][0]["status"] == "proposed"
    assert not (project / "state" / "current-story-state.json").exists()


def test_migrate_factory_baseline_adds_allowlisted_runtime_artifacts(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    result = run_cli_project("migrate-factory-baseline", project)
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["factory_baseline_version"] == 4
    artifacts = {(item["scope"], item["path"]): item for item in state["factory_artifacts"]}
    assert {
        ("project", "factory.yaml"),
        ("repository", "author_os.py"),
        ("repository", "tests/test_author_os_cli.py"),
    }.issubset(artifacts)
    assert all(item["sha256"] for item in artifacts.values())
    assert run_cli_project("validate", project).returncode == 0


def test_migrate_factory_baseline_covers_template_and_ci_controls(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)

    result = run_cli_project("migrate-factory-baseline", project)

    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    repository_paths = {
        item["path"] for item in state["factory_artifacts"] if item["scope"] == "repository"
    }
    assert {
        "author_os_template/context-packs.yaml",
        "author_os_template/schemas/operation.schema.yaml",
        ".github/workflows/author-os.yml",
        "tests/test_author_os_cli.py",
    }.issubset(repository_paths)
    assert run_cli_project("validate", project).returncode == 0


def test_release_baseline_covers_every_factory_control_except_itself():
    lines = (ROOT / "release-baseline.sha256").read_text(encoding="utf-8").splitlines()
    baseline_paths = {line.split(" *", 1)[1] for line in lines if " *" in line}
    expected_factory_controls = {
        ".github/workflows/author-os.yml", "author_os.py", "author_os_template/README.md",
        "author_os_template/agent-lanes.yaml", "author_os_template/authority-manifest.yaml",
        "author_os_template/context-packs.yaml", "author_os_template/factory.yaml",
        "author_os_template/project.yaml", "author_os_template/release/README.md",
        "author_os_template/schemas/finding.schema.yaml", "author_os_template/schemas/operation.schema.yaml",
        "author_os_template/state/state.json", "pyproject.toml", "tests/test_author_os_cli.py", "uv.lock",
    }

    assert baseline_paths == expected_factory_controls
    assert {"pyproject.toml", "uv.lock"}.issubset(baseline_paths)
    assert "release-baseline.sha256" not in baseline_paths
    assert any("does not hash itself" in line.lower() for line in lines[:3])


def test_validate_rejects_unsupported_repository_factory_artifact(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["factory_baseline_version"] = 2
    state["factory_artifacts"] = [
        {"scope": "project", "path": "factory.yaml", "sha256": state["factory_artifacts"][0]["sha256"]},
        {"scope": "repository", "path": "outside.py", "sha256": "0" * 64},
    ]
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    result = run_cli_project("validate", project)

    assert result.returncode != 0
    assert "unsupported repository factory artifact" in result.stdout.lower()


def test_validate_rejects_non_integer_factory_baseline_version(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["factory_baseline_version"] = True
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    result = run_cli_project("validate", project)

    assert result.returncode != 0
    assert "unsupported factory baseline version" in result.stdout.lower()


def test_migrate_factory_baseline_is_idempotent_only_when_v2_hashes_match(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    assert run_cli_project("migrate-factory-baseline", project).returncode == 0
    assert run_cli_project("migrate-factory-baseline", project).returncode == 0
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["factory_artifacts"][1]["sha256"] = "0" * 64
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    result = run_cli_project("migrate-factory-baseline", project)

    assert result.returncode != 0
    assert "factory artifact hash mismatch" in result.stdout.lower()


def test_validate_rejects_authority_path_escape(tmp_path):
    import shutil
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    manifest_path = project / "authority-manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    manifest["sources"][0]["path"] = "../outside.md"
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "path" in result.stdout.lower()


def test_build_context_rejects_context_path_escape(tmp_path):
    import shutil
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    packs_path = project / "context-packs.yaml"
    packs = yaml.safe_load(packs_path.read_text(encoding="utf-8"))
    packs["packs"]["diagnostic"]["optional"].append("../outside.md")
    packs_path.write_text(yaml.safe_dump(packs, sort_keys=False), encoding="utf-8")
    result = run_cli_project("build-context", project, "--pack", "diagnostic")
    assert result.returncode != 0
    assert "path" in result.stdout.lower()


def test_validate_rejects_tampered_hashed_authority_source(tmp_path):
    import shutil
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    assert run_cli_project("inventory", project, "--record-hashes").returncode == 0
    source = project / "project" / "brief.md"
    source.write_text(source.read_text(encoding="utf-8") + "\nchanged\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "authority source hash mismatch" in result.stdout.lower()


def test_validate_rejects_duplicate_diagnostic_ids(tmp_path):
    import shutil
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["diagnostics"].append(dict(state["diagnostics"][0]))
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "duplicate diagnostic id" in result.stdout.lower()


def test_validate_rejects_unknown_diagnostic_lane(tmp_path):
    import shutil
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["diagnostics"][0]["lane"] = "undefined"
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "unknown diagnostic lane" in result.stdout.lower()


def test_validate_rejects_diagnostic_without_operation_receipt(tmp_path):
    import shutil
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    del state["diagnostics"][0]["operation_id"]
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "operation receipt" in result.stdout.lower()


def test_validate_rejects_duplicate_state_chapter_ids(tmp_path):
    import shutil
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["chapters"].append(dict(state["chapters"][0]))
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "duplicate chapter id" in result.stdout.lower()


def test_validate_rejects_cross_collection_manifest_id_collision(tmp_path):
    import shutil
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    manifest_path = project / "authority-manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    manifest["chapters"][0]["id"] = manifest["sources"][0]["id"]
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "duplicate project id" in result.stdout.lower()


def test_register_idea_keeps_proposal_outside_canon_and_requires_explicit_decision(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    proposal = project / "candidates" / "idea-meridian.md"
    proposal.write_text("# Meridian premise\n\nA proposed premise, not canon.\n", encoding="utf-8")
    registered = run_cli_project(
        "register-idea", project, "--id", "idea-meridian", "--proposal", "candidates/idea-meridian.md"
    )
    assert registered.returncode == 0, registered.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    idea = state["ideas"][0]
    assert idea["status"] == "proposed"
    assert idea["proposal_sha256"]
    assert "premise" not in state
    assert run_cli_project("validate", project).returncode == 0

    decision = run_cli_project(
        "decide-idea", project, "--id", "idea-meridian", "--status", "approved", "--approval-reference", "decision-idea-001"
    )
    assert decision.returncode == 0, decision.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["ideas"][0]["status"] == "approved"
    assert state["ideas"][0]["approval_reference"] == "decision-idea-001"
    assert "premise" not in state


def test_registers_audience_hypothesis_with_receipt_and_never_as_market_fact(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    (project / "candidates" / "blurb-a.md").write_text("A positioning variant.", encoding="utf-8")
    (project / "diagnostics" / "audience-a.md").write_text("# Hypothesis\nNot real reader data.\n", encoding="utf-8")
    result = run_cli_project(
        "register-audience-hypothesis", project, "--id", "audience-a", "--input", "candidates/blurb-a.md",
        "--report", "diagnostics/audience-a.md", "--provider", "simulator", "--model", "model-1", "--parameters-json", '{"segments":["thriller"]}'
    )
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    record = state["audience_hypotheses"][0]
    assert record["status"] == "proposed"
    assert record["evidence_kind"] == "simulated_hypothesis"
    assert run_cli_project("validate", project).returncode == 0


def test_build_scene_index_and_register_world_structural_and_chapter_context_artifacts(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    scene = run_cli_project("build-scene-index", project, "--chapter", "chapters/ch01/scene-01-draft.md")
    assert scene.returncode == 0, scene.stdout
    index = json.loads((project / "state" / "scene-index.json").read_text(encoding="utf-8"))
    assert index["scenes"][0]["source_sha256"]
    assert index["scenes"][0]["canon_status"] == "not-canon"

    ledger = project / "candidates" / "world-meridian.md"
    ledger.write_text("# Meridian registry\nProposal only.\n", encoding="utf-8")
    structural = project / "diagnostics" / "causality.md"
    structural.write_text("# Causality\nA diagnostic proposal.\n", encoding="utf-8")
    context = project / "candidates" / "chapter-01-context.md"
    context.write_text("# Selective chapter context\n", encoding="utf-8")
    assert run_cli_project("register-worldbuilding", project, "--id", "world-meridian", "--proposal", "candidates/world-meridian.md").returncode == 0
    assert run_cli_project("register-structural-review", project, "--id", "causality-01", "--lane", "causality", "--target", "chapters/ch01/scene-01-draft.md", "--report", "diagnostics/causality.md", "--provider", "reviewer", "--model", "model-1", "--parameters-json", "{}").returncode == 0
    assert run_cli_project("register-chapter-context", project, "--chapter", "chapters/ch01/scene-01-draft.md", "--context", "candidates/chapter-01-context.md").returncode == 0
    assert run_cli_project("validate", project).returncode == 0


def test_build_chapter_context_selects_only_local_prior_state_and_controls(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    result = run_cli_project("build-chapter-context", project, "--chapter", "chapters/ch01/scene-01-draft.md")
    assert result.returncode == 0, result.stdout
    manifest = json.loads((project / "state" / "chapter-context-scene-01-draft.json").read_text(encoding="utf-8"))
    paths = {item["path"] for item in manifest["files"]}
    assert "chapters/ch01/scene-01-draft.md" in paths
    assert "project/canon.md" in paths
    assert "project/voice-profile.md" in paths
    assert "project/outline.md" in paths
    assert "future_chapter_prose" in manifest["excluded_by_default"]
    assert run_cli_project("validate", project).returncode == 0


def test_register_story_anatomy_is_private_abstract_and_receipt_bound(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    source = project / "candidates" / "reference-notes.md"
    source.write_text("# Reference notes\n\nAuthor-supplied private notes.\n", encoding="utf-8")
    report = project / "diagnostics" / "story-anatomy.md"
    report.write_text("# Abstract narrative functions\n\nPrivate craft analysis; not a generation prompt.\n", encoding="utf-8")
    result = run_cli_project(
        "register-story-anatomy", project, "--id", "anatomy-reference-a",
        "--source", "candidates/reference-notes.md", "--report", "diagnostics/story-anatomy.md",
        "--provider", "researcher", "--model", "model-1", "--parameters-json", '{"method":"scene-functions"}'
    )
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    anatomy = state["story_anatomy"][0]
    assert anatomy["status"] == "proposed"
    assert anatomy["use"] == "private_craft_analysis"
    assert anatomy["may_generate_prose"] is False
    assert anatomy["may_promote_canon"] is False
    assert anatomy["source_sha256"]
    assert anatomy["report_sha256"]
    assert run_cli_project("validate", project).returncode == 0


def test_validate_rejects_tampered_story_anatomy_report(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    (project / "candidates" / "reference.md").write_text("notes", encoding="utf-8")
    report = project / "diagnostics" / "anatomy.md"
    report.write_text("abstract analysis", encoding="utf-8")
    registered = run_cli_project(
        "register-story-anatomy", project, "--id", "anatomy-a", "--source", "candidates/reference.md",
        "--report", "diagnostics/anatomy.md", "--provider", "researcher", "--model", "model-1", "--parameters-json", "{}"
    )
    assert registered.returncode == 0, registered.stdout
    report.write_text("tampered", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "story anatomy report hash mismatch" in result.stdout.lower()


def test_story_state_ledger_requires_author_confirmation_before_current_context(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    snapshot = project / "candidates" / "ch01-story-state.json"
    snapshot.write_text(json.dumps({
        "schema_version": 1,
        "as_written_facts": [{"fact": "Mara observed an unrecognised settlement.", "evidence": "chapters/ch01/scene-01-draft.md#L12-L30"}],
        "chronology": [{"event": "Mara reaches the settlement", "status": "observed"}],
        "knowledge_state": [{"character": "Mara", "fact": "settlement is absent from map", "status": "observed"}],
        "open_questions": ["Why is the settlement absent from the grid?"]
    }, indent=2), encoding="utf-8")
    registered = run_cli_project(
        "register-story-state", project, "--id", "state-ch01", "--chapter", "chapters/ch01/scene-01-draft.md",
        "--snapshot", "candidates/ch01-story-state.json"
    )
    assert registered.returncode == 0, registered.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["story_states"][0]["status"] == "proposed"
    assert not (project / "state" / "current-story-state.json").exists()

    confirmed = run_cli_project(
        "confirm-story-state", project, "--id", "state-ch01",
        "--approval-reference", write_story_state_approval(project, "decision-state-001", "state-ch01", snapshot),
    )
    assert confirmed.returncode == 0, confirmed.stdout
    current = json.loads((project / "state" / "current-story-state.json").read_text(encoding="utf-8"))
    assert current["story_state_id"] == "state-ch01"
    assert current["approval_reference"] == "decisions/decision-state-001.md"

    context = run_cli_project("build-chapter-context", project, "--chapter", "chapters/ch01/scene-01-draft.md")
    assert context.returncode == 0, context.stdout
    manifest = json.loads((project / "state" / "chapter-context-scene-01-draft.json").read_text(encoding="utf-8"))
    assert "state/current-story-state.json" in {item["path"] for item in manifest["files"]}
    assert run_cli_project("validate", project).returncode == 0


def test_confirm_story_state_requires_decision_to_name_state_and_snapshot_hash(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    snapshot = project / "candidates" / "state.md"
    snapshot.write_text("# State\n\n- Mara reaches the settlement.\n", encoding="utf-8")
    assert run_cli_project(
        "register-story-state", project, "--id", "state-ch01",
        "--chapter", "chapters/ch01/scene-01-draft.md", "--snapshot", "candidates/state.md",
    ).returncode == 0
    decision = write_approval(project, "decision-state-001")

    rejected = run_cli_project(
        "confirm-story-state", project, "--id", "state-ch01", "--approval-reference", decision,
    )

    assert rejected.returncode != 0
    assert "must name the story state id and snapshot hash" in (rejected.stdout + rejected.stderr).lower()
    assert not (project / "state" / "current-story-state.json").exists()
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["story_states"][0]["status"] == "proposed"


def test_validate_rejects_tampered_confirmed_story_state_snapshot(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    snapshot = project / "candidates" / "state.json"
    snapshot.write_text('{"schema_version": 1, "as_written_facts": [], "chronology": [], "knowledge_state": [], "open_questions": []}', encoding="utf-8")
    assert run_cli_project("register-story-state", project, "--id", "state-ch01", "--chapter", "chapters/ch01/scene-01-draft.md", "--snapshot", "candidates/state.json").returncode == 0
    assert run_cli_project(
        "confirm-story-state", project, "--id", "state-ch01",
        "--approval-reference", write_story_state_approval(project, "decision-state-001", "state-ch01", snapshot),
    ).returncode == 0
    snapshot.write_text('{"tampered": true}', encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "story state snapshot hash mismatch" in result.stdout.lower()


def test_confirmed_story_state_uses_canonical_source_chapters_and_pointer(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    snapshot = project / "candidates" / "state.md"
    snapshot.write_text("# State\n\n- Mara reaches the settlement.\n", encoding="utf-8")
    assert run_cli_project(
        "register-story-state", project, "--id", "state-ch01",
        "--chapter", "chapters/ch01/scene-01-draft.md", "--snapshot", "candidates/state.md",
    ).returncode == 0
    assert run_cli_project(
        "confirm-story-state", project, "--id", "state-ch01",
        "--approval-reference", write_story_state_approval(project, "decision-state-001", "state-ch01", snapshot),
    ).returncode == 0
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    record = state["story_states"][0]
    assert record["source_chapters"] == [{
        "path": "chapters/ch01/scene-01-draft.md",
        "sha256": "cc06452fc1020603d48303e7ff263e70e557a7268463ae1906c23dad0a168435",
    }]
    assert record["status"] == "author-approved"
    assert "story_state_snapshots" not in state
    pointer = json.loads((project / "state" / "current-story-state.json").read_text(encoding="utf-8"))
    assert pointer["story_state_id"] == "state-ch01"
    assert run_cli_project("validate", project).returncode == 0


def test_validate_rejects_current_story_state_pointer_with_substituted_snapshot_path(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    snapshot = project / "candidates" / "state.md"
    snapshot.write_text("# State\n\n- Mara reaches the settlement.\n", encoding="utf-8")
    assert run_cli_project(
        "register-story-state", project, "--id", "state-ch01",
        "--chapter", "chapters/ch01/scene-01-draft.md", "--snapshot", "candidates/state.md",
    ).returncode == 0
    assert run_cli_project(
        "confirm-story-state", project, "--id", "state-ch01",
        "--approval-reference", write_story_state_approval(project, "decision-state-001", "state-ch01", snapshot),
    ).returncode == 0
    duplicate = project / "candidates" / "duplicate-state.md"
    duplicate.write_text(snapshot.read_text(encoding="utf-8"), encoding="utf-8")
    pointer_path = project / "state" / "current-story-state.json"
    pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
    pointer["snapshot"] = "candidates/duplicate-state.md"
    pointer_path.write_text(json.dumps(pointer, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "current story state pointer mismatch" in result.stdout.lower()


def test_register_story_state_rejects_unregistered_source_chapter(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    (project / "candidates" / "unregistered.md").write_text("# Unregistered draft\n", encoding="utf-8")
    (project / "candidates" / "state.md").write_text("# State\n", encoding="utf-8")
    result = run_cli_project(
        "register-story-state", project, "--id", "state-unregistered",
        "--chapter", "candidates/unregistered.md", "--snapshot", "candidates/state.md",
    )
    assert result.returncode != 0
    assert "unregistered chapter" in result.stdout.lower()


def test_author_approved_chapter_can_be_locked_and_released_only_after_release_approval(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["expected_chapters"] = 1
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    project_config_path = project / "project.yaml"
    project_config = yaml.safe_load(project_config_path.read_text(encoding="utf-8"))
    project_config["manuscript"]["expected_chapters"] = 1
    project_config["release"] = {"expected_chapter_manifest": "release/expected-chapters.json"}
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    chapter = "chapters/ch01/scene-01-draft.md"
    scope_path = project / "release" / "expected-chapters.json"
    scope_path.write_text(json.dumps({"schema_version": 1, "project_id": project_config["project_id"], "chapters": [{"path": chapter, "sha256": "cc06452fc1020603d48303e7ff263e70e557a7268463ae1906c23dad0a168435"}]}, indent=2) + "\n", encoding="utf-8")
    assert run_cli_project(
        "approve-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "decision-ch01-approve", chapter),
    ).returncode == 0
    assert run_cli_project(
        "lock-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "decision-ch01-lock", chapter),
    ).returncode == 0
    proposed = run_cli_project(
        "create-release-candidate", project, "--id", "release-001", "--chapter", chapter
    )
    assert proposed.returncode == 0, proposed.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    candidate = state["release_candidates"][0]
    assert candidate["status"] == "proposed"
    assert candidate["expected_chapter_manifest"]["path"] == "release/expected-chapters.json"
    assert candidate["chapters"] == [{
        "path": chapter,
        "sha256": "cc06452fc1020603d48303e7ff263e70e557a7268463ae1906c23dad0a168435",
    }]
    assert run_cli_project("validate", project).returncode == 0
    rejected = run_cli_project(
        "approve-release", project, "--id", "release-001", "--approval-reference", write_approval(project, "decision-release-001")
    )
    assert rejected.returncode != 0
    assert "must name the release id and release manifest hash" in (rejected.stdout + rejected.stderr).lower()
    approved = run_cli_project(
        "approve-release", project, "--id", "release-001",
        "--approval-reference", write_release_approval(project, "decision-release-001-approved", "release-001"),
    )
    assert approved.returncode == 0, approved.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["release_candidates"][0]["status"] == "author-approved"
    assert state["release_candidates"][0]["approval_reference"] == "decisions/decision-release-001-approved.md"
    chapter_hash = __import__("hashlib").sha256((project / chapter).read_bytes()).hexdigest()
    reopen_decision = project / "decisions" / "reopen-author-approved-release.md"
    reopen_decision.write_text(f"# Reopen\n\nch01-scene01-draft\n{chapter_hash}\n", encoding="utf-8")
    rejected_reopen = run_cli_project("reopen-chapter", project, "--chapter", chapter, "--approval-reference", "decisions/reopen-author-approved-release.md")
    assert rejected_reopen.returncode != 0
    assert "author-approved release candidate" in rejected_reopen.stdout.lower()
    assert run_cli_project("validate", project).returncode == 0


def test_reopen_locked_chapter_invalidates_proposed_release_candidate(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["expected_chapters"] = 1
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    project_config_path = project / "project.yaml"
    project_config = yaml.safe_load(project_config_path.read_text(encoding="utf-8"))
    project_config["manuscript"]["expected_chapters"] = 1
    project_config["release"] = {"expected_chapter_manifest": "release/expected-chapters.json"}
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    chapter = "chapters/ch01/scene-01-draft.md"
    chapter_hash = __import__("hashlib").sha256((project / chapter).read_bytes()).hexdigest()
    (project / "release" / "expected-chapters.json").write_text(
        json.dumps({"schema_version": 1, "project_id": project_config["project_id"], "chapters": [{"path": chapter, "sha256": chapter_hash}]}, indent=2) + "\n",
        encoding="utf-8",
    )
    assert run_cli_project("approve-chapter", project, "--chapter", chapter, "--approval-reference", write_chapter_approval(project, "approve", chapter)).returncode == 0
    assert run_cli_project("lock-chapter", project, "--chapter", chapter, "--approval-reference", write_chapter_approval(project, "lock", chapter)).returncode == 0
    assert run_cli_project("create-release-candidate", project, "--id", "release-001", "--chapter", chapter).returncode == 0
    manifest_hash = __import__("hashlib").sha256((project / "release" / "release-001.json").read_bytes()).hexdigest()
    decision = project / "decisions" / "reopen-ch01.md"
    decision.write_text(f"# Reopen\n\nch01-scene01-draft\n{chapter_hash}\nrelease-001\n{manifest_hash}\n", encoding="utf-8")

    reopened = run_cli_project("reopen-chapter", project, "--chapter", chapter, "--approval-reference", "decisions/reopen-ch01.md")

    assert reopened.returncode == 0, reopened.stdout
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["chapters"][0]["status"] == "draft"
    assert state["release_candidates"][0]["status"] == "invalidated"
    assert state["release_candidates"][0]["invalidation_reference"] == "decisions/reopen-ch01.md"
    approval = write_release_approval(project, "approve-invalidated-release", "release-001")
    rejected = run_cli_project("approve-release", project, "--id", "release-001", "--approval-reference", approval)
    assert rejected.returncode != 0
    assert "unavailable for approval" in rejected.stdout.lower()
    assert run_cli_project("validate", project).returncode == 0


def test_reopen_locked_chapter_invalidates_dependent_story_state_and_removes_pointer(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    chapter = "chapters/ch01/scene-01-draft.md"
    snapshot = project / "candidates" / "state.md"
    snapshot.write_text("# State\n\n- Mara reaches the settlement.\n", encoding="utf-8")
    assert run_cli_project("register-story-state", project, "--id", "state-ch01", "--chapter", chapter, "--snapshot", "candidates/state.md").returncode == 0
    assert run_cli_project("confirm-story-state", project, "--id", "state-ch01", "--approval-reference", write_story_state_approval(project, "confirm-state", "state-ch01", snapshot)).returncode == 0
    assert run_cli_project("approve-chapter", project, "--chapter", chapter, "--approval-reference", write_chapter_approval(project, "approve", chapter)).returncode == 0
    assert run_cli_project("lock-chapter", project, "--chapter", chapter, "--approval-reference", write_chapter_approval(project, "lock", chapter)).returncode == 0
    chapter_hash = __import__("hashlib").sha256((project / chapter).read_bytes()).hexdigest()
    decision = project / "decisions" / "reopen-ch01.md"
    decision.write_text(f"# Reopen\n\nch01-scene01-draft\n{chapter_hash}\n", encoding="utf-8")

    reopened = run_cli_project("reopen-chapter", project, "--chapter", chapter, "--approval-reference", "decisions/reopen-ch01.md")

    assert reopened.returncode == 0, reopened.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    record = state["story_states"][0]
    assert record["status"] == "invalidated"
    assert record["invalidation"] == {
        "reopened_chapter_id": "ch01-scene01-draft", "reopened_chapter_path": chapter, "reopened_chapter_sha256": chapter_hash,
        "reference": "decisions/reopen-ch01.md", "reference_sha256": __import__("hashlib").sha256(decision.read_bytes()).hexdigest(),
    }
    assert not (project / "state" / "current-story-state.json").exists()
    assert run_cli_project("validate", project).returncode == 0


def test_reopen_locked_chapter_invalidates_dependent_diagnostic_and_context_receipt(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    chapter = "chapters/ch01/scene-01-draft.md"
    report = project / "diagnostics" / "review.md"
    report.write_text("# Review\n", encoding="utf-8")
    assert run_cli_project("register-diagnostic", project, "--id", "diag-ch01", "--lane", "editorial", "--target", chapter, "--report", "diagnostics/review.md", "--provider", "reviewer", "--model", "model-1", "--parameters-json", "{}").returncode == 0
    assert run_cli_project("approve-chapter", project, "--chapter", chapter, "--approval-reference", write_chapter_approval(project, "approve", chapter)).returncode == 0
    assert run_cli_project("lock-chapter", project, "--chapter", chapter, "--approval-reference", write_chapter_approval(project, "lock", chapter)).returncode == 0
    chapter_hash = __import__("hashlib").sha256((project / chapter).read_bytes()).hexdigest()
    decision = project / "decisions" / "reopen-ch01.md"
    decision.write_text(f"# Reopen\n\nch01-scene01-draft\n{chapter_hash}\n", encoding="utf-8")

    reopened = run_cli_project("reopen-chapter", project, "--chapter", chapter, "--approval-reference", "decisions/reopen-ch01.md")

    assert reopened.returncode == 0, reopened.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    diagnostic = state["diagnostics"][0]
    operation = next(item for item in state["operations"] if item["id"] == diagnostic["operation_id"])
    assert diagnostic["status"] == "invalidated"
    assert diagnostic["invalidation"]["reopened_chapter_id"] == "ch01-scene01-draft"
    assert operation["status"] == "invalidated"
    assert operation["invalidation"] == diagnostic["invalidation"]
    assert run_cli_project("validate", project).returncode == 0


def test_two_chapter_release_rehearsal_requires_complete_ordered_locked_manifest(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    chapter_one = "chapters/ch01/scene-01-draft.md"
    chapter_two = "chapters/ch02/scene-01-draft.md"
    chapter_two_path = project / chapter_two
    chapter_two_path.parent.mkdir()
    chapter_two_path.write_text("# Chapter Two\n\nA second locked rehearsal chapter.\n", encoding="utf-8")
    chapter_two_hash = __import__("hashlib").sha256(chapter_two_path.read_bytes()).hexdigest()
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["expected_chapters"] = 2
    state["chapters"].append({"id": "ch02-scene01-draft", "path": chapter_two, "revision": 1, "status": "draft", "canon_status": "not-canon", "sha256": chapter_two_hash})
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    manifest_path = project / "authority-manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    manifest["chapters"].append({"id": "ch02-scene01-draft", "path": chapter_two, "revision": 1, "status": "draft", "canon_status": "not-canon", "sha256": chapter_two_hash})
    manifest_path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    project_config_path = project / "project.yaml"
    project_config = yaml.safe_load(project_config_path.read_text(encoding="utf-8"))
    project_config["manuscript"]["expected_chapters"] = 2
    project_config["release"] = {"expected_chapter_manifest": "release/expected-chapters.json"}
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    chapter_one_hash = __import__("hashlib").sha256((project / chapter_one).read_bytes()).hexdigest()
    (project / "release" / "expected-chapters.json").write_text(
        json.dumps({"schema_version": 1, "project_id": project_config["project_id"], "chapters": [{"path": chapter_one, "sha256": chapter_one_hash}, {"path": chapter_two, "sha256": chapter_two_hash}]}, indent=2) + "\n",
        encoding="utf-8",
    )
    for chapter, label in ((chapter_one, "one"), (chapter_two, "two")):
        assert run_cli_project("approve-chapter", project, "--chapter", chapter, "--approval-reference", write_chapter_approval(project, f"approve-{label}", chapter)).returncode == 0
        assert run_cli_project("lock-chapter", project, "--chapter", chapter, "--approval-reference", write_chapter_approval(project, f"lock-{label}", chapter)).returncode == 0

    reversed_release = run_cli_project("create-release-candidate", project, "--id", "release-reversed", "--chapter", chapter_two, "--chapter", chapter_one)
    assert reversed_release.returncode != 0
    assert "exactly match the expected chapter manifest" in reversed_release.stdout.lower()
    created = run_cli_project("create-release-candidate", project, "--id", "release-ordered", "--chapter", chapter_one, "--chapter", chapter_two)
    assert created.returncode == 0, created.stdout
    assert run_cli_project("approve-release", project, "--id", "release-ordered", "--approval-reference", write_release_approval(project, "approve-release-ordered", "release-ordered")).returncode == 0
    assert run_cli_project("validate", project).returncode == 0


def test_approve_chapter_requires_decision_to_name_chapter_and_hash(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    chapter = "chapters/ch01/scene-01-draft.md"
    decision = write_approval(project, "decision-approve-ch01")

    rejected = run_cli_project(
        "approve-chapter", project, "--chapter", chapter, "--approval-reference", decision,
    )

    assert rejected.returncode != 0
    assert "must name the chapter id and chapter hash" in (rejected.stdout + rejected.stderr).lower()
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["chapters"][0]["status"] == "draft"


def test_lock_chapter_requires_decision_to_name_chapter_and_hash(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    chapter = "chapters/ch01/scene-01-draft.md"
    assert run_cli_project(
        "approve-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "decision-approve-ch01", chapter),
    ).returncode == 0
    decision = write_approval(project, "decision-lock-ch01")

    rejected = run_cli_project(
        "lock-chapter", project, "--chapter", chapter, "--approval-reference", decision,
    )

    assert rejected.returncode != 0
    assert "must name the chapter id and chapter hash" in (rejected.stdout + rejected.stderr).lower()
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["chapters"][0]["status"] == "author-approved"


def test_sandbox_mode_blocks_release_candidate_and_release_approval(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["expected_chapters"] = 1
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    project_config_path = project / "project.yaml"
    project_config = yaml.safe_load(project_config_path.read_text(encoding="utf-8"))
    project_config["manuscript"]["expected_chapters"] = 1
    project_config["release"] = {"expected_chapter_manifest": "release/expected-chapters.json"}
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    chapter = "chapters/ch01/scene-01-draft.md"
    (project / "release" / "expected-chapters.json").write_text(json.dumps({"schema_version": 1, "project_id": project_config["project_id"], "chapters": [{"path": chapter, "sha256": "cc06452fc1020603d48303e7ff263e70e557a7268463ae1906c23dad0a168435"}]}, indent=2) + "\n", encoding="utf-8")
    assert run_cli_project(
        "approve-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "approve", chapter),
    ).returncode == 0
    assert run_cli_project(
        "lock-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "lock", chapter),
    ).returncode == 0

    project_config["execution_mode"] = "sandbox"
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    blocked_create = run_cli_project("create-release-candidate", project, "--id", "release-sandbox", "--chapter", chapter)
    assert blocked_create.returncode != 0
    assert "sandbox" in (blocked_create.stdout + blocked_create.stderr).lower()

    project_config.pop("execution_mode")
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    assert run_cli_project("create-release-candidate", project, "--id", "release-sandbox", "--chapter", chapter).returncode == 0
    project_config["execution_mode"] = "sandbox"
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    blocked_approval = run_cli_project("approve-release", project, "--id", "release-sandbox", "--approval-reference", write_approval(project, "release-approve"))
    assert blocked_approval.returncode != 0
    assert "sandbox" in (blocked_approval.stdout + blocked_approval.stderr).lower()


def test_validate_rejects_tampered_expected_release_chapter_manifest(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["expected_chapters"] = 1
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    config_path = project / "project.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["manuscript"]["expected_chapters"] = 1
    config["release"] = {"expected_chapter_manifest": "release/expected-chapters.json"}
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    chapter = "chapters/ch01/scene-01-draft.md"
    scope_path = project / "release" / "expected-chapters.json"
    scope_path.write_text(json.dumps({"schema_version": 1, "project_id": config["project_id"], "chapters": [{"path": chapter, "sha256": "cc06452fc1020603d48303e7ff263e70e557a7268463ae1906c23dad0a168435"}]}, indent=2) + "\n", encoding="utf-8")
    assert run_cli_project(
        "approve-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "approve", chapter),
    ).returncode == 0
    assert run_cli_project(
        "lock-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "lock", chapter),
    ).returncode == 0
    assert run_cli_project("create-release-candidate", project, "--id", "release-001", "--chapter", chapter).returncode == 0
    scope_path.write_text(json.dumps({"schema_version": 1, "project_id": config["project_id"], "chapters": []}, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "release expected chapter manifest" in result.stdout.lower()


def test_validate_rejects_reused_persisted_lifecycle_approval(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    chapter = "chapters/ch01/scene-01-draft.md"
    assert run_cli_project(
        "approve-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "approve", chapter),
    ).returncode == 0
    assert run_cli_project(
        "lock-chapter", project, "--chapter", chapter,
        "--approval-reference", write_chapter_approval(project, "lock", chapter),
    ).returncode == 0
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    locked = state["chapters"][0]
    locked["approval_reference"] = locked["lock_reference"]
    locked["approval_reference_sha256"] = locked["lock_reference_sha256"]
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "approval reference" in result.stdout.lower()


def test_lint_prose_reports_project_configured_patterns_with_locations_and_receipt(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    controls = project / "project" / "ai-slop-controls.yaml"
    controls.write_text("""schema_version: 1
flag_phrases:
  - id: stock-tapestry
    phrase: rich tapestry
    rationale: Generic imagery is not part of this project's desired texture.
    severity: advisory
sentence_starter_repeat_threshold: 2
""", encoding="utf-8")
    target = project / "chapters" / "ch01" / "slop-target.md"
    target.write_text("She watched the rich tapestry of lights.\n\nShe waited for the answer.\n\nShe counted the seconds.\n", encoding="utf-8")
    result = run_cli_project(
        "lint-prose", project, "--id", "lint-ch01", "--target", "chapters/ch01/slop-target.md",
        "--controls", "project/ai-slop-controls.yaml", "--report", "diagnostics/lint-ch01.json"
    )
    assert result.returncode == 0, result.stdout
    report = json.loads((project / "diagnostics" / "lint-ch01.json").read_text(encoding="utf-8"))
    assert report["verdict"] == "diagnostic_only"
    assert any(item["rule_id"] == "stock-tapestry" and item["line_start"] == 1 for item in report["findings"])
    assert any(item["rule_id"] == "repeated_sentence_starter" for item in report["findings"])
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["mechanical_lints"][0]["status"] == "proposed"
    assert run_cli_project("validate", project).returncode == 0


def test_validate_rejects_tampered_mechanical_lint_report(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    controls = project / "project" / "ai-slop-controls.yaml"
    controls.write_text("schema_version: 1\nflag_phrases: []\nsentence_starter_repeat_threshold: 3\n", encoding="utf-8")
    report = project / "diagnostics" / "lint.json"
    assert run_cli_project("lint-prose", project, "--id", "lint-ch01", "--target", "chapters/ch01/scene-01-draft.md", "--controls", "project/ai-slop-controls.yaml", "--report", "diagnostics/lint.json").returncode == 0
    report.write_text("{}", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "mechanical lints report hash mismatch" in result.stdout.lower()


def test_register_diagnostic_records_explicit_completion_evidence(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    report = project / "diagnostics" / "evidence.md"
    report.write_text("# Evidence-bearing report\n", encoding="utf-8")
    result = run_cli_project(
        "register-diagnostic", project, "--id", "diag-evidence", "--lane", "editorial",
        "--target", "chapters/ch01/scene-01-draft.md", "--report", "diagnostics/evidence.md",
        "--provider", "reviewer", "--model", "model-1", "--parameters-json", "{}",
    )
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    operation = next(item for item in state["operations"] if item["id"] == "operation-diag-evidence")
    assert operation["completion_evidence"]["verifier"] == "deterministic"
    assert operation["completion_evidence"]["checks"]
    assert operation["completion_evidence"]["observed_results"]
    assert run_cli_project("validate", project).returncode == 0


def test_validate_rejects_operation_without_completion_evidence(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    del state["operations"][0]["completion_evidence"]
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "completion evidence" in result.stdout.lower()


def test_factory_decision_gate_requires_a_complete_brief_and_explicit_approval(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    brief = project / "factory-decisions" / "context-change.md"
    brief.parent.mkdir()
    brief.write_text(
        "# Context pack change\n\n"
        "## Problem and evidence\nA pilot showed missing knowledge boundaries.\n\n"
        "## Smallest viable change\nAdd the approved snapshot to one review pack.\n\n"
        "## Alternatives considered\nManual assembly was slower.\n\n"
        "## Explicit exclusions\nNo prose, canon, or voice controls change.\n\n"
        "## Verification and acceptance criteria\nRun the smoke project and cited-finding fixture.\n\n"
        "## Rollback path\nRestore the prior context-pack definition.\n",
        encoding="utf-8",
    )
    registered = run_cli_project(
        "register-factory-decision", project, "--id", "factory-context-001",
        "--brief", "factory-decisions/context-change.md", "--artifact", "factory.yaml",
    )
    assert registered.returncode == 0, registered.stdout
    rejected = run_cli_project(
        "decide-factory-change", project, "--id", "factory-context-001",
        "--status", "approved", "--approval-reference", "decision-factory-001",
    )
    assert rejected.returncode != 0
    assert "non-empty in-project decision artifact" in (rejected.stdout + rejected.stderr).lower()
    approval = project / "factory-decisions" / "decision-factory-001.md"
    chapter_hash = __import__("hashlib").sha256(
        (project / "chapters" / "ch01" / "scene-01-draft.md").read_bytes()
    ).hexdigest()
    approval.write_text(
        f"# Approve factory-context-001\n\n"
        f"Brief hash: {__import__('hashlib').sha256(brief.read_bytes()).hexdigest()}\n"
        f"Chapter id: ch01-scene01-draft\nChapter hash: {chapter_hash}\n",
        encoding="utf-8",
    )
    approved = run_cli_project(
        "decide-factory-change", project, "--id", "factory-context-001",
        "--status", "approved", "--approval-reference", "factory-decisions/decision-factory-001.md",
    )
    assert approved.returncode == 0, approved.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    decision = state["factory_decisions"][0]
    assert decision["status"] == "approved"
    assert decision["approval_reference"] == "factory-decisions/decision-factory-001.md"
    assert decision["approval_reference_sha256"]
    reused = run_cli_project(
        "approve-chapter", project, "--chapter", "chapters/ch01/scene-01-draft.md",
        "--approval-reference", "factory-decisions/decision-factory-001.md",
    )
    assert reused.returncode != 0
    assert "already used" in (reused.stdout + reused.stderr).lower()
    factory_path = project / "factory.yaml"
    factory_path.write_text(factory_path.read_text(encoding="utf-8") + "\n# approved change\n", encoding="utf-8")
    assert run_cli_project("validate", project).returncode != 0
    completed = run_cli_project("complete-factory-change", project, "--id", "factory-context-001")
    assert completed.returncode == 0, completed.stdout
    assert run_cli_project("validate", project).returncode == 0
    approval.write_text("# Tampered factory decision\n", encoding="utf-8")
    tampered = run_cli_project("validate", project)
    assert tampered.returncode != 0
    assert "approval reference hash mismatch" in (tampered.stdout + tampered.stderr).lower()


def test_reconcile_factory_decision_approval_adds_missing_hash_without_changing_decision(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    brief = project / "factory-decisions" / "context-change.md"
    brief.parent.mkdir()
    brief.write_text(
        "# Context pack change\n\n"
        "## Problem and evidence\nEvidence.\n\n"
        "## Smallest viable change\nOne change.\n\n"
        "## Alternatives considered\nNone.\n\n"
        "## Explicit exclusions\nNo Book changes.\n\n"
        "## Verification and acceptance criteria\nValidate.\n\n"
        "## Rollback path\nRestore.\n",
        encoding="utf-8",
    )
    assert run_cli_project(
        "register-factory-decision", project, "--id", "factory-context-001",
        "--brief", "factory-decisions/context-change.md", "--artifact", "factory.yaml",
    ).returncode == 0
    approval = project / "factory-decisions" / "decision-factory-001.md"
    approval.write_text(
        f"# Approve factory-context-001\n\nBrief hash: {__import__('hashlib').sha256(brief.read_bytes()).hexdigest()}\n",
        encoding="utf-8",
    )
    assert run_cli_project(
        "decide-factory-change", project, "--id", "factory-context-001", "--status", "approved",
        "--approval-reference", "factory-decisions/decision-factory-001.md",
    ).returncode == 0
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["factory_decisions"][0].pop("approval_reference_sha256")
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    reconciled = run_cli_project("reconcile-factory-decision-approval", project, "--id", "factory-context-001")

    assert reconciled.returncode == 0, reconciled.stdout
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["factory_decisions"][0]["approval_reference_sha256"] == __import__("hashlib").sha256(approval.read_bytes()).hexdigest()
    assert run_cli_project("validate", project).returncode == 0
    state["factory_decisions"][0].pop("approval_reference_sha256")
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    before = state_path.read_bytes()
    factory_path = project / "factory.yaml"
    factory_path.write_text(factory_path.read_text(encoding="utf-8") + "\n# drift\n", encoding="utf-8")

    failed = run_cli_project("reconcile-factory-decision-approval", project, "--id", "factory-context-001")

    assert failed.returncode != 0
    assert state_path.read_bytes() == before


def test_register_factory_decision_records_allowlisted_repository_artifact(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    brief = project / "factory-decisions" / "repository-change.md"
    brief.parent.mkdir()
    brief.write_text(
        "# Repository change\n\n"
        "## Problem and evidence\nEvidence.\n\n"
        "## Smallest viable change\nOne change.\n\n"
        "## Alternatives considered\nNone.\n\n"
        "## Explicit exclusions\nNo Book changes.\n\n"
        "## Verification and acceptance criteria\nValidate.\n\n"
        "## Rollback path\nRestore.\n",
        encoding="utf-8",
    )

    registered = run_cli_project(
        "register-factory-decision", project, "--id", "factory-repository-001",
        "--brief", "factory-decisions/repository-change.md", "--artifact", "factory.yaml",
        "--repository-artifact", "author_os.py",
    )

    assert registered.returncode == 0, registered.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    artifacts = state["factory_decisions"][0]["artifacts"]
    assert {item["scope"] for item in artifacts} == {"project", "repository"}
    assert next(item for item in artifacts if item["scope"] == "repository")["path"] == "author_os.py"
    assert run_cli_project("validate", project).returncode == 0


def test_rereview_circuit_breaker_blocks_the_next_similar_review_and_preserves_the_third(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    for number in range(1, 4):
        report = project / "diagnostics" / f"rereview-{number}.md"
        report.write_text(f"# Re-review {number}\n", encoding="utf-8")
        result = run_cli_project(
            "register-rereview", project, "--id", f"rereview-{number}",
            "--target", "chapters/ch01/scene-01-draft.md",
            "--finding-class", "character-knowledge-boundary",
            "--report", f"diagnostics/rereview-{number}.md",
        )
        assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert [item["cycle"] for item in state["rereviews"]] == [1, 2, 3]
    assert state["rereviews"][-1]["status"] == "blocked_on_author"
    fourth_report = project / "diagnostics" / "rereview-4.md"
    fourth_report.write_text("# Re-review 4\n", encoding="utf-8")
    blocked = run_cli_project(
        "register-rereview", project, "--id", "rereview-4",
        "--target", "chapters/ch01/scene-01-draft.md",
        "--finding-class", "character-knowledge-boundary",
        "--report", "diagnostics/rereview-4.md",
    )
    assert blocked.returncode != 0
    assert "circuit breaker" in blocked.stdout.lower()
    assert run_cli_project("validate", project).returncode == 0


def test_rereview_circuit_breaker_normalizes_target_aliases_and_finding_class_whitespace(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    for number in range(1, 4):
        report = project / "diagnostics" / f"alias-rereview-{number}.md"
        report.write_text(f"# Re-review {number}\n", encoding="utf-8")
        result = run_cli_project(
            "register-rereview", project, "--id", f"alias-rereview-{number}",
            "--target", "./chapters/ch01/scene-01-draft.md" if number == 2 else "chapters/ch01/scene-01-draft.md",
            "--finding-class", " Knowledge-\tBoundary " if number == 2 else "knowledge-boundary",
            "--report", f"diagnostics/alias-rereview-{number}.md",
        )
        assert result.returncode == 0, result.stdout
    report = project / "diagnostics" / "alias-rereview-4.md"
    report.write_text("# Re-review 4\n", encoding="utf-8")
    blocked = run_cli_project(
        "register-rereview", project, "--id", "alias-rereview-4",
        "--target", "./chapters/ch01/scene-01-draft.md", "--finding-class", " knowledge-boundary ",
        "--report", "diagnostics/alias-rereview-4.md",
    )
    assert blocked.returncode != 0
    assert "circuit breaker" in blocked.stdout.lower()


def test_validate_rejects_factory_change_when_the_baseline_is_removed(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    del state["factory_artifacts"]
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    factory_path = project / "factory.yaml"
    factory_path.write_text(factory_path.read_text(encoding="utf-8") + "\n# unapproved\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "factory artifacts" in result.stdout.lower()


def test_validate_rejects_orphan_non_diagnostic_operation(tmp_path):
    import hashlib
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    report = project / "diagnostics" / "orphan-audience.md"
    report.write_text("# Orphan\n", encoding="utf-8")
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["operations"].append({
        "id": "operation-orphan-audience", "kind": "audience_hypothesis", "provider": "reviewer", "model": "model-1",
        "parameters": {}, "input_artifact": {"path": "project/brief.md", "sha256": hashlib.sha256((project / "project" / "brief.md").read_bytes()).hexdigest()},
        "output_artifacts": [{"path": "diagnostics/orphan-audience.md", "sha256": hashlib.sha256(report.read_bytes()).hexdigest()}],
        "completion_evidence": {"verifier": "deterministic", "checks": ["exists"], "observed_results": ["exists"]},
        "approval_reference": None, "status": "completed",
    })
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    result = run_cli_project("validate", project)
    assert result.returncode != 0
    assert "orphan" in result.stdout.lower()


def test_rereview_registration_counts_canonicalized_legacy_records(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    for number in range(1, 4):
        report = project / "diagnostics" / f"legacy-rereview-{number}.md"
        report.write_text(f"# Re-review {number}\n", encoding="utf-8")
        assert run_cli_project(
            "register-rereview", project, "--id", f"legacy-rereview-{number}",
            "--target", "chapters/ch01/scene-01-draft.md", "--finding-class", "knowledge-boundary",
            "--report", f"diagnostics/legacy-rereview-{number}.md",
        ).returncode == 0
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    for record in state["rereviews"]:
        record["target"] = "./chapters/ch01/scene-01-draft.md"
        record["finding_class"] = " Knowledge\tBoundary "
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    assert run_cli_project("validate", project).returncode == 0
    report = project / "diagnostics" / "legacy-rereview-4.md"
    report.write_text("# Re-review 4\n", encoding="utf-8")
    result = run_cli_project(
        "register-rereview", project, "--id", "legacy-rereview-4",
        "--target", "chapters/ch01/scene-01-draft.md", "--finding-class", " knowledge boundary ",
        "--report", "diagnostics/legacy-rereview-4.md",
    )
    assert result.returncode != 0
    assert "circuit breaker" in result.stdout.lower()


def test_ai_writing_request_and_candidate_are_hash_bound_and_need_separate_author_decisions(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    request_decision = write_approval(project, "decision-rewrite-request")
    request = run_cli_project(
        "request-ai-writing", project,
        "--id", "rewrite-ch01-opening",
        "--mode", "rewrite",
        "--target", "chapters/ch01/scene-01-draft.md",
        "--objective", "Increase tension in the opening without changing events.",
        "--allowed-change", "pacing",
        "--allowed-change", "scene-level prose",
        "--protected", "plot events",
        "--protected", "canon facts",
        "--source", "project/canon.md",
        "--source", "project/voice-profile.md",
        "--approval-reference", request_decision,
    )
    assert request.returncode == 0, request.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    writing_request = state["ai_writing_requests"][0]
    assert writing_request["status"] == "authorized"
    assert writing_request["output_policy"] == "candidate_only"
    assert writing_request["target_sha256"]
    assert writing_request["approval_reference"] == request_decision

    candidate_path = project / "candidates" / "rewrite-ch01-opening-v1.md"
    candidate_path.write_text("# Rewrite candidate\n\nCandidate prose only.\n", encoding="utf-8")
    candidate = run_cli_project(
        "register-ai-candidate", project,
        "--id", "rewrite-ch01-opening-v1",
        "--request-id", "rewrite-ch01-opening",
        "--candidate", "candidates/rewrite-ch01-opening-v1.md",
        "--provider", "test-provider",
        "--model", "test-model",
        "--parameters-json", '{"temperature":0.2}',
    )
    assert candidate.returncode == 0, candidate.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    registered = state["ai_writing_candidates"][0]
    assert registered["status"] == "proposed"
    assert registered["candidate_sha256"]
    assert run_cli_project("validate", project).returncode == 0

    accepted = run_cli_project(
        "decide-ai-candidate", project,
        "--id", "rewrite-ch01-opening-v1",
        "--status", "accepted",
        "--approval-reference", write_approval(project, "decision-rewrite-candidate"),
    )
    assert accepted.returncode == 0, accepted.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    assert state["ai_writing_candidates"][0]["status"] == "accepted"
    assert (project / "chapters" / "ch01" / "scene-01-draft.md").read_text(encoding="utf-8") == (PROJECT / "chapters" / "ch01" / "scene-01-draft.md").read_text(encoding="utf-8")
    assert run_cli_project("validate", project).returncode == 0


def test_draft_request_accepts_missing_planned_chapter_target(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    request_decision = write_approval(project, "decision-draft-ch02-request")
    result = run_cli_project(
        "request-ai-writing", project,
        "--id", "draft-ch02",
        "--mode", "draft",
        "--target", "chapters/ch02/chapter-02-draft.md",
        "--objective", "Draft the next chapter as a candidate only.",
        "--allowed-change", "new Chapter 2 prose",
        "--protected", "existing Chapter 1 prose",
        "--source", "project/canon.md",
        "--approval-reference", request_decision,
    )
    assert result.returncode == 0, result.stdout
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    request = state["ai_writing_requests"][0]
    assert request["target"] == "chapters/ch02/chapter-02-draft.md"
    assert request["target_sha256"] is None
    assert request["target_status"] == "planned"
    assert not (project / request["target"]).exists()
    assert run_cli_project("validate", project).returncode == 0


def test_validate_rejects_manual_selected_target_without_selection_record(tmp_path):
    import hashlib
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    request_decision = write_approval(project, "decision-draft-ch02-selection")
    result = run_cli_project(
        "request-ai-writing", project,
        "--id", "draft-ch02-selection",
        "--mode", "draft",
        "--target", "chapters/ch02/chapter-02-draft.md",
        "--objective", "Draft the next chapter as a candidate only.",
        "--allowed-change", "new Chapter 2 prose",
        "--protected", "existing Chapter 1 prose",
        "--source", "project/canon.md",
        "--approval-reference", request_decision,
    )
    assert result.returncode == 0, result.stdout
    selected_target = project / "chapters" / "ch02" / "chapter-02-draft.md"
    selected_target.parent.mkdir(parents=True, exist_ok=True)
    selected_target.write_text("# Chapter 2\n", encoding="utf-8")
    state_path = project / "state" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    request = state["ai_writing_requests"][0]
    request["target_status"] = "selected"
    request["target_sha256"] = hashlib.sha256(selected_target.read_bytes()).hexdigest()
    state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    invalid = run_cli_project("validate", project)
    assert invalid.returncode != 0
    assert "selection record" in invalid.stdout.lower()


def test_ai_writing_request_rejects_missing_protected_scope_and_candidate_tampering(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    missing_scope = run_cli_project(
        "request-ai-writing", project,
        "--id", "bad-rewrite",
        "--mode", "rewrite",
        "--target", "chapters/ch01/scene-01-draft.md",
        "--objective", "Tighten prose.",
        "--allowed-change", "pacing",
        "--source", "project/canon.md",
        "--approval-reference", write_approval(project, "decision-bad-rewrite"),
    )
    assert missing_scope.returncode != 0
    assert "protected" in (missing_scope.stdout + missing_scope.stderr).lower()


def test_select_ai_candidate_atomically_copies_accepted_planned_draft_and_registers_it(tmp_path):
    import hashlib
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    assert run_cli_project(
        "request-ai-writing", project,
        "--id", "draft-ch02-selection",
        "--mode", "draft",
        "--target", "chapters/ch02/chapter-02-draft.md",
        "--objective", "Draft the next chapter as a candidate only.",
        "--allowed-change", "new Chapter 2 prose",
        "--protected", "existing Chapter 1 prose",
        "--source", "project/canon.md",
        "--approval-reference", write_approval(project, "decision-draft-ch02-request"),
    ).returncode == 0
    candidate_path = project / "candidates" / "draft-ch02-v1.md"
    candidate_path.write_bytes(b"# Chapter 2\n\nCandidate prose bytes.\n")
    assert run_cli_project(
        "register-ai-candidate", project,
        "--id", "draft-ch02-v1",
        "--request-id", "draft-ch02-selection",
        "--candidate", "candidates/draft-ch02-v1.md",
        "--provider", "test-provider", "--model", "test-model", "--parameters-json", "{}",
    ).returncode == 0
    assert run_cli_project(
        "decide-ai-candidate", project,
        "--id", "draft-ch02-v1", "--status", "accepted",
        "--approval-reference", write_approval(project, "decision-draft-ch02-candidate"),
    ).returncode == 0
    candidate_hash = hashlib.sha256(candidate_path.read_bytes()).hexdigest()
    selection = project / "decisions" / "decision-draft-ch02-selection.md"
    selection.write_text(f"# Select draft-ch02-v1\n\nCandidate hash: {candidate_hash}\n", encoding="utf-8")

    result = run_cli_project(
        "select-ai-candidate", project,
        "--id", "draft-ch02-v1",
        "--destination", "chapters/ch02/chapter-02-draft.md",
        "--selection-reference", "decisions/decision-draft-ch02-selection.md",
    )

    assert result.returncode == 0, result.stdout
    target = project / "chapters" / "ch02" / "chapter-02-draft.md"
    assert target.read_bytes() == candidate_path.read_bytes()
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    request = state["ai_writing_requests"][0]
    state_chapter = next(item for item in state["chapters"] if item["path"] == "chapters/ch02/chapter-02-draft.md")
    assert request["target_status"] == "selected"
    assert request["target_sha256"] == candidate_hash
    assert request["selection_reference"] == "decisions/decision-draft-ch02-selection.md"
    assert request["selection_reference_sha256"] == hashlib.sha256(selection.read_bytes()).hexdigest()
    assert state_chapter["status"] == "draft"
    assert state_chapter["sha256"] == candidate_hash
    manifest = yaml.safe_load((project / "authority-manifest.yaml").read_text(encoding="utf-8"))
    manifest_chapter = next(item for item in manifest["chapters"] if item["path"] == state_chapter["path"])
    assert manifest_chapter["status"] == state_chapter["status"]
    assert manifest_chapter["sha256"] == state_chapter["sha256"]
    assert run_cli_project("validate", project).returncode == 0


def test_select_ai_candidate_failure_leaves_no_target_or_partial_registry_update(tmp_path):
    import shutil

    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    assert run_cli_project(
        "request-ai-writing", project,
        "--id", "draft-ch02-atomic-failure",
        "--mode", "draft",
        "--target", "chapters/ch02/chapter-02-draft.md",
        "--objective", "Draft the next chapter as a candidate only.",
        "--allowed-change", "new Chapter 2 prose",
        "--protected", "existing Chapter 1 prose",
        "--source", "project/canon.md",
        "--approval-reference", write_approval(project, "decision-draft-ch02-failure-request"),
    ).returncode == 0
    candidate_path = project / "candidates" / "draft-ch02-failure-v1.md"
    candidate_path.write_text("# Chapter 2\n\nCandidate prose.\n", encoding="utf-8")
    assert run_cli_project(
        "register-ai-candidate", project,
        "--id", "draft-ch02-failure-v1", "--request-id", "draft-ch02-atomic-failure",
        "--candidate", "candidates/draft-ch02-failure-v1.md",
        "--provider", "test-provider", "--model", "test-model", "--parameters-json", "{}",
    ).returncode == 0
    assert run_cli_project(
        "decide-ai-candidate", project,
        "--id", "draft-ch02-failure-v1", "--status", "accepted",
        "--approval-reference", write_approval(project, "decision-draft-ch02-failure-candidate"),
    ).returncode == 0
    selection = project / "decisions" / "decision-draft-ch02-failure-selection.md"
    selection.write_text("# Select draft-ch02-failure-v1\n", encoding="utf-8")
    state_path = project / "state" / "state.json"
    manifest_path = project / "authority-manifest.yaml"
    state_before = state_path.read_bytes()
    manifest_before = manifest_path.read_bytes()

    result = run_cli_project(
        "select-ai-candidate", project,
        "--id", "draft-ch02-failure-v1",
        "--destination", "chapters/ch02/chapter-02-draft.md",
        "--selection-reference", "decisions/decision-draft-ch02-failure-selection.md",
    )

    assert result.returncode != 0
    assert not (project / "chapters" / "ch02" / "chapter-02-draft.md").exists()
    assert state_path.read_bytes() == state_before
    assert manifest_path.read_bytes() == manifest_before


def test_rollback_sandbox_run_restores_pointer_and_preserves_evidence(tmp_path):
    import hashlib
    import shutil

    project = tmp_path / "sandbox-project"
    shutil.copytree(PROJECT, project)
    prior_snapshot = project / "candidates" / "prior-state.md"
    prior_snapshot.write_text("# Prior state\n\n- Existing draft state.\n", encoding="utf-8")
    assert run_cli_project(
        "register-story-state", project, "--id", "prior-state",
        "--chapter", "chapters/ch01/scene-01-draft.md", "--snapshot", "candidates/prior-state.md",
    ).returncode == 0
    assert run_cli_project(
        "confirm-story-state", project, "--id", "prior-state",
        "--approval-reference", write_story_state_approval(project, "decision-prior-state", "prior-state", prior_snapshot),
    ).returncode == 0
    pointer_path = project / "state" / "current-story-state.json"
    prior_pointer = pointer_path.read_bytes()
    project_config_path = project / "project.yaml"
    project_config = yaml.safe_load(project_config_path.read_text(encoding="utf-8"))
    project_config["execution_mode"] = "sandbox"
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")

    assert run_cli_project(
        "request-ai-writing", project,
        "--id", "sandbox-draft-ch02", "--mode", "draft",
        "--target", "chapters/ch02/chapter-02-draft.md",
        "--objective", "Draft the next chapter as a candidate only.",
        "--allowed-change", "new Chapter 2 prose", "--protected", "existing Chapter 1 prose",
        "--source", "project/canon.md", "--approval-reference", write_approval(project, "decision-sandbox-request"),
    ).returncode == 0
    candidate_path = project / "candidates" / "sandbox-ch02-v1.md"
    candidate_path.write_bytes(b"# Chapter 2\n\nSandbox candidate prose.\n")
    assert run_cli_project(
        "register-ai-candidate", project, "--id", "sandbox-ch02-v1", "--request-id", "sandbox-draft-ch02",
        "--candidate", "candidates/sandbox-ch02-v1.md", "--provider", "test-provider", "--model", "test-model", "--parameters-json", "{}",
    ).returncode == 0
    assert run_cli_project(
        "decide-ai-candidate", project, "--id", "sandbox-ch02-v1", "--status", "accepted",
        "--approval-reference", write_approval(project, "decision-sandbox-candidate"),
    ).returncode == 0
    candidate_hash = hashlib.sha256(candidate_path.read_bytes()).hexdigest()
    selection = project / "decisions" / "decision-sandbox-selection.md"
    selection.write_text(f"# Select sandbox-ch02-v1\n\nSandbox run: sandbox-run-01\n\nCandidate hash: {candidate_hash}\n", encoding="utf-8")
    assert run_cli_project(
        "select-ai-candidate", project, "--id", "sandbox-ch02-v1",
        "--destination", "chapters/ch02/chapter-02-draft.md",
        "--selection-reference", "decisions/decision-sandbox-selection.md", "--sandbox-run-id", "sandbox-run-01",
    ).returncode == 0
    sandbox_snapshot = project / "candidates" / "sandbox-state.md"
    sandbox_snapshot.write_text("# Sandbox state\n\n- Proposed only.\n", encoding="utf-8")
    assert run_cli_project(
        "register-story-state", project, "--id", "sandbox-state-ch02",
        "--chapter", "chapters/ch02/chapter-02-draft.md", "--snapshot", "candidates/sandbox-state.md",
        "--sandbox-run-id", "sandbox-run-01",
    ).returncode == 0
    unrelated_snapshot = project / "candidates" / "unrelated-state.md"
    unrelated_snapshot.write_text("# Unrelated state\n", encoding="utf-8")
    assert run_cli_project(
        "register-story-state", project, "--id", "unrelated-state",
        "--chapter", "chapters/ch01/scene-01-draft.md", "--snapshot", "candidates/unrelated-state.md",
    ).returncode == 0
    rollback = project / "decisions" / "decision-rollback-sandbox-run-01.md"
    rollback.write_text(f"# Roll back sandbox-run-01\n\nTarget hash: {candidate_hash}\n", encoding="utf-8")
    reused_decision = run_cli_project(
        "rollback-sandbox-run", project, "--id", "sandbox-run-01",
        "--rollback-reference", "decisions/decision-sandbox-selection.md",
    )
    assert reused_decision.returncode != 0
    assert "already used" in (reused_decision.stdout + reused_decision.stderr).lower()
    target = project / "chapters" / "ch02" / "chapter-02-draft.md"
    target.write_text("changed working target", encoding="utf-8")
    changed_target = run_cli_project(
        "rollback-sandbox-run", project, "--id", "sandbox-run-01",
        "--rollback-reference", "decisions/decision-rollback-sandbox-run-01.md",
    )
    assert changed_target.returncode != 0
    assert target.read_text(encoding="utf-8") == "changed working target"
    target.write_bytes(candidate_path.read_bytes())
    project_config["execution_mode"] = "author-led"
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    author_led = run_cli_project(
        "rollback-sandbox-run", project, "--id", "sandbox-run-01",
        "--rollback-reference", "decisions/decision-rollback-sandbox-run-01.md",
    )
    assert author_led.returncode != 0
    assert "sandbox" in (author_led.stdout + author_led.stderr).lower()
    project_config["execution_mode"] = "sandbox"
    project_config_path.write_text(yaml.safe_dump(project_config, sort_keys=False), encoding="utf-8")
    result = run_cli_project(
        "rollback-sandbox-run", project, "--id", "sandbox-run-01",
        "--rollback-reference", "decisions/decision-rollback-sandbox-run-01.md",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert pointer_path.read_bytes() == prior_pointer
    assert not (project / "chapters" / "ch02" / "chapter-02-draft.md").exists()
    assert candidate_path.read_bytes() == b"# Chapter 2\n\nSandbox candidate prose.\n"
    state = json.loads((project / "state" / "state.json").read_text(encoding="utf-8"))
    request = next(item for item in state["ai_writing_requests"] if item["id"] == "sandbox-draft-ch02")
    assert request["target_status"] == "planned"
    assert request["target_sha256"] is None
    assert "selected_candidate_id" not in request
    assert not any(item["id"] == "selected-sandbox-ch02-v1" for item in state["chapters"])
    assert not any(item["id"] == "sandbox-state-ch02" for item in state["story_states"])
    assert any(item["id"] == "unrelated-state" for item in state["story_states"])
    run = state["sandbox_runs"][0]
    assert run["id"] == "sandbox-run-01"
    assert run["status"] == "rolled_back"
    assert run["rollback_reference"] == "decisions/decision-rollback-sandbox-run-01.md"
    assert run["prior_current_story_state"] == json.loads(prior_pointer)
    assert run["source_hashes"]["candidate"] == candidate_hash
    assert run_cli_project("validate", project).returncode == 0

