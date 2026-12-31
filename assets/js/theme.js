// Theme Switcher & Mobile Navigation
// Defaults to 'light' to match the Stitch redesign; persists choice in localStorage.

(function () {
  function applyTheme(theme) {
    const normalized = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", normalized);
    if (document.body) {
      document.body.setAttribute("data-theme", normalized);
    }
    try {
      localStorage.setItem("theme", normalized);
    } catch (_) {
      // Ignore storage errors in restricted browsing modes
    }

    const btn = document.getElementById("theme-toggle");
    if (btn) {
      const nextMode = normalized === "dark" ? "light" : "dark";
      btn.setAttribute("aria-label", `Switch to ${nextMode} mode`);
      btn.setAttribute("title", `Switch to ${nextMode} mode`);
      btn.setAttribute("aria-pressed", String(normalized === "dark"));
    }
  }

  let initialTheme = "light";
  try {
    initialTheme = localStorage.getItem("theme") || "light";
  } catch (_) {
    initialTheme = "light";
  }

  applyTheme(initialTheme);

  window.toggleTheme = function () {
    const current =
      document.documentElement.getAttribute("data-theme") || initialTheme;
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
  };

  document.addEventListener("DOMContentLoaded", function () {
    applyTheme(
      document.documentElement.getAttribute("data-theme") || initialTheme
    );

    const themeBtn = document.getElementById("theme-toggle");
    if (themeBtn) {
      themeBtn.addEventListener("click", window.toggleTheme);
    }

    // Mobile drawer navigation
    const menuBtn = document.getElementById("mobile-menu-btn");
    const mobileNav = document.getElementById("mobile-nav");
    if (menuBtn && mobileNav) {
      const closeMenu = function () {
        menuBtn.setAttribute("aria-expanded", "false");
        mobileNav.setAttribute("hidden", "");
      };

      menuBtn.addEventListener("click", function () {
        const expanded = menuBtn.getAttribute("aria-expanded") === "true";
        if (expanded) {
          closeMenu();
        } else {
          menuBtn.setAttribute("aria-expanded", "true");
          mobileNav.removeAttribute("hidden");
        }
      });

      mobileNav.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", closeMenu);
      });

      document.addEventListener("click", function (event) {
        if (!event.target.closest(".site-header")) {
          closeMenu();
        }
      });

      document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
          closeMenu();
        }
      });
    }
  });
})();
