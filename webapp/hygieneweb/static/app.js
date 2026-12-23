"use strict";
(function () {
  // A canvas cannot read CSS variables, so an element resolves each color first.
  var probe = document.body.appendChild(document.createElement("i"));
  probe.hidden = true;
  function color(name) {
    probe.style.color = "var(--tblr-" + name + ")";
    return getComputedStyle(probe).color;
  }
  var format = {
    number: function (v) { return v.toLocaleString("en", {notation: v >= 10000 ? "compact" : "standard", maximumFractionDigits: 1}); },
    money: function (v) { return "$" + v.toLocaleString("en", {maximumFractionDigits: v >= 100 ? 0 : 2}); },
    percent: function (v) { return v + "%"; }
  };
  function day(s) {
    return new Date(s + "T00:00:00Z").toLocaleDateString("en", {month: "short", day: "numeric", timeZone: "UTC"});
  }
  document.querySelectorAll("[data-chart]").forEach(function (el) {
    var d = JSON.parse(el.dataset.chart), show = format[d.fmt], main = color("blue");
    var ink = getComputedStyle(el).color, grid = color("border-color");
    new Chart(el, {
      type: d.kind,
      data: {labels: d.days.map(day), datasets: [{label: d.name, data: d.values, backgroundColor: main,
        borderColor: main, borderWidth: d.kind === "line" ? 2 : 0, borderRadius: 4, maxBarThickness: 24,
        pointRadius: 4, spanGaps: true, clip: false}]},
      options: {
        maintainAspectRatio: false, animation: false, interaction: {mode: "index", intersect: false},
        plugins: {legend: {display: false}, tooltip: {callbacks: {label: function (c) { return show(c.parsed.y); }}}},
        scales: {
          x: {grid: {display: false}, ticks: {color: ink, maxTicksLimit: 8, maxRotation: 0}},
          y: {beginAtZero: true, max: d.fmt === "percent" ? 100 : undefined, border: {display: false},
            grid: {color: grid},
            ticks: {color: ink, maxTicksLimit: 5, precision: d.fmt === "money" ? undefined : 0, callback: show}}
        }
      }
    });
  });
  document.querySelectorAll("[data-ago]").forEach(function (el) {
    var then = new Date(el.dateTime), min = Math.max(0, Math.round((Date.now() - then) / 60000));
    el.title = then.toLocaleString();
    el.textContent = min < 1 ? "just now" : min < 60 ? min + " min ago" :
      min < 1440 ? Math.round(min / 60) + " h ago" : then.toLocaleDateString();
  });
  document.querySelectorAll("[data-submit]").forEach(function (s) {
    s.addEventListener("change", function () { s.form.submit(); });
  });
  document.querySelectorAll("[data-copy]").forEach(function (el) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "btn btn-sm";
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
