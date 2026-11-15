// Small progressive enhancements. Every page works without this file.
//
//   <button data-add-row="tpl-id" data-target="#rows">   clones <template id="tpl-id"> into #rows
//   <button data-remove-row>                              removes the closest [data-row]
//   <form data-confirm="Archive this buyer?">             asks before submitting
document.addEventListener("click", (event) => {
  const add = event.target.closest("[data-add-row]");
  if (add) {
    const template = document.getElementById(add.dataset.addRow);
    const target = document.querySelector(add.dataset.target);
    if (template && target) {
      const row = template.content.cloneNode(true);
      target.appendChild(row);
      const inputs = target.querySelectorAll("[data-row]:last-child input, [data-row]:last-child select");
      if (inputs.length) inputs[0].focus();
    }
    return;
  }
  const remove = event.target.closest("[data-remove-row]");
  if (remove) {
    remove.closest("[data-row]")?.remove();
  }
});

document.addEventListener("submit", (event) => {
  const message = event.target.dataset.confirm;
  if (message && !window.confirm(message)) {
    event.preventDefault();
  }
});
