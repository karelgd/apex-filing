(() => {
  const picker = document.getElementById("client-tag-picker");
  if (!picker) return;
  const agency = picker.closest("form").querySelector('[name="agency_id"]');
  const boxes = Array.from(picker.querySelectorAll('[name="tag_ids"]'));
  const summary = picker.querySelector("[data-tag-summary]");
  const createButton = picker.querySelector("[data-create-client-tag]");
  const editor = picker.querySelector("#client-tag-editor");
  const newTag = picker.querySelector('[name="new_tag_name"]');
  function updateSummary() {
    const selected = boxes.filter((box) => !box.disabled && box.checked);
    const names = selected.map((box) => box.dataset.tagName);
    const name = newTag.value.trim();
    if (name && !names.some((value) => value.toLowerCase() === name.toLowerCase())) names.push(name);
    summary.textContent = names.length === 1 ? names[0] :
      names.length ? `${names.length} tags selected` : "No tags";
  }
  function setEditor(open) {
    editor.hidden = !open;
    createButton.setAttribute("aria-expanded", String(open));
  }
  createButton.addEventListener("click", () => {
    setEditor(true);
    newTag.focus();
  });
  function useTag() {
    newTag.value = newTag.value.trim();
    if (!newTag.value) {
      newTag.focus();
      return;
    }
    updateSummary();
    picker.open = false;
    picker.querySelector("summary").focus();
  }
  picker.querySelector("[data-use-client-tag]").addEventListener("click", useTag);
  picker.querySelector("[data-cancel-client-tag]").addEventListener("click", () => {
    newTag.value = "";
    setEditor(false);
    updateSummary();
    createButton.focus();
  });
  newTag.addEventListener("input", updateSummary);
  newTag.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      useTag();
    }
  });
  function updateAgency() {
    let available = 0;
    boxes.forEach((box) => {
      const label = box.closest("[data-tag-agency]");
      const active = label.dataset.tagAgency === agency.value;
      label.hidden = !active;
      box.disabled = !active;
      if (!active) box.checked = false;
      if (active) available++;
    });
    picker.querySelector("[data-no-client-tags]").hidden = available > 0;
    updateSummary();
  }
  agency.addEventListener("change", updateAgency);
  boxes.forEach((box) => box.addEventListener("change", updateSummary));
  document.addEventListener("click", (event) => {
    if (!picker.contains(event.target)) picker.open = false;
  });
  picker.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      picker.open = false;
      picker.querySelector("summary").focus();
    }
  });
  updateAgency();
})();
