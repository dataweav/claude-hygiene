// Runs before the page is drawn, so that dark mode does not flash.
document.documentElement.setAttribute("data-bs-theme", matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
