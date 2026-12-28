// All page behaviour lives here, not in the HTML. The Content-Security-Policy only allows
// scripts from our own files, so a <script> or onclick= slipped into a permit remark never runs.
(function () {
  function toast(text) {
    const box = document.createElement("div");
    box.className = "form-alert toast";
    box.setAttribute("role", "alert");
    box.textContent = text;
    document.body.appendChild(box);
    setTimeout(() => box.remove(), 7000);
  }

  function closeDrawer() {
    const drawer = document.getElementById("drawer");
    if (drawer) drawer.innerHTML = "";
  }

  function toggleTheme() {
    const root = document.documentElement;
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    localStorage.setItem("fipl-theme", next);
  }

  function usePermitType(code) {
    const select = document.querySelector("select[name='type']");
    if (!select) return;
    select.value = code;
    select.classList.add("just-set");
    setTimeout(() => select.classList.remove("just-set"), 900);
  }

  // One listener for every button: <button data-action="close-drawer"> and so on.
  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-action]");
    if (!el) return;
    const action = el.dataset.action;
    if (action === "close-drawer") closeDrawer();
    else if (action === "toggle-theme") toggleTheme();
    else if (action === "use-type") usePermitType(el.dataset.code);
    else if (action === "copy") {
      const target = document.getElementById(el.dataset.target);
      if (target && navigator.clipboard) navigator.clipboard.writeText(target.textContent.trim()).then(() => {
        el.textContent = "Copied";
        setTimeout(() => (el.textContent = "Copy"), 1500);
      });
    }
  });

  // Emissions form: show pipe fields or measured-volume field; hide gas fields for "no release".
  function syncEmissionForm(form) {
    const method = form.querySelector("[name=method]");
    const source = form.querySelector("[name=source]");
    form.dataset.method = method ? method.value : "calculated";
    form.dataset.none = source && source.value === "none" ? "1" : "";
  }
  document.addEventListener("change", (e) => {
    const form = e.target.closest(".em-form");
    if (form) syncEmissionForm(form);
  });

  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

  document.addEventListener("htmx:responseError", (e) => {
    const status = e.detail.xhr.status;
    if (status === 403 && e.detail.xhr.responseText) toast(e.detail.xhr.responseText);
    else toast("Server error (" + status + "). Nothing was saved. Check the server terminal for details.");
  });
  document.addEventListener("htmx:sendError", () => toast("Cannot reach the server. Is uvicorn running?"));
})();
