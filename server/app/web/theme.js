// Runs before the page is drawn, so a picked light or dark look doesn't flash.
(function () {
  try {
    var look = localStorage.getItem('look');
    if (look === 'light' || look === 'dark') document.documentElement.dataset.look = look;
  } catch (e) { /* private browsing: the system's look */ }
})();
