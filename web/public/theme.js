// Loaded before the CSS, so a saved theme that differs from the system one does not flash.
try {
  const theme = localStorage.getItem("theme");
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
} catch {
  // storage is blocked; follow the system
}
