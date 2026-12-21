(function () {
  const state = {
    recalls: [],
    query: "",
    category: "",
    classification: "",
    status: "",
    sort: "date-desc",
  };

  const els = {
    search: document.getElementById("search"),
    category: document.getElementById("category"),
    classification: document.getElementById("classification"),
    status: document.getElementById("status"),
    sort: document.getElementById("sort"),
    results: document.getElementById("results"),
    statusLine: document.getElementById("status-line"),
    statTotal: document.getElementById("stat-total"),
    statClassI: document.getElementById("stat-class-i"),
    statRecent: document.getElementById("stat-recent"),
    form: document.getElementById("filters"),
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function display(value, fallback) {
    const text = String(value ?? "").trim();
    return text || fallback;
  }

  function formatDate(iso) {
    if (!iso) return "Date unknown";
    const parts = iso.split("-");
    if (parts.length !== 3) return iso;
    const date = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
    if (Number.isNaN(date.getTime())) return iso;
    return date.toLocaleDateString("en-US", {
      year: "numeric",
      month: "short",
      day: "numeric",
      timeZone: "UTC",
    });
  }

  function badgeClass(classification) {
    if (classification === "Class I") return "class-i";
    if (classification === "Class II") return "class-ii";
    if (classification === "Class III") return "class-iii";
    return "class-u";
  }

  function haystack(recall) {
    return [
      recall.product_description,
      recall.product_short,
      recall.firm,
      recall.reason_for_recall,
      recall.plain_reason,
      recall.state,
      recall.city,
      recall.headline,
    ]
      .join(" ")
      .toLowerCase();
  }

  function matches(recall) {
    if (state.category && recall.category !== state.category) return false;
    if (state.classification && recall.classification !== state.classification) return false;
    if (state.status && recall.status !== state.status) return false;
    if (state.query) {
      const q = state.query.toLowerCase();
      if (!haystack(recall).includes(q)) return false;
    }
    return true;
  }

  function sorted(list) {
    const copy = list.slice();
    if (state.sort === "date-asc") {
      copy.sort((a, b) => String(a.report_date).localeCompare(String(b.report_date)));
    } else if (state.sort === "firm") {
      copy.sort((a, b) => String(a.firm).localeCompare(String(b.firm)));
    } else {
      copy.sort((a, b) => String(b.report_date).localeCompare(String(a.report_date)));
    }
    return copy;
  }

  function fillStatusOptions(recalls) {
    const values = Array.from(new Set(recalls.map((r) => r.status).filter(Boolean))).sort();
    for (const value of values) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      els.status.appendChild(option);
    }
  }

  function cardHtml(recall) {
    const location = [recall.city, recall.state].filter(Boolean).join(", ");
    const categoryLabel = recall.category === "drug" ? "Drug" : "Food";
    return `
      <article class="card">
        <div class="card-top">
          <h2>${escapeHtml(display(recall.headline, "Recall notice"))}</h2>
          <span class="badge ${badgeClass(recall.classification)}">${escapeHtml(display(recall.classification, "Unclassified"))}</span>
        </div>
        <p class="meta">
          <span>${escapeHtml(categoryLabel)}</span>
          <span>${escapeHtml(display(recall.product_short, "Unnamed product"))}</span>
          <span>${escapeHtml(display(recall.firm, "Company not listed"))}</span>
          <span>Reported ${escapeHtml(formatDate(recall.report_date))}</span>
          <span>${escapeHtml(display(recall.status, "Status unknown"))}</span>
          ${location ? `<span>${escapeHtml(location)}</span>` : ""}
        </p>
        <p class="plain-meaning"><strong>${escapeHtml(display(recall.classification, "Class"))}:</strong> ${escapeHtml(display(recall.classification_plain, ""))}</p>
        <p class="reason"><strong>Why it was recalled:</strong> ${escapeHtml(display(recall.plain_reason, "No reason listed."))}</p>
        <p class="what-to-do"><strong>What to do:</strong> ${escapeHtml(display(recall.what_to_do, "Check the lot code."))}</p>
        <p class="extra"><strong>Product:</strong> ${escapeHtml(display(recall.product_description, "Not listed"))}</p>
        <p class="extra"><strong>Lot codes:</strong> ${escapeHtml(display(recall.code_info, "Not listed"))}</p>
        <p class="extra"><strong>Where it was sent:</strong> ${escapeHtml(display(recall.distribution_pattern, "Not listed"))}</p>
        <p class="extra"><strong>Recall started:</strong> ${escapeHtml(formatDate(recall.recall_initiation_date))}</p>
        <details>
          <summary>Original FDA reason</summary>
          <p class="original">${escapeHtml(display(recall.reason_for_recall, "FDA did not list a reason."))}</p>
        </details>
      </article>
    `;
  }

  function render() {
    const visible = sorted(state.recalls.filter(matches));
    const classI = visible.filter((r) => r.classification === "Class I").length;
    const newest = visible.reduce((best, r) => {
      if (!r.report_date) return best;
      return !best || r.report_date > best ? r.report_date : best;
    }, "");

    els.statTotal.textContent = String(visible.length);
    els.statClassI.textContent = String(classI);
    els.statRecent.textContent = newest ? formatDate(newest) : "—";

    if (!visible.length) {
      els.statusLine.textContent = "No recalls match those filters.";
      els.results.innerHTML = `<p class="empty">Try a shorter search, or clear a filter.</p>`;
      return;
    }

    els.statusLine.textContent = `Showing ${visible.length} of ${state.recalls.length} recalls.`;
    els.results.innerHTML = visible.map(cardHtml).join("");
  }

  function bind() {
    els.form.addEventListener("submit", (event) => event.preventDefault());
    els.search.addEventListener("input", () => {
      state.query = els.search.value.trim();
      render();
    });
    els.category.addEventListener("change", () => {
      state.category = els.category.value;
      render();
    });
    els.classification.addEventListener("change", () => {
      state.classification = els.classification.value;
      render();
    });
    els.status.addEventListener("change", () => {
      state.status = els.status.value;
      render();
    });
    els.sort.addEventListener("change", () => {
      state.sort = els.sort.value;
      render();
    });
  }

  async function load() {
    bind();
    try {
      const response = await fetch("data.json");
      if (!response.ok) {
        throw new Error("Could not load data.json (" + response.status + ")");
      }
      const data = await response.json();
      state.recalls = Array.isArray(data.recalls) ? data.recalls : [];
      fillStatusOptions(state.recalls);
      render();
    } catch (error) {
      els.statusLine.textContent = "Could not load recall data. If you opened this file directly, serve the folder with a local web server.";
      els.results.innerHTML = `<p class="empty">${escapeHtml(error.message || String(error))}</p>`;
    }
  }

  load();
})();
