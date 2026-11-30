// Recommendica Desktop: apply the stored colour theme before the first paint,
// so a dark-theme reader never sees a white flash. Mirrors src/theme.ts (the
// storage key and the "system" fallback), like the inline script in index.html.
(function () {
  var stored = null;
  try {
    stored = window.localStorage.getItem("recommendica.theme");
  } catch (error) {
    // Storage blocked: follow the system setting.
  }
  var dark =
    stored === "dark" ||
    (stored !== "light" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches);
  var theme = dark ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", theme);
  var scheme = document.querySelector('meta[name="color-scheme"]');
  if (scheme) scheme.setAttribute("content", theme);
})();
