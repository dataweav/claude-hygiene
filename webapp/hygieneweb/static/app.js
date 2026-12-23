"use strict";
(function () {
  var tip = document.createElement("div");
  tip.className = "tip";
  tip.hidden = true;
  document.body.appendChild(tip);
  document.querySelectorAll(".mark").forEach(function (g) {
    g.addEventListener("pointerenter", function () { tip.textContent = g.dataset.tip; tip.hidden = false; });
    g.addEventListener("pointermove", function (e) {
      var x = Math.min(e.clientX + 12, window.innerWidth - tip.offsetWidth - 8);
      tip.style.left = x + "px";
      tip.style.top = (e.clientY - tip.offsetHeight - 10) + "px";
    });
    g.addEventListener("pointerleave", function () { tip.hidden = true; });
  });
  document.querySelectorAll("[data-submit]").forEach(function (s) {
    s.addEventListener("change", function () { s.form.submit(); });
  });
  document.querySelectorAll("[data-copy]").forEach(function (el) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "quiet";
    b.textContent = "Copy";
    b.addEventListener("click", function () {
      navigator.clipboard.writeText(el.textContent).then(function () {
        b.textContent = "Copied";
        setTimeout(function () { b.textContent = "Copy"; }, 1500);
      }, function () {
        var r = document.createRange();
        r.selectNodeContents(el);
        var s = window.getSelection();
        s.removeAllRanges();
        s.addRange(r);
        b.textContent = "Selected: copy with your keyboard";
      });
    });
    el.insertAdjacentElement("afterend", b);
  });
})();
