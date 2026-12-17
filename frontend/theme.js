(function () {
  let stored = null;
  try { stored = localStorage.getItem("ae_theme"); } catch (e) { /* storage may be blocked */ }
  const theme = stored === "dark" || stored === "light" ? stored : "light";
  document.documentElement.setAttribute("data-theme", theme);

  function updateToggle() {
    const button = document.getElementById("themeToggle");
    if (!button) return;
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    button.textContent = isDark ? "☀ Light" : "☾ Dark";
    button.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
    button.setAttribute("aria-pressed", String(isDark));
  }

  function toggleTheme() {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("ae_theme", next); } catch (e) { /* keep theme for this page */ }
    updateToggle();
  }

  document.addEventListener("DOMContentLoaded", function () {
    const button = document.getElementById("themeToggle");
    if (button) button.addEventListener("click", toggleTheme);
    updateToggle();
  });
})();
