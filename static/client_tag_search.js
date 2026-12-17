(() => {
  const filter = document.getElementById("client-tag-filter");
  const dialog = document.getElementById("search-tag-dialog");
  if (!filter || !dialog) return;
  const form = dialog.querySelector("form");
  const name = form.querySelector('[name="name"]');
  const error = form.querySelector("[data-tag-error]");
  const submit = form.querySelector('[type="submit"]');
  let previous = filter.value;
  let saving = false;
  filter.addEventListener("change", () => {
    if (filter.value !== "create") {
      previous = filter.value;
      return;
    }
    filter.value = previous;
    form.reset();
    error.hidden = true;
    dialog.showModal();
  });
  dialog.querySelector("[data-close-tag-dialog]").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => filter.focus());
  dialog.addEventListener("cancel", (event) => { if (saving) event.preventDefault(); });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (saving) return;
    name.value = name.value.trim();
    if (!form.reportValidity()) return;
    saving = true;
    submit.disabled = true;
    dialog.querySelector("[data-close-tag-dialog]").disabled = true;
    error.hidden = true;
    try {
      const response = await fetch(form.action, { method: "POST", body: new FormData(form), headers: { Accept: "application/json" } });
      if (!response.headers.get("content-type")?.includes("application/json")) throw new Error("Unable to create tag. Refresh the page and try again.");
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to create tag. Please try again.");
      const value = String(result.id);
      if (!Array.from(filter.options).some((option) => option.value === value)) {
        const option = new Option(result.name, value);
        const before = Array.from(filter.options).find((entry) => entry.value === "create" ||
          (/^\d+$/.test(entry.value) && entry.text.localeCompare(result.name) > 0));
        filter.add(option, before);
      }
      filter.value = value;
      previous = value;
      dialog.close();
    } catch (failure) {
      error.textContent = failure.message;
      error.hidden = false;
    } finally {
      saving = false;
      submit.disabled = false;
      dialog.querySelector("[data-close-tag-dialog]").disabled = false;
    }
  });
})();
