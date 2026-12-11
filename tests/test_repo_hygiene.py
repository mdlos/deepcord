from pathlib import Path
import subprocess
try:
    import tomllib
except ImportError:  # pragma: no cover - Python 3.10 fallback
    import tomli as tomllib

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_no_python_scripts_exposed_in_webroot() -> None:
    public_dir = REPO_ROOT / "server" / "public"
    exposed_py = list(public_dir.rglob("*.py"))
    assert exposed_py == [], f"Python scripts exposed in public webroot: {exposed_py}"


def test_corrupted_404_placeholder_image_removed() -> None:
    wpp_bg = REPO_ROOT / "server" / "public" / "wpp_bg.png"
    assert not wpp_bg.exists(), "Corrupted 14-byte '404: Not Found' wpp_bg.png must be removed"


def test_gitignore_covers_runtime_and_cache_artifacts() -> None:
    lines = {line.strip() for line in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    for pattern in ("__pycache__/", "*.py[cod]", ".env", ".venv/", ".pytest_cache/", "server/uploads/"):
        assert pattern in lines, f"Missing .gitignore pattern: {pattern}"


def test_no_tracked_pyc_files_in_git() -> None:
    res = subprocess.run(
        ["git", "ls-files", "*.pyc"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = [line for line in res.stdout.splitlines() if line.strip()]
    assert tracked == [], f"Tracked bytecode files found: {tracked}"


def test_pyproject_declares_valid_metadata_and_pytest_config() -> None:
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data.get("project", {})
    assert project.get("name") == "deepcord"
    assert project.get("requires-python")
    assert "dependencies" in project
    pytest_cfg = data.get("tool", {}).get("pytest", {}).get("ini_options", {})
    assert "tests" in pytest_cfg.get("testpaths", [])


def test_dead_and_duplicated_legacy_files_removed() -> None:
    legacy_paths = [
        "server/server_admin_comentado.py",
        "server/server_admin2_comentado.py",
        "server/server_fixed.py",
        "server/server_ollama.py",
        "server/websocket_handler_simple.py",
        "server/public/chat.css",
        "server/public/login.js",
        "server/public/setup.js",
        "bd/bd-deepcord.zip",
        "bd/chat_system_cliente.sql",
        "bd/chat_system_pedido.sql",
        "nbproject/project.properties",
    ]
    remaining = [p for p in legacy_paths if (REPO_ROOT / p).exists()]
    assert remaining == [], f"Dead/duplicated legacy files still present: {remaining}"


def test_user_data_json_is_clean_synthetic_fixture_without_pii() -> None:
    import json

    raw = (REPO_ROOT / "server" / "user_data.json").read_text(encoding="utf-8")
    assert "@gmail.com" not in raw.lower(), "Personal email PII must not be committed in user_data.json"
    data = json.loads(raw)
    lower_users = [u.lower() for u in data.get("users", {})]
    assert len(lower_users) == len(set(lower_users)), "Duplicate case-variant usernames in user_data.json"
    all_msg_ids = {
        m.get("id")
        for msgs in data.get("room_messages", {}).values()
        for m in msgs
    }
    orphans = set(data.get("message_ids", {}).keys()) - all_msg_ids
    assert orphans == set(), f"Orphaned message_ids in user_data.json: {orphans}"
