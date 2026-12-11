from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

PUBLIC_DIR = Path(__file__).resolve().parent.parent / "server" / "public"
HTML_PAGES = ["login.html", "admin_login.html", "index.html", "chat.html", "admin.html"]


def test_tokens_css_defines_wcag_aa_tokens_and_motion_rules() -> None:
    tokens = PUBLIC_DIR / "tokens.css"
    assert tokens.exists(), "server/public/tokens.css must exist"
    css = tokens.read_text(encoding="utf-8")
    for required in (
        ":root",
        '[data-theme="dark"]',
        "--bg-canvas:",
        "--bg-surface:",
        "--fg-primary:",
        "--accent: #007a60",
        "--focus-ring:",
        ":focus-visible",
        "prefers-reduced-motion: reduce",
    ):
        assert required in css, f"Missing token/rule in tokens.css: {required}"


def test_style_and_login_css_do_not_hide_theme_toggle_or_use_important_overrides() -> None:
    for css_name in ("style.css", "login.css"):
        css = (PUBLIC_DIR / css_name).read_text(encoding="utf-8")
        assert "display: none !important" not in css, f"{css_name} must not hide #theme-btn/.theme-toggle"
        assert "!important" not in css, f"{css_name} must not rely on !important overrides"

    style_css = (PUBLIC_DIR / "style.css").read_text(encoding="utf-8")
    for hidden_sel in (".alert-banner[hidden]", ".ws-status-banner[hidden]", ".typing-indicator[hidden]"):
        assert hidden_sel in style_css, f"style.css must define {hidden_sel} so [hidden] overrides display:flex"


def test_common_js_exists_valid_syntax_and_sanitizers_work() -> None:
    common_js = PUBLIC_DIR / "js" / "common.js"
    assert common_js.exists(), "server/public/js/common.js must exist"
    src = common_js.read_text(encoding="utf-8")

    check = subprocess.run(
        ["node", "--input-type=commonjs", "--check"],
        input=src,
        text=True,
        capture_output=True,
        encoding="utf-8",
    )
    assert check.returncode == 0, f"Syntax error in common.js: {check.stderr}"

    probe = (
        "const window = globalThis; "
        "const document = { documentElement: { dataset: {} }, body: { classList: { toggle(){} } }, "
        "getElementById(){ return null; }, querySelectorAll(){ return []; }, addEventListener(){} };\n"
        + src
        + "\nconst dc = window.DeepCord;\n"
        + "if (!dc || typeof dc.initTheme !== 'function' || typeof dc.toggleTheme !== 'function' "
        + "|| typeof dc.showToast !== 'function' || typeof dc.openModal !== 'function' "
        + "|| typeof dc.closeModal !== 'function') throw new Error('Missing API');\n"
        + "if (dc.escapeHtml('<img onerror=1>') !== '&lt;img onerror=1&gt;') throw new Error('escapeHtml failed');\n"
        + "if (!dc.escapeAttr(\"x&#39;'\").includes('&amp;#39;')) throw new Error('escapeAttr & failed');\n"
        + "if (dc.sanitizeHexColor('red;url(x)') !== '#007a60') throw new Error('sanitizeHexColor failed');\n"
        + "if (dc.sanitizeRelativePath('javascript:alert(1)') !== '') throw new Error('sanitizeRelativePath failed');\n"
        + "if (dc.sanitizeRelativePath('/uploads/a.png') !== '/uploads/a.png') throw new Error('sanitizeRelativePath valid failed');\n"
    )
    run = subprocess.run(["node", "-e", probe], text=True, capture_output=True, encoding="utf-8")
    assert run.returncode == 0, f"common.js runtime check failed: {run.stderr}"


@pytest.mark.parametrize("page", HTML_PAGES)
def test_all_pages_load_tokens_common_js_main_landmark_and_theme_btn(page: str) -> None:
    html = (PUBLIC_DIR / page).read_text(encoding="utf-8")
    assert "tokens.css" in html, f"{page} must load tokens.css"
    assert "js/common.js" in html, f"{page} must load js/common.js"
    assert "<main" in html, f"{page} must include a <main> landmark"
    assert 'id="theme-btn"' in html, f"{page} must expose a visible #theme-btn theme toggle"


def test_chat_html_a11y_and_ux_contracts() -> None:
    html = (PUBLIC_DIR / "chat.html").read_text(encoding="utf-8")
    assert "user-scalable=no" not in html
    assert 'role="log"' in html
    assert 'role="tablist"' in html
    assert 'role="tab"' in html
    assert 'id="typing-indicator"' in html
    assert "case 'typing':" in html
    assert 'id="ws-status-banner"' in html
    assert "URLSearchParams" in html


def test_index_html_removes_silent_mock_groups_and_has_h1() -> None:
    html = (PUBLIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "<h1" in html
    assert "<header" in html
    assert "<main" in html
    assert "getMockGroups" not in html
    assert 'id="groups-error"' in html


def test_login_pages_have_alert_role_and_preserve_server_status() -> None:
    for page in ("login.html", "admin_login.html"):
        html = (PUBLIC_DIR / page).read_text(encoding="utf-8")
        assert 'role="alert"' in html

    login_html = (PUBLIC_DIR / "login.html").read_text(encoding="utf-8")
    assert ".login-box').innerHTML =" not in login_html
    assert '.login-box").innerHTML =' not in login_html


def test_legacy_servers_support_nested_static_paths_for_js_common() -> None:
    import server_admin
    import server_admin2

    for mod in (server_admin, server_admin2):
        srv = object.__new__(mod.ChatServer)
        srv.app = mod.web.Application()
        srv.setup_routes()
        raw_routes = srv.app.router.routes() if callable(srv.app.router.routes) else srv.app.router.routes
        paths = [
            r[1] if isinstance(r, tuple) else getattr(getattr(r, "resource", None), "canonical", "")
            for r in raw_routes
        ]
        assert "/{path:.*}" in paths, f"{mod.__name__} must register /{{path:.*}} to serve /js/common.js"
