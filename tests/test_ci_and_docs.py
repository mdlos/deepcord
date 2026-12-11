from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_github_actions_ci_workflow_exists_and_runs_checks() -> None:
    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists(), ".github/workflows/ci.yml must exist"
    yml = ci_path.read_text(encoding="utf-8")
    assert "compileall" in yml
    assert "pytest" in yml
    assert "node" in yml
    assert "Dockerfile" in yml


def test_readme_documents_p2_architecture_without_emojis_or_deleted_files() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    # Zero emojis (allow standard box-drawing characters ├└─│)
    non_std = [
        (hex(ord(c)), c)
        for c in readme
        if ord(c) > 0x20FF and c not in "├└─│"
    ]
    assert non_std == [], f"README.md must remain emoji-free; found: {non_std[:5]}"

    # Must document new P2 modular architecture, config, infra, and QA
    for required in (
        "src/deepcord/",
        "python -m deepcord",
        "DEEPCORD_STORAGE",
        ".env.example",
        "server/Dockerfile",
        "mysql:8.4",
        "tokens.css",
        "js/common.js",
        "pytest",
        ".github/workflows/ci.yml",
    ):
        assert required in readme, f"README.md missing updated P2 reference: {required}"

    # Must preserve requirements
    for preserved in ("RF01", "RF07", "RNF01", "RNF04"):
        assert preserved in readme, f"README.md must preserve {preserved}"

    assert "## Contribuições" not in readme
    assert "## Desenvolvedores" not in readme

    # Must NOT reference deleted legacy files
    for deleted in (
        "server_admin_comentado.py",
        "server_admin2_comentado.py",
        "server_fixed.py",
        "server_ollama.py",
        "websocket_handler_simple.py",
        "bd-deepcord.zip",
        "nbproject/",
    ):
        assert deleted not in readme, f"README.md still references deleted file: {deleted}"
