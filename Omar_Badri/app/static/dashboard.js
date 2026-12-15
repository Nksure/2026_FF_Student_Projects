// Live results dashboard: polls the server and redraws charts when new answers arrive.
(function () {
  const token = window.RESULTS_TOKEN;
  const api = (path) => "/api/r/" + encodeURIComponent(token) + path;
  const POLL_MS = 5000;
  const PALETTE = ["#4F6BED", "#E07A3F", "#2BA38B", "#C9497C", "#8A63D2", "#D4A72C", "#3E9BD6", "#7A8B99"];
  const ACCENT = PALETTE[0];

  const charts = {};
  let lastTotal = null;
  let lastCompare = null;

  if (window.Chart) {
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = "#5b6472";
    Chart.defaults.plugins.legend.labels.boxWidth = 12;
  }

  // ---------- small helpers ----------
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (k === "class") node.className = v;
      else node.setAttribute(k, v);
    });
    children.flat().forEach((c) => node.append(c instanceof Node ? c : document.createTextNode(String(c))));
    return node;
  }

  const fmt = (n, digits = 2) => (n === null || n === undefined ? "–" : Number(n).toLocaleString(undefined, { maximumFractionDigits: digits }));

  function fmtDate(iso) {
    if (!iso) return "–";
    const d = new Date(iso);
    return isNaN(d) ? iso : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  }

  function upsertChart(key, canvas, config) {
    if (!window.Chart) {
      canvas.replaceWith(el("p", { class: "muted small" }, "Charts need an internet connection to load Chart.js."));
      return;
    }
    const existing = charts[key];
    if (existing && existing.config.type === config.type && existing.canvas === canvas) {
      existing.data.labels = config.data.labels;
      existing.data.datasets = config.data.datasets;
      existing.options = config.options;
      existing.update();
    } else {
      if (existing) existing.destroy();
      charts[key] = new Chart(canvas, config);
    }
  }

  function barConfig(labels, values, { horizontal = false, percents = null, color = ACCENT, xTitle = "", yTitle = "" } = {}) {
    return {
      type: "bar",
      data: { labels, datasets: [{ data: values, backgroundColor: color, borderRadius: 4, maxBarThickness: 48 }] },
      options: {
        indexAxis: horizontal ? "y" : "x",
        maintainAspectRatio: false,
        animation: { duration: 300 },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => {
                const v = ctx.parsed[horizontal ? "x" : "y"];
                return percents ? `${v} (${fmt(percents[ctx.dataIndex], 1)}%)` : String(v);
              },
            },
          },
        },
        scales: {
          x: { beginAtZero: true, grid: { display: horizontal }, title: { display: !!xTitle, text: xTitle }, ticks: { precision: 0 } },
          y: { beginAtZero: true, grid: { display: !horizontal }, title: { display: !!yTitle, text: yTitle }, ticks: { precision: 0 } },
        },
      },
    };
  }

  // ---------- overview ----------
  function renderOverview(ov) {
    document.getElementById("ov-total").textContent = fmt(ov.total, 0);
    document.getElementById("ov-completion").textContent = ov.completion_rate === null ? "–" : fmt(ov.completion_rate * 100, 0) + "%";
    document.getElementById("ov-last").textContent = fmtDate(ov.last);
    const timelineCard = document.getElementById("timeline-card");
    timelineCard.hidden = ov.per_day.labels.length === 0;
    if (!timelineCard.hidden) {
      upsertChart("timeline", document.getElementById("timeline"), barConfig(ov.per_day.labels, ov.per_day.counts, { yTitle: "Responses" }));
    }
  }

  // ---------- one card per question ----------
  const TYPE_NAMES = { single: "One choice", multi: "Several choices", scale: "Scale", number: "Number", text: "Free text" };

  function questionCard(q) {
    let card = document.getElementById("card-" + q.id);
    if (!card) {
      card = el("section", { class: "card qresult", id: "card-" + q.id });
      document.getElementById("question-cards").append(card);
    }
    const head = el(
      "div",
      { class: "qresult-head" },
      el("h3", {}, q.text),
      el("span", { class: "pill" }, TYPE_NAMES[q.type] || q.type)
    );
    const meta = el("p", { class: "muted small" }, `${q.answered} answered · ${q.skipped} skipped`);
    return { card, head, meta };
  }

  function renderQuestion(q) {
    const { card, head, meta } = questionCard(q);
    const body = [];
    let canvas = card.querySelector("canvas");

    if (q.answered === 0) {
      card.replaceChildren(head, meta, el("p", { class: "muted" }, "No answers yet."));
      if (charts[q.id]) { charts[q.id].destroy(); delete charts[q.id]; }
      return;
    }

    if (q.type === "single" || q.type === "multi" || q.type === "scale" || q.type === "number") {
      if (!canvas) canvas = el("canvas");
      const many = q.labels.length;
      const horizontal = q.type === "single" || q.type === "multi";
      const box = el("div", { class: "chart-box" }, canvas);
      box.style.height = horizontal ? Math.max(160, 34 * many + 40) + "px" : "220px";
      body.push(box);

      if (q.type === "scale" || q.type === "number") {
        body.push(
          el(
            "div",
            { class: "mini-stats" },
            el("span", {}, "Average ", el("strong", {}, fmt(q.mean))),
            el("span", {}, "Median ", el("strong", {}, fmt(q.median))),
            el("span", {}, "Std. dev. ", el("strong", {}, fmt(q.std))),
            el("span", {}, "Range ", el("strong", {}, `${fmt(q.min)} – ${fmt(q.max)}`))
          )
        );
      }
      if (q.type === "scale" && (q.scale_min_label || q.scale_max_label)) {
        body.push(el("p", { class: "muted small" }, `${q.labels[0]} = ${q.scale_min_label || "low"}, ${q.labels[q.labels.length - 1]} = ${q.scale_max_label || "high"}`));
      }
      if (q.note) body.push(el("p", { class: "muted small" }, q.note));

      card.replaceChildren(head, meta, ...body);
      upsertChart(
        q.id,
        canvas,
        barConfig(q.labels, q.counts, {
          horizontal,
          percents: q.percents || null,
          xTitle: horizontal ? "Responses" : q.type === "number" ? "Value" : "Scale value",
          yTitle: horizontal ? "" : "Responses",
        })
      );
    } else if (q.type === "text") {
      const words = el("div", { class: "word-cloud" }, q.top_words.map((w) => el("span", { class: "word" }, `${w.word} `, el("small", {}, w.count))));
      const latest = el("ul", { class: "latest" }, q.latest.map((t) => el("li", {}, t)));
      card.replaceChildren(
        head,
        meta,
        el("h4", {}, "Most used words"),
        q.top_words.length ? words : el("p", { class: "muted small" }, "Not enough text yet."),
        el("h4", {}, "Latest answers"),
        latest
      );
    }
  }

  // ---------- answers table ----------
  async function renderTable() {
    const res = await fetch(api("/responses?limit=50"));
    if (!res.ok) return;
    const data = await res.json();
    const wrap = document.getElementById("answers-table");
    if (!data.rows.length) {
      wrap.replaceChildren(el("p", { class: "muted" }, "No answers yet. Share the link above to start collecting."));
      return;
    }
    const thead = el("thead", {}, el("tr", {}, data.columns.map((c) => el("th", {}, c.text))));
    const tbody = el(
      "tbody",
      {},
      data.rows.map((row) => el("tr", {}, row.map((cell, i) => el("td", {}, i === 0 ? fmtDate(cell) : cell || "—"))))
    );
    const note = data.total > data.rows.length ? el("p", { class: "muted small" }, `Showing the latest ${data.rows.length} of ${data.total}. Download the CSV for all of them.`) : "";
    wrap.replaceChildren(el("table", {}, thead, tbody), note);
  }

  // ---------- comparison ----------
  async function runCompare() {
    const a = document.getElementById("cmp-a").value;
    const b = document.getElementById("cmp-b").value;
    const errBox = document.getElementById("cmp-error");
    const resultBox = document.getElementById("cmp-result");
    errBox.hidden = true;
    if (a === b) {
      errBox.textContent = "Pick two different questions.";
      errBox.hidden = false;
      resultBox.hidden = true;
      return;
    }
    const res = await fetch(api(`/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`));
    const data = await res.json();
    if (!res.ok) {
      errBox.textContent = data.detail || "Could not compare these questions.";
      errBox.hidden = false;
      resultBox.hidden = true;
      return;
    }
    lastCompare = { a, b };
    renderCompare(data);
  }

  function renderCompare(r) {
    const resultBox = document.getElementById("cmp-result");
    resultBox.hidden = false;
    const verdict = document.getElementById("cmp-verdict");
    verdict.textContent = r.verdict;
    verdict.className = "verdict " + (r.p_value !== null && r.p_value !== undefined && r.p_value < 0.05 ? "yes" : "no");

    const parts = [`${r.n} people answered both`];
    if (r.method) parts.push(r.method);
    if (r.statistic !== null && r.statistic !== undefined) parts.push(`${r.statistic_name} = ${fmt(r.statistic, 3)}`);
    if (r.p_value !== null && r.p_value !== undefined) parts.push(r.p_value < 0.001 ? "p < 0.001" : `p = ${fmt(r.p_value, 3)}`);
    document.getElementById("cmp-method").textContent = parts.join(" · ");
    document.getElementById("cmp-warnings").replaceChildren(...(r.warnings || []).map((w) => el("li", {}, w)));

    const canvas = document.getElementById("cmp-chart");
    const tableWrap = document.getElementById("cmp-table");
    tableWrap.replaceChildren();
    canvas.parentElement.hidden = r.kind === "none";

    if (r.kind === "correlation") {
      // Small random jitter so identical scale answers do not hide behind each other.
      const jitter = (v, type) => (type === "scale" ? v + (Math.random() - 0.5) * 0.3 : v);
      const points = r.points.map(([x, y]) => ({ x: jitter(x, r.a.type), y: jitter(y, r.b.type) }));
      upsertChart("compare", canvas, {
        type: "scatter",
        data: { datasets: [{ data: points, backgroundColor: ACCENT + "99", pointRadius: 3 }] },
        options: {
          maintainAspectRatio: false,
          animation: false,
          plugins: { legend: { display: false } },
          scales: { x: { title: { display: true, text: r.a.text } }, y: { title: { display: true, text: r.b.text } } },
        },
      });
    } else if (r.kind === "crosstab") {
      const datasets = r.cols.map((col, j) => ({
        label: col,
        data: r.row_percents.map((row) => row[j]),
        backgroundColor: PALETTE[j % PALETTE.length],
      }));
      upsertChart("compare", canvas, {
        type: "bar",
        data: { labels: r.rows, datasets },
        options: {
          maintainAspectRatio: false,
          animation: { duration: 300 },
          plugins: {
            title: { display: true, text: `Answers to "${r.b.text}" within each answer to "${r.a.text}"` },
            tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${fmt(ctx.parsed.y, 1)}%` } },
          },
          scales: { x: { stacked: true }, y: { stacked: true, max: 100, title: { display: true, text: "% of row" } } },
        },
      });
      const head = el("tr", {}, el("th", {}, ""), r.cols.map((c) => el("th", {}, c)), el("th", {}, "Total"));
      const rows = r.rows.map((label, i) =>
        el("tr", {}, el("th", {}, label), r.counts[i].map((c) => el("td", {}, c)), el("td", {}, r.counts[i].reduce((s, v) => s + v, 0)))
      );
      tableWrap.append(el("table", { class: "compact" }, el("thead", {}, head), el("tbody", {}, rows)));
    } else if (r.kind === "groups") {
      const catText = r.swapped ? r.b.text : r.a.text;
      const numText = r.swapped ? r.a.text : r.b.text;
      upsertChart(
        "compare",
        canvas,
        barConfig(r.groups.map((g) => g.label), r.groups.map((g) => g.mean), { xTitle: catText, yTitle: "Average: " + numText })
      );
      const head = el("tr", {}, ["Group", "People", "Average", "Median", "Std. dev."].map((h) => el("th", {}, h)));
      const rows = r.groups.map((g) => el("tr", {}, el("th", {}, g.label), el("td", {}, g.n), el("td", {}, fmt(g.mean)), el("td", {}, fmt(g.median)), el("td", {}, fmt(g.std))));
      tableWrap.append(el("table", { class: "compact" }, el("thead", {}, head), el("tbody", {}, rows)));
    }
  }

  // ---------- polling ----------
  async function refresh() {
    const status = document.getElementById("live-status");
    try {
      const res = await fetch(api("/stats"), { cache: "no-store" });
      if (!res.ok) throw new Error(res.status);
      const data = await res.json();
      status.classList.remove("offline");
      status.textContent = "● Live";
      if (data.overview.total === lastTotal) return;
      lastTotal = data.overview.total;
      renderOverview(data.overview);
      data.questions.forEach(renderQuestion);
      renderTable();
      if (lastCompare) runCompare();
    } catch (err) {
      status.classList.add("offline");
      status.textContent = "● Offline, retrying";
    }
  }

  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const input = document.getElementById(btn.dataset.copy);
      try {
        await navigator.clipboard.writeText(input.value);
      } catch (e) {
        input.select();
        document.execCommand("copy");
      }
      btn.textContent = "Copied";
      setTimeout(() => (btn.textContent = "Copy"), 1500);
    });
  });

  const cmpBtn = document.getElementById("cmp-run");
  if (cmpBtn) cmpBtn.addEventListener("click", runCompare);

  refresh();
  setInterval(refresh, POLL_MS);
})();
