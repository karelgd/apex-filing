(() => {
  const picker = document.getElementById("client-tag-picker");
  if (!picker) return;
  const agency = picker.closest("form").querySelector('[name="agency_id"]');
  const boxes = Array.from(picker.querySelectorAll('[name="tag_ids"]'));
  const summary = picker.querySelector("[data-tag-summary]");
  function updateSummary() {
    const selected = boxes.filter((box) => !box.disabled && box.checked);
    summary.textContent = selected.length === 1 ? selected[0].dataset.tagName :
      selected.length ? `${selected.length} tags selected` : "No tags";
  }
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
