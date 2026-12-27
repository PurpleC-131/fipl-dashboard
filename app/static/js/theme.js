// Runs before the page paints, so there is no flash of the wrong theme.
document.documentElement.dataset.theme = localStorage.getItem("fipl-theme") || "dark";
