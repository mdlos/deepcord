from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

PUBLIC_DIR = Path(__file__).resolve().parent.parent / "server" / "public"
HTML_PAGES = ["login.html", "admin_login.html", "index.html", "chat.html", "admin.html"]


@pytest.mark.parametrize("page", HTML_PAGES)
def test_no_hardcoded_port_8081_or_http_origin(page: str) -> None:
    html = (PUBLIC_DIR / page).read_text(encoding="utf-8")
    assert "const port = '8081'" not in html
    assert 'const port = "8081"' not in html
    assert "http://${host}:${port}" not in html
    assert "ws://${host}:${port}" not in html
    assert "window.location.origin" in html


def test_chat_html_derives_ws_protocol_dynamically() -> None:
    html = (PUBLIC_DIR / "chat.html").read_text(encoding="utf-8")
    assert "window.location.protocol === 'https:' ? 'wss:' : 'ws:'" in html
    assert "window.location.host" in html


def test_admin_html_prevents_stored_xss() -> None:
    html = (PUBLIC_DIR / "admin.html").read_text(encoding="utf-8")
    assert "function escapeHtml(" in html
    assert "onclick=\"editUser('${user.username}')\"" not in html
    assert "onclick=\"deleteUser('${user.username}')\"" not in html
    assert "onclick=\"deleteRoom('${room.name}')\"" not in html
    assert "<td><strong>${user.username}</strong></td>" not in html
    assert "<td><strong>#${room.name}</strong></td>" not in html


def test_chat_html_sanitizes_file_paths_colors_and_attrs() -> None:
    html = (PUBLIC_DIR / "chat.html").read_text(encoding="utf-8")
    assert "function sanitizeHexColor(" in html
    assert "function sanitizeRelativePath(" in html
    assert "window.open('${m.file_path}'" not in html
    assert 'src="${m.file_path}"' not in html
    assert "replace(/\\\\/g" in html, "escapeAttr must escape backslashes"
    assert "function escapeAttr(text)" in html
    escape_attr_body = html.split("function escapeAttr(text)", 1)[1].split("}", 1)[0]
    assert ".replace(/&/g, '&amp;')" in escape_attr_body, "escapeAttr must escape & to block HTML entity breakout"


def test_index_html_avoids_inline_onclick_xss() -> None:
    html = (PUBLIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "onclick=\"openGroup('${escapeAttr(g.name)}')\"" not in html
    assert "replace(/\\\\/g" in html, "escapeAttr must escape backslashes"
    assert "function escapeAttr(text)" in html
    escape_attr_body = html.split("function escapeAttr(text)", 1)[1].split("}", 1)[0]
    assert ".replace(/&/g, '&amp;')" in escape_attr_body, "escapeAttr must escape & to block HTML entity breakout"


@pytest.mark.parametrize("page", HTML_PAGES)
def test_inline_scripts_have_valid_js_syntax(page: str) -> None:
    html = (PUBLIC_DIR / page).read_text(encoding="utf-8")
    scripts = re.findall(r"<script[^>]*>([\s\S]*?)</script>", html)
    assert scripts, f"Expected inline script in {page}"
    joined = "\n;\n".join(scripts)
    res = subprocess.run(
        ["node", "--input-type=commonjs", "--check"],
        input=joined,
        text=True,
        capture_output=True,
        encoding="utf-8",
    )
    assert res.returncode == 0, f"JS syntax error in {page}: {res.stderr}"
