// refreshes the run panel while the agent is working (no external libraries)
(function () {
  const panel = document.getElementById("panel");
  if (!panel) return;
  const url = panel.dataset.src;
  async function tick() {
    const active = panel.querySelector("[data-active='1']");
    if (!active) return;
    const r = await fetch(url, { credentials: "same-origin" });
    if (r.ok) panel.innerHTML = await r.text();
    setTimeout(tick, 1500);
  }
  setTimeout(tick, 1500);
})();
