document.getElementById("year").textContent = new Date().getFullYear();

document.getElementById("notify").addEventListener("click", () => {
  const button = document.getElementById("notify");
  button.innerHTML = "جاهزين للخطوة الجاية ✓";
  button.disabled = true;
});

if ("serviceWorker" in navigator && window.location.protocol === "https:") {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      // Offline support is an enhancement; the app remains usable without it.
    });
  });
}
