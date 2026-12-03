document.querySelectorAll("[data-open]").forEach((button) => {
  button.addEventListener("click", () => {
    document.getElementById(button.dataset.open).showModal();
  });
});

document.querySelectorAll("[data-close]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});

const loanForm = document.querySelector("#loan-form");
if (loanForm) {
  const book = loanForm.elements.book;
  book.addEventListener("change", () => {
    loanForm.elements.fee.value = book.selectedOptions[0].dataset.fee ?? "";
  });
}
