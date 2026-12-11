/* ============================================
   DEEPCORD SHARED UTILITIES — THEME, A11Y, SANITIZERS
   ============================================ */
(function (globalScope) {
    'use strict';

    var THEME_KEY = 'chat_theme';
    var openModalStack = [];
    var modalKeyHandlerBound = false;

    function safeGetStorage(key) {
        try {
            if (typeof localStorage !== 'undefined' && localStorage && typeof localStorage.getItem === 'function') {
                return localStorage.getItem(key);
            }
        } catch (_e) {}
        return null;
    }

    function safeSetStorage(key, value) {
        try {
            if (typeof localStorage !== 'undefined' && localStorage && typeof localStorage.setItem === 'function') {
                localStorage.setItem(key, value);
            }
        } catch (_e) {}
    }

    function getCurrentTheme() {
        if (typeof document !== 'undefined') {
            var docTheme = document.documentElement && document.documentElement.dataset && document.documentElement.dataset.theme;
            if (docTheme === 'dark' || docTheme === 'light') {
                return docTheme;
            }
            if (document.body && document.body.classList && typeof document.body.classList.contains === 'function') {
                if (document.body.classList.contains('dark-theme')) {
                    return 'dark';
                }
            }
        }
        var stored = safeGetStorage(THEME_KEY);
        return stored === 'dark' ? 'dark' : 'light';
    }

    function applyTheme(theme) {
        var normalized = theme === 'dark' ? 'dark' : 'light';
        var isDark = normalized === 'dark';

        if (typeof document !== 'undefined') {
            if (document.documentElement && document.documentElement.dataset) {
                document.documentElement.dataset.theme = normalized;
            }
            if (document.body && document.body.classList && typeof document.body.classList.toggle === 'function') {
                document.body.classList.toggle('dark-theme', isDark);
            }
            var btnIds = ['theme-btn', 'theme-toggle'];
            for (var i = 0; i < btnIds.length; i++) {
                var btn = typeof document.getElementById === 'function' ? document.getElementById(btnIds[i]) : null;
                if (btn) {
                    btn.textContent = isDark ? '☀️' : '🌙';
                    if (typeof btn.setAttribute === 'function') {
                        btn.setAttribute('aria-pressed', isDark ? 'true' : 'false');
                    }
                }
            }
            var sel = typeof document.getElementById === 'function' ? document.getElementById('theme-selector') : null;
            if (sel) {
                sel.value = normalized;
            }
        }

        safeSetStorage(THEME_KEY, normalized);
        return normalized;
    }

    function initTheme() {
        var saved = safeGetStorage(THEME_KEY);
        if (saved !== 'dark' && saved !== 'light') {
            var prefersDark = typeof globalScope.matchMedia === 'function' &&
                globalScope.matchMedia('(prefers-color-scheme: dark)').matches;
            saved = prefersDark ? 'dark' : 'light';
        }
        return applyTheme(saved);
    }

    function toggleTheme() {
        var next = getCurrentTheme() === 'dark' ? 'light' : 'dark';
        return applyTheme(next);
    }

    function showToast(msg, type, duration) {
        var toastType = type || 'info';
        var ttl = typeof duration === 'number' ? duration : 4000;
        if (typeof document === 'undefined' || !document.body || typeof document.createElement !== 'function') {
            return null;
        }

        var region = typeof document.getElementById === 'function' ? document.getElementById('dc-toast-region') : null;
        if (!region) {
            region = document.createElement('div');
            region.id = 'dc-toast-region';
            region.className = 'dc-toast-region';
            region.setAttribute('aria-live', 'polite');
            document.body.appendChild(region);
        }

        var toast = document.createElement('div');
        toast.className = 'dc-toast dc-toast-' + String(toastType).replace(/[^a-z0-9_-]/gi, '');
        toast.setAttribute('role', toastType === 'error' ? 'alert' : 'status');
        toast.textContent = String(msg === undefined || msg === null ? '' : msg);
        region.appendChild(toast);

        if (ttl > 0) {
            setTimeout(function () {
                if (toast && toast.parentNode) {
                    toast.parentNode.removeChild(toast);
                }
            }, ttl);
        }
        return toast;
    }

    function getFocusableElements(container) {
        if (!container || typeof container.querySelectorAll !== 'function') {
            return [];
        }
        var selector = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
        var nodes = container.querySelectorAll(selector);
        var result = [];
        for (var i = 0; i < nodes.length; i++) {
            var el = nodes[i];
            if (el && !el.hidden && (el.offsetParent !== null || (el.style && el.style.position === 'fixed'))) {
                result.push(el);
            }
        }
        return result;
    }

    function bindGlobalModalKeyHandler() {
        if (modalKeyHandlerBound || typeof document === 'undefined' || typeof document.addEventListener !== 'function') {
            return;
        }
        modalKeyHandlerBound = true;
        document.addEventListener('keydown', function (event) {
            if (!openModalStack.length) {
                return;
            }
            var topEntry = openModalStack[openModalStack.length - 1];
            var modal = typeof document.getElementById === 'function' ? document.getElementById(topEntry.id) : null;
            if (!modal || !modal.classList || !modal.classList.contains('show')) {
                return;
            }

            if (event.key === 'Escape') {
                event.preventDefault();
                closeModal(topEntry.id);
                return;
            }

            if (event.key === 'Tab') {
                var focusables = getFocusableElements(modal);
                if (!focusables.length) {
                    event.preventDefault();
                    return;
                }
                var first = focusables[0];
                var last = focusables[focusables.length - 1];
                if (event.shiftKey) {
                    if (document.activeElement === first || !modal.contains(document.activeElement)) {
                        event.preventDefault();
                        last.focus();
                    }
                } else if (document.activeElement === last || !modal.contains(document.activeElement)) {
                    event.preventDefault();
                    first.focus();
                }
            }
        });
    }

    function openModal(id, triggerEl) {
        if (typeof document === 'undefined' || typeof document.getElementById !== 'function') {
            return;
        }
        var modal = document.getElementById(id);
        if (!modal) {
            return;
        }
        bindGlobalModalKeyHandler();

        var previousFocus = triggerEl || document.activeElement || null;
        if (typeof modal.setAttribute === 'function') {
            modal.setAttribute('role', 'dialog');
            modal.setAttribute('aria-modal', 'true');
        }
        if (modal.classList && typeof modal.classList.add === 'function') {
            modal.classList.add('show');
        }

        openModalStack = openModalStack.filter(function (entry) { return entry.id !== id; });
        openModalStack.push({ id: id, triggerEl: previousFocus });

        var focusables = getFocusableElements(modal);
        if (focusables.length && typeof focusables[0].focus === 'function') {
            focusables[0].focus();
        } else if (typeof modal.focus === 'function') {
            if (!modal.hasAttribute || !modal.hasAttribute('tabindex')) {
                modal.tabIndex = -1;
            }
            modal.focus();
        }
    }

    function closeModal(id) {
        if (typeof document === 'undefined' || typeof document.getElementById !== 'function') {
            return;
        }
        var modal = document.getElementById(id);
        if (modal && modal.classList && typeof modal.classList.remove === 'function') {
            modal.classList.remove('show');
        }

        var entry = null;
        var nextStack = [];
        for (var i = 0; i < openModalStack.length; i++) {
            if (openModalStack[i].id === id) {
                entry = openModalStack[i];
            } else {
                nextStack.push(openModalStack[i]);
            }
        }
        openModalStack = nextStack;

        if (entry && entry.triggerEl && typeof entry.triggerEl.focus === 'function') {
            try {
                entry.triggerEl.focus();
            } catch (_e) {}
        }
    }

    function escapeHtml(text) {
        if (text === null || text === undefined) {
            return '';
        }
        return String(text)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function escapeAttr(text) {
        return String(text === undefined || text === null ? '' : text)
            .replace(/\\/g, '\\\\')
            .replace(/&/g, '&amp;')
            .replace(/'/g, "\\'")
            .replace(/"/g, '&quot;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/\r/g, '')
            .replace(/\n/g, '');
    }

    function sanitizeHexColor(color, fallback) {
        var fb = fallback === undefined ? '#007a60' : fallback;
        return /^#[0-9a-fA-F]{6}$/.test(String(color || '')) ? color : fb;
    }

    function sanitizeRelativePath(url) {
        var val = String(url || '');
        return /^\/(uploads|api\/materials\/file)\/[^\s"'<>]+$/.test(val) ? val : '';
    }

    var api = {
        initTheme: initTheme,
        applyTheme: applyTheme,
        toggleTheme: toggleTheme,
        showToast: showToast,
        openModal: openModal,
        closeModal: closeModal,
        escapeHtml: escapeHtml,
        escapeAttr: escapeAttr,
        sanitizeHexColor: sanitizeHexColor,
        sanitizeRelativePath: sanitizeRelativePath
    };

    globalScope.DeepCord = api;

    // Legacy global helpers
    globalScope.initTheme = initTheme;
    globalScope.applyTheme = applyTheme;
    globalScope.toggleTheme = toggleTheme;
    globalScope.showToast = showToast;
    globalScope.openModal = openModal;
    globalScope.closeModal = closeModal;
    globalScope.escapeHtml = escapeHtml;
    globalScope.escapeAttr = escapeAttr;
    globalScope.sanitizeHexColor = sanitizeHexColor;
    globalScope.sanitizeRelativePath = sanitizeRelativePath;

    if (typeof document !== 'undefined' && typeof document.addEventListener === 'function') {
        document.addEventListener('DOMContentLoaded', function () {
            initTheme();
        });
    }
})(typeof window !== 'undefined' ? window : globalThis);
