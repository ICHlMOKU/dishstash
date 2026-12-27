// The plain page for sending a file: one tap sends it once, and says so while it goes.
for (const form of document.querySelectorAll('form[data-working]')) {
  form.addEventListener('submit', () => {
    const button = form.querySelector('button');
    button.disabled = true;
    button.textContent = form.dataset.working;
  });
}
