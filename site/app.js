"use strict";

/* =========================================================
   Formasi SI · CASN 2026 — app.js (T5)
   Vanilla JS, tanpa dependency, tanpa framework.
   Semua teks dari data masuk DOM lewat textContent/createElement,
   TIDAK memakai innerHTML.
   T5: render tabel + kartu mobile, header sortable, modal detail,
   fokus & scroll lock, format angka/usia/gaji.
   ========================================================= */

/* ---------- Section 1: konstanta & konfigurasi ---------- */
const SEARCH_DEBOUNCE_MS = 200;
const DEFAULT_SORT = { key: "jumlah", dir: "desc" };
const PAGE_SIZE = 10;
const SORT_KEYS = ["instansi", "jabatan", "lokasi", "jenis", "jumlah", "usia", "gaji"];
const SORT_ACCESSORS = {
  instansi: (r) => r.instansi,
  jabatan: (r) => r.jabatan,
  lokasi: (r) => r.lokasi,
  jenis: (r) => r.jenis_formasi,
  jumlah: (r) => r.jumlah,
  usia: (r) => r.usia_min,
  gaji: (r) => r.gaji_min,
};
const FILTER_KEYS = ["q", "instansi", "lokasi", "jenis"];
const CHIP_LABELS = { q: "Cari", instansi: "Instansi", lokasi: "Lokasi", jenis: "Jenis" };
const FETCH_ERROR_MESSAGE = "Gagal memuat data. Periksa koneksi Anda lalu coba lagi.";
const FILE_PROTOCOL_MESSAGE =
  "Halaman ini dibuka langsung dari file. Jalankan \"python -m http.server 8000\" " +
  "dari folder proyek, lalu buka http://localhost:8000/site/";

/* ---------- Section 2: state ---------- */
const state = {
  data: [],                                   // semua baris (array)
  meta: null,                                 // meta dari JSON (atau null)
  filters: { q: "", instansi: "", lokasi: "", jenis: "" },
  sort: { key: DEFAULT_SORT.key, dir: DEFAULT_SORT.dir },
  filtered: [],                               // hasil filter+sort (semua)
  page: 1,                                    // halaman aktif (1-based)
  loaded: false,                              // sudah pernah fetch sukses
};

/* ---------- Section 3: referensi DOM ---------- */
const els = {};
function cacheElements() {
  els.dataUpdated = document.getElementById("data-updated");
  els.statTotalLowongan = document.getElementById("stat-total-lowongan");
  els.statTotalFormasi = document.getElementById("stat-total-formasi");
  els.statInstansi = document.getElementById("stat-instansi");
  els.statLokasi = document.getElementById("stat-lokasi");
  els.filterQ = document.getElementById("filter-q");
  els.filterInstansi = document.getElementById("filter-instansi");
  els.filterLokasi = document.getElementById("filter-lokasi");
  els.filterJenis = document.getElementById("filter-jenis");
  els.filterSort = document.getElementById("filter-sort");
  els.filterReset = document.getElementById("filter-reset");
  els.activeFilters = document.getElementById("active-filters");
  els.resultInfo = document.getElementById("result-info");
  els.loading = document.getElementById("loading");
  els.errorState = document.getElementById("error-state");
  els.errorMessage = document.getElementById("error-message");
  els.retryBtn = document.getElementById("retry-btn");
  els.emptyState = document.getElementById("empty-state");
  els.tableWrap = document.getElementById("table-wrap");
  els.tableBody = document.getElementById("table-body");
  els.cardList = document.getElementById("card-list");
  els.pagination = document.getElementById("pagination");
  els.sortHeaders = Array.from(document.querySelectorAll("#table-wrap thead th[data-sort]"));
  els.modal = document.getElementById("modal");
  els.modalPanel = els.modal ? els.modal.querySelector(".modal-panel") : null;
  if (els.modalPanel) els.modalPanel.tabIndex = -1;
  els.modalBackdrop = document.getElementById("modal-backdrop");
  els.modalClose = document.getElementById("modal-close");
  els.modalTitle = document.getElementById("modal-title");
  els.modalInstansi = document.getElementById("modal-instansi");
  els.modalMeta = document.getElementById("modal-meta");
  els.modalPendidikan = document.getElementById("modal-pendidikan");
  els.modalPendidikanTitle = document.getElementById("modal-pendidikan-title");
  els.modalJobdesc = document.getElementById("modal-jobdesc");
  els.modalJobdescBody = els.modalJobdesc ? els.modalJobdesc.querySelector(".jobdesc-body") : null;
  els.modalPersyaratan = document.getElementById("modal-persyaratan");
  els.modalPersyaratanTitle = document.getElementById("modal-persyaratan-title");
  setupSortHeaders();
}

/* ---------- Section 4: utilitas kecil ---------- */
const numberFormatter = (() => {
  try { return new Intl.NumberFormat("id-ID"); } catch { return null; }
})();

function formatNumber(n) {
  const v = Number.isFinite(n) ? n : 0;
  return numberFormatter ? numberFormatter.format(v) : String(v);
}

function setText(el, text) {
  if (el) el.textContent = text;
}


function normalizeText(s) {
  return String(s == null ? "" : s);
}

/* ---------- Section 5: format waktu Indonesia (Asia/Jakarta, WIB) ---------- */
function formatWib(iso) {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  try {
    const dtf = new Intl.DateTimeFormat("id-ID", {
      timeZone: "Asia/Jakarta",
      day: "numeric",
      month: "long",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
      hourCycle: "h23",
    });
    const parts = {};
    for (const p of dtf.formatToParts(d)) parts[p.type] = p.value;
    const hour = normalizeText(parts.hour || "00").padStart(2, "0");
    const minute = normalizeText(parts.minute || "00").padStart(2, "0");
    const day = normalizeText(parts.day);
    const month = normalizeText(parts.month);
    const year = normalizeText(parts.year);
    if (!day || !month || !year) return null;
    return `${day} ${month} ${year}, ${hour}.${minute} WIB`;
  } catch {
    return null;
  }
}

function renderDataUpdated() {
  const formatted = state.meta && state.meta.generated_at
    ? formatWib(state.meta.generated_at)
    : null;
  setText(els.dataUpdated, "Data diperbarui: " + (formatted || "—"));
}

/* ---------- Section 6: pengambilan data (fetch) ---------- */
function normalizeRow(row) {
  const r = row && typeof row === "object" ? row : {};
  const jumlahNum = Number(r.jumlah);
  const pendidikan = Array.isArray(r.pendidikan_diterima)
    ? r.pendidikan_diterima.map((s) => normalizeText(s).trim()).filter((s) => s !== "")
    : [];
  return Object.assign({}, r, {
    instansi: normalizeText(r.instansi),
    jabatan: normalizeText(r.jabatan),
    lokasi: normalizeText(r.lokasi),
    jenis_formasi: normalizeText(r.jenis_formasi),
    jumlah: Number.isFinite(jumlahNum) ? jumlahNum : 0,
    pendidikan_diterima: pendidikan,
  });
}

async function loadData() {
  setLoading(true);
  try {
    const res = await fetch("../data/formasi.json?v=" + Date.now(), { cache: "no-store" });
    if (!res.ok) throw new Error("HTTP " + res.status + " " + normalizeText(res.statusText));
    const json = await res.json();
    if (!json || !Array.isArray(json.rows)) throw new Error("Format data tidak valid");
    state.data = json.rows.map(normalizeRow);
    state.meta = json.meta && typeof json.meta === "object" ? json.meta : null;
    state.loaded = true;

    renderDataUpdated();
    populateSelects();
    validateFilters();
    syncControls();

    if (els.errorState) els.errorState.hidden = true;
    setLoading(false);
    updateView();
  } catch (err) {
    setLoading(false);
    showError(err);
  }
}

function showError(err) {
  const detail = err && err.message ? err.message : "";
  const openedFromFile = location.protocol === "file:";
  if (openedFromFile) {
    setText(els.errorMessage, FILE_PROTOCOL_MESSAGE);
  } else {
    setText(els.errorMessage, detail ? FETCH_ERROR_MESSAGE + " (" + detail + ")" : FETCH_ERROR_MESSAGE);
  }
  if (els.errorState) els.errorState.hidden = false;
  if (els.retryBtn) els.retryBtn.hidden = openedFromFile;
  if (els.emptyState) els.emptyState.hidden = true;
  if (!state.loaded) {
    setText(els.resultInfo, "Gagal memuat data.");
    setText(els.statTotalLowongan, "—");
    setText(els.statTotalFormasi, "—");
    setText(els.statInstansi, "—");
    setText(els.statLokasi, "—");
  }
}

function setLoading(on) {
  if (els.loading) els.loading.hidden = !on;
  if (on) {
    if (els.errorState) els.errorState.hidden = true;
    if (els.emptyState) els.emptyState.hidden = true;
  }
}

/* ---------- Section 7: dropdown dari data unik terurut ---------- */
function uniqueSorted(values) {
  return Array.from(new Set(values.map(normalizeText).filter((v) => v !== "")))
    .sort((a, b) => a.localeCompare(b, "id"));
}

function populateSelect(select, values) {
  if (!select) return;
  while (select.options.length > 1) select.remove(1); // pertahankan opsi "Semua ..." di awal
  for (const v of values) {
    const opt = document.createElement("option");
    opt.value = v;
    opt.textContent = v;
    select.appendChild(opt);
  }
}

function populateSelects() {
  populateSelect(els.filterInstansi, uniqueSorted(state.data.map((r) => r.instansi)));
  populateSelect(els.filterLokasi, uniqueSorted(state.data.map((r) => r.lokasi)));
  populateSelect(els.filterJenis, uniqueSorted(state.data.map((r) => r.jenis_formasi)));
}

/* ---------- Section 8: filter ---------- */
function applyFilters(rows) {
  const q = state.filters.q.trim().toLowerCase();
  return rows.filter((r) => {
    if (state.filters.instansi && r.instansi !== state.filters.instansi) return false;
    if (state.filters.lokasi && r.lokasi !== state.filters.lokasi) return false;
    if (state.filters.jenis && r.jenis_formasi !== state.filters.jenis) return false;
    if (q) {
      const haystack = (r.instansi + " " + r.jabatan + " " + r.lokasi).toLowerCase();
      if (!haystack.includes(q)) return false;
    }
    return true;
  });
}

/* ---------- Section 9: sort ---------- */
function compareValues(a, b) {
  const aEmpty = a == null || a === "";
  const bEmpty = b == null || b === "";
  if (aEmpty && bEmpty) return 0;
  if (aEmpty) return 1;   // kosong di akhir
  if (bEmpty) return -1;
  if (typeof a === "number" && typeof b === "number") return a - b;
  return normalizeText(a).localeCompare(normalizeText(b), "id");
}

function sortRows(rows) {
  const key = SORT_KEYS.includes(state.sort.key) ? state.sort.key : DEFAULT_SORT.key;
  const dir = state.sort.dir === "asc" ? 1 : -1;
  const accessor = SORT_ACCESSORS[key] || SORT_ACCESSORS[DEFAULT_SORT.key];
  return rows
    .map((r, i) => ({ r, i }))
    .sort((x, y) => {
      const c = compareValues(accessor(x.r), accessor(y.r));
      return c !== 0 ? c * dir : x.i - y.i; // stabil
    })
    .map((x) => x.r);
}

/* ---------- Section 10: URL query sync ---------- */
function parseSortParam(raw) {
  if (!raw) return null;
  const idx = raw.indexOf(":");
  if (idx < 0) return null;
  const key = raw.slice(0, idx);
  const dir = raw.slice(idx + 1);
  if (!SORT_KEYS.includes(key)) return null;
  if (dir !== "asc" && dir !== "desc") return null;
  return { key, dir };
}

function readUrlParams() {
  let params;
  try { params = new URLSearchParams(location.search); } catch { return; }
  for (const key of FILTER_KEYS) {
    if (params.has(key)) state.filters[key] = params.get(key) || "";
  }
  if (params.has("sort")) {
    const parsed = parseSortParam(params.get("sort"));
    if (parsed) state.sort = parsed; // nilai tidak valid diabaikan
  }
  if (params.has("page")) {
    const n = parseInt(params.get("page"), 10);
    if (Number.isFinite(n) && n > 0) state.page = n;
  }
}

function syncUrl() {
  const p = new URLSearchParams();
  if (state.filters.q) p.set("q", state.filters.q);
  if (state.filters.instansi) p.set("instansi", state.filters.instansi);
  if (state.filters.lokasi) p.set("lokasi", state.filters.lokasi);
  if (state.filters.jenis) p.set("jenis", state.filters.jenis);
  if (state.sort.key !== DEFAULT_SORT.key || state.sort.dir !== DEFAULT_SORT.dir) {
    p.set("sort", state.sort.key + ":" + state.sort.dir);
  }
  if (state.page > 1) p.set("page", String(state.page));
  const qs = p.toString();
  const url = location.pathname + (qs ? "?" + qs : "") + location.hash;
  try { history.replaceState(null, "", url); } catch { /* noop */ }
}

/* abaikan nilai parameter filter yang tidak valid */
function validateFilters() {
  const instansiSet = new Set(state.data.map((r) => r.instansi));
  const lokasiSet = new Set(state.data.map((r) => r.lokasi));
  const jenisSet = new Set(state.data.map((r) => r.jenis_formasi));
  if (state.filters.instansi && !instansiSet.has(state.filters.instansi)) state.filters.instansi = "";
  if (state.filters.lokasi && !lokasiSet.has(state.filters.lokasi)) state.filters.lokasi = "";
  if (state.filters.jenis && !jenisSet.has(state.filters.jenis)) state.filters.jenis = "";
}

/* ---------- Section 11: kontrol UI sinkron dengan state ---------- */
function syncSortControl() {
  if (!els.filterSort) return;
  const value = state.sort.key + ":" + state.sort.dir;
  const hasOption = Array.from(els.filterSort.options).some((o) => o.value === value);
  els.filterSort.value = hasOption ? value : DEFAULT_SORT.key + ":" + DEFAULT_SORT.dir;
}

function syncControls() {
  // state -> DOM saja; validasi nilai filter dilakukan di validateFilters()
  if (els.filterQ) els.filterQ.value = state.filters.q;
  if (els.filterInstansi) els.filterInstansi.value = state.filters.instansi;
  if (els.filterLokasi) els.filterLokasi.value = state.filters.lokasi;
  if (els.filterJenis) els.filterJenis.value = state.filters.jenis;
  syncSortControl();
}

/* ---------- Section 12: chip filter aktif (textContent, bukan innerHTML) ---------- */
function renderChips() {
  const host = els.activeFilters;
  if (!host) return;
  host.replaceChildren();
  for (const key of FILTER_KEYS) {
    const value = state.filters[key];
    if (!value) continue;
    const chip = document.createElement("span");
    chip.className = "chip";
    const label = document.createElement("span");
    label.textContent = CHIP_LABELS[key] + ": " + value;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = "×";
    btn.setAttribute("aria-label", "Hapus filter " + CHIP_LABELS[key]);
    btn.addEventListener("click", () => removeFilter(key));
    chip.appendChild(label);
    chip.appendChild(btn);
    host.appendChild(chip);
  }
}

function removeFilter(key) {
  if (!FILTER_KEYS.includes(key)) return;
  if (key === "q") { clearTimeout(searchTimer); searchTimer = null; }
  state.filters[key] = "";
  state.page = 1;
  syncControls();
  updateView();
}

/* ---------- Section 13: kartu statistik ---------- */
function renderStats() {
  const list = state.filtered;
  const totalLowongan = list.reduce((sum, r) => sum + (Number.isFinite(r.jumlah) ? r.jumlah : 0), 0);
  const totalFormasi = list.length;
  const totalInstansi = new Set(list.map((r) => r.instansi)).size;
  const totalLokasi = new Set(list.map((r) => r.lokasi)).size;
  setText(els.statTotalLowongan, formatNumber(totalLowongan));
  setText(els.statTotalFormasi, formatNumber(totalFormasi));
  setText(els.statInstansi, formatNumber(totalInstansi));
  setText(els.statLokasi, formatNumber(totalLokasi));
}

/* ---------- Section 14: format nilai sel ---------- */
function formatUsia(min, max) {
  const a = Number.isFinite(min) ? formatNumber(min) : "";
  const b = Number.isFinite(max) ? formatNumber(max) : "";
  if (a && b) return a + "–" + b + " th";
  if (a) return "≥ " + a + " th";
  if (b) return "≤ " + b + " th";
  return "—";
}

function formatGaji(min, max) {
  const hasMin = Number.isFinite(min);
  const hasMax = Number.isFinite(max);
  if (hasMin && hasMax) return "Rp" + formatNumber(min) + " – Rp" + formatNumber(max);
  if (hasMin) return "Rp" + formatNumber(min);
  if (hasMax) return "Rp" + formatNumber(max);
  return "—";
}

/* ---------- Section 15: render tabel ---------- */
function jenisModifier(value) {
  const v = normalizeText(value).toLowerCase();
  if (v.includes("disabilitas")) return "jenis-disabilitas";
  if (v.includes("papua")) return "jenis-papua";
  if (v.includes("terbaik")) return "jenis-terbaik";
  return "jenis-umum";
}

function createJenisBadge(value) {
  const span = document.createElement("span");
  span.className = "badge badge-jenis " + jenisModifier(value);
  span.textContent = value;
  return span;
}

function createCell(text, className) {
  const td = document.createElement("td");
  if (className) td.className = className;
  td.textContent = text;
  return td;
}

function rowAriaLabel(row) {
  return "Buka detail " + row.jabatan + " di " + row.instansi + ", " + row.lokasi;
}

function bindRowActivation(el, row) {
  el.tabIndex = 0;
  el.setAttribute("aria-label", rowAriaLabel(row));
  el.addEventListener("click", () => openModal(row, el));
  el.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " " || e.key === "Spacebar") {
      e.preventDefault();
      openModal(row, el);
    }
  });
}

function renderTable() {
  if (!els.tableBody) return;
  const frag = document.createDocumentFragment();
  for (const row of pageRows()) {
    const tr = document.createElement("tr");
    bindRowActivation(tr, row);
    tr.appendChild(createCell(row.instansi));
    tr.appendChild(createCell(row.jabatan));
    tr.appendChild(createCell(row.lokasi));
    const tdJenis = document.createElement("td");
    tdJenis.appendChild(createJenisBadge(row.jenis_formasi));
    tr.appendChild(tdJenis);
    tr.appendChild(createCell(formatNumber(row.jumlah), "num"));
    tr.appendChild(createCell(formatUsia(row.usia_min, row.usia_max), "usia"));
    tr.appendChild(createCell(formatGaji(row.gaji_min, row.gaji_max), "gaji"));
    frag.appendChild(tr);
  }
  els.tableBody.replaceChildren(frag);
}

/* ---------- Section 16: render kartu mobile ---------- */
function renderCards() {
  if (!els.cardList) return;
  const frag = document.createDocumentFragment();
  for (const row of pageRows()) {
    const card = document.createElement("article");
    card.className = "card formasi-card";
    bindRowActivation(card, row);

    const head = document.createElement("div");
    head.className = "formasi-card-head";
    const instansi = document.createElement("span");
    instansi.className = "formasi-card-instansi";
    instansi.textContent = row.instansi;
    const jenis = document.createElement("span");
    jenis.className = "badge badge-jenis " + jenisModifier(row.jenis_formasi);
    jenis.textContent = row.jenis_formasi;
    head.appendChild(instansi);
    head.appendChild(jenis);

    const jabatan = document.createElement("h3");
    jabatan.className = "formasi-card-jabatan";
    jabatan.textContent = row.jabatan;

    const lokasi = document.createElement("p");
    lokasi.className = "formasi-card-lokasi";
    lokasi.textContent = row.lokasi;

    const foot = document.createElement("p");
    foot.className = "formasi-card-foot";
    const jumlah = document.createElement("span");
    jumlah.className = "formasi-card-jumlah";
    jumlah.textContent = formatNumber(row.jumlah) + " lowongan";
    const usia = document.createElement("span");
    usia.className = "formasi-card-usia";
    usia.textContent = "Usia " + formatUsia(row.usia_min, row.usia_max);
    foot.appendChild(jumlah);
    foot.appendChild(usia);

    card.appendChild(head);
    card.appendChild(jabatan);
    card.appendChild(lokasi);
    card.appendChild(foot);
    frag.appendChild(card);
  }
  els.cardList.replaceChildren(frag);
}

/* ---------- Section 17: header sortable ---------- */
function setupSortHeaders() {
  for (const th of els.sortHeaders) {
    th.tabIndex = 0;
    if (!th.querySelector(".sort-indicator")) {
      const ind = document.createElement("span");
      ind.className = "sort-indicator";
      ind.setAttribute("aria-hidden", "true");
      th.appendChild(ind);
    }
  }
}

function onSortHeader(key) {
  if (!SORT_KEYS.includes(key)) return;
  if (state.sort.key === key) {
    state.sort.dir = state.sort.dir === "asc" ? "desc" : "asc";
  } else {
    state.sort.key = key;
    state.sort.dir = key === "jumlah" ? "desc" : "asc";
  }
  state.page = 1;
  updateView();
}

function renderSortHeaders() {
  for (const th of els.sortHeaders) {
    const key = th.getAttribute("data-sort");
    const active = state.sort.key === key;
    th.setAttribute("aria-sort", active ? (state.sort.dir === "asc" ? "ascending" : "descending") : "none");
    const ind = th.querySelector(".sort-indicator");
    if (ind) ind.textContent = active ? (state.sort.dir === "asc" ? "▲" : "▼") : "";
  }
  syncSortControl();
}

/* ---------- Section 17b: paginasi ---------- */
function totalPages() {
  return Math.max(1, Math.ceil(state.filtered.length / PAGE_SIZE));
}

function clampPage() {
  if (!state.loaded) return;
  const tp = totalPages();
  if (state.page > tp) state.page = tp;
  if (state.page < 1) state.page = 1;
}

function pageRows() {
  const start = (state.page - 1) * PAGE_SIZE;
  return state.filtered.slice(start, start + PAGE_SIZE);
}

function pageNumbers(current, total) {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }
  const wanted = new Set([1, total, current - 1, current, current + 1]);
  const sorted = Array.from(wanted).filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);
  const out = [];
  let prev = 0;
  for (const p of sorted) {
    if (prev && p - prev > 1) out.push("…");
    out.push(p);
    prev = p;
  }
  return out;
}

function scrollToResults() {
  const target = els.tableWrap && els.tableWrap.offsetParent ? els.tableWrap : els.cardList;
  if (!target) return;
  try {
    target.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch {
    target.scrollIntoView();
  }
}

function goToPage(page) {
  const target = Math.min(Math.max(1, page), totalPages());
  if (target === state.page) return;
  const nav = els.pagination;
  const hadFocus = nav ? nav.contains(document.activeElement) : false;
  state.page = target;
  updateView();
  if (hadFocus && nav) {
    const active = nav.querySelector('[aria-current="page"]');
    if (active) active.focus();
  }
  scrollToResults();
}

function createPageButton(label, page, opts) {
  const o = opts || {};
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "page-btn" + (o.active ? " is-active" : "");
  btn.textContent = label;
  if (o.ariaLabel) btn.setAttribute("aria-label", o.ariaLabel);
  if (o.active) btn.setAttribute("aria-current", "page");
  if (o.disabled) {
    btn.disabled = true;
    btn.setAttribute("aria-disabled", "true");
  } else {
    btn.addEventListener("click", () => goToPage(page));
  }
  return btn;
}

function renderPagination() {
  const nav = els.pagination;
  if (!nav) return;
  const tp = totalPages();
  if (!state.loaded || state.filtered.length === 0 || tp <= 1) {
    nav.hidden = true;
    nav.replaceChildren();
    return;
  }
  nav.hidden = false;

  const frag = document.createDocumentFragment();
  frag.appendChild(
    createPageButton("‹", state.page - 1, {
      ariaLabel: "Halaman sebelumnya",
      disabled: state.page <= 1,
    })
  );
  for (const p of pageNumbers(state.page, tp)) {
    if (p === "…") {
      const span = document.createElement("span");
      span.className = "page-ellipsis";
      span.setAttribute("aria-hidden", "true");
      span.textContent = "…";
      frag.appendChild(span);
    } else {
      frag.appendChild(
        createPageButton(String(p), p, { active: p === state.page, ariaLabel: "Halaman " + p })
      );
    }
  }
  frag.appendChild(
    createPageButton("›", state.page + 1, {
      ariaLabel: "Halaman berikutnya",
      disabled: state.page >= tp,
    })
  );
  nav.replaceChildren(frag);
}

/* ---------- Section 18: baris info hasil ---------- */
function renderResultInfo() {
  if (!state.loaded) return; // biarkan "Memuat data…" sampai data siap
  const total = state.filtered.length;
  const lowongan = state.filtered.reduce((sum, r) => sum + (Number.isFinite(r.jumlah) ? r.jumlah : 0), 0);
  if (total === 0) {
    setText(els.resultInfo, "Tidak ada formasi yang cocok dengan filter.");
    return;
  }
  const start = (state.page - 1) * PAGE_SIZE + 1;
  const end = Math.min(state.page * PAGE_SIZE, total);
  setText(
    els.resultInfo,
    "Menampilkan " + formatNumber(start) + "–" + formatNumber(end) +
      " dari " + formatNumber(total) + " formasi · " +
      formatNumber(lowongan) + " lowongan"
  );
}

/* ---------- Section 19: state UI (loading / error / empty) ---------- */
function renderEmptyState() {
  if (!els.emptyState) return;
  const show = state.loaded && !(els.loading && !els.loading.hidden) && state.filtered.length === 0;
  els.emptyState.hidden = !show;
  const hasRows = state.filtered.length > 0;
  if (els.tableWrap) els.tableWrap.hidden = !hasRows;
  if (els.cardList) els.cardList.hidden = !hasRows;
}

/* ---------- Section 20: modal detail ---------- */
let modalTrigger = null;

function appendMetaItem(label, value) {
  const item = document.createElement("div");
  item.className = "meta-item";
  const labelEl = document.createElement("span");
  labelEl.className = "meta-label";
  labelEl.textContent = label;
  const valueEl = document.createElement("span");
  valueEl.className = "meta-value";
  valueEl.textContent = value;
  item.appendChild(labelEl);
  item.appendChild(valueEl);
  return item;
}

function renderModalMeta(row) {
  if (!els.modalMeta) return;
  const frag = document.createDocumentFragment();
  frag.appendChild(appendMetaItem("Lokasi", row.lokasi || "—"));
  frag.appendChild(appendMetaItem("Jenis Formasi", row.jenis_formasi || "—"));
  frag.appendChild(appendMetaItem("Jumlah", formatNumber(row.jumlah) + " lowongan"));
  frag.appendChild(appendMetaItem("Usia", formatUsia(row.usia_min, row.usia_max)));
  frag.appendChild(appendMetaItem("Gaji", formatGaji(row.gaji_min, row.gaji_max)));
  frag.appendChild(appendMetaItem("Kode Jabatan", row.kode_jabatan || "—"));
  els.modalMeta.replaceChildren(frag);
}

function renderModalPendidikan(row) {
  const items = Array.isArray(row.pendidikan_diterima) ? row.pendidikan_diterima : [];
  const cleaned = items.map((s) => normalizeText(s).trim()).filter((s) => s !== "");
  setText(
    els.modalPendidikan,
    cleaned.length ? cleaned.join(" | ") : "Tidak ada kualifikasi pendidikan tercatat."
  );
}

function renderModalJobdesc(row) {
  const text = normalizeText(row.jobdesc).trim();
  setText(els.modalJobdescBody, text || "Tidak ada deskripsi untuk formasi ini.");
}

function renderModalPersyaratan(row) {
  if (!els.modalPersyaratan) return;
  const frag = document.createDocumentFragment();
  const items = Array.isArray(row.persyaratan) ? row.persyaratan : [];
  const cleaned = items.map((s) => normalizeText(s).trim()).filter((s) => s !== "");
  if (!cleaned.length) {
    const li = document.createElement("li");
    li.textContent = "Tidak ada persyaratan khusus.";
    frag.appendChild(li);
  } else {
    for (const text of cleaned) {
      const li = document.createElement("li");
      li.textContent = text;
      frag.appendChild(li);
    }
  }
  els.modalPersyaratan.replaceChildren(frag);
}

function getModalFocusable() {
  if (!els.modalPanel) return [];
  return Array.from(
    els.modalPanel.querySelectorAll(
      'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
    )
  ).filter((el) => el.offsetParent !== null || el === document.activeElement);
}

function openModal(row, triggerEl) {
  if (!els.modal || !row) return;
  modalTrigger = triggerEl || document.activeElement;
  setText(els.modalTitle, row.jabatan || "Detail formasi");
  setText(els.modalInstansi, row.instansi || "");
  renderModalMeta(row);
  renderModalPendidikan(row);
  renderModalJobdesc(row);
  renderModalPersyaratan(row);
  els.modal.hidden = false;
  document.body.classList.add("modal-open");
  if (els.modalClose) els.modalClose.focus();
  else if (els.modalPanel) els.modalPanel.focus();
}

function closeModal() {
  if (!els.modal || els.modal.hidden) return;
  els.modal.hidden = true;
  document.body.classList.remove("modal-open");
  const target = modalTrigger;
  modalTrigger = null;
  if (target && document.contains(target) && typeof target.focus === "function") {
    target.focus();
  }
}

function onDocumentKeydown(e) {
  if (!els.modal || els.modal.hidden) return;
  if (e.key === "Escape" || e.key === "Esc") {
    e.preventDefault();
    closeModal();
    return;
  }
  if (e.key !== "Tab") return;
  const focusable = getModalFocusable();
  if (!focusable.length) {
    e.preventDefault();
    if (els.modalPanel) els.modalPanel.focus();
    return;
  }
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  const active = document.activeElement;
  if (e.shiftKey && (active === first || !els.modalPanel.contains(active))) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && (active === last || !els.modalPanel.contains(active))) {
    e.preventDefault();
    first.focus();
  }
}

/* ---------- Section 21: update view utama ---------- */
function updateView() {
  state.filtered = sortRows(applyFilters(state.data));
  clampPage();
  renderStats();
  renderResultInfo();
  renderChips();
  renderTable();
  renderCards();
  renderSortHeaders();
  renderPagination();
  renderEmptyState();
  syncUrl();
}

/* ---------- Section 22: reset ---------- */
function resetAll() {
  clearTimeout(searchTimer);
  searchTimer = null;
  state.filters = { q: "", instansi: "", lokasi: "", jenis: "" };
  state.sort = { key: DEFAULT_SORT.key, dir: DEFAULT_SORT.dir };
  state.page = 1;
  syncControls();
  updateView(); // syncUrl membersihkan URL
}

/* ---------- Section 23: event wiring + debounce pencarian ---------- */
let searchTimer = null;

function onSearchInput() {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    state.filters.q = els.filterQ ? els.filterQ.value : "";
    state.page = 1;
    updateView();
  }, SEARCH_DEBOUNCE_MS);
}

function onFilterChange(key, el) {
  state.filters[key] = el ? el.value : "";
  state.page = 1;
  updateView();
}

function onSortChange(el) {
  const parsed = parseSortParam(el ? el.value : "");
  if (!parsed) return;
  state.sort = parsed;
  state.page = 1;
  updateView();
}

function wireEvents() {
  if (els.filterQ) els.filterQ.addEventListener("input", onSearchInput);
  if (els.filterInstansi) els.filterInstansi.addEventListener("change", () => onFilterChange("instansi", els.filterInstansi));
  if (els.filterLokasi) els.filterLokasi.addEventListener("change", () => onFilterChange("lokasi", els.filterLokasi));
  if (els.filterJenis) els.filterJenis.addEventListener("change", () => onFilterChange("jenis", els.filterJenis));
  if (els.filterSort) els.filterSort.addEventListener("change", () => onSortChange(els.filterSort));
  if (els.filterReset) els.filterReset.addEventListener("click", resetAll);
  if (els.retryBtn) els.retryBtn.addEventListener("click", () => loadData());
  for (const th of els.sortHeaders) {
    th.addEventListener("click", () => onSortHeader(th.getAttribute("data-sort")));
    th.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " " || e.key === "Spacebar") {
        e.preventDefault();
        onSortHeader(th.getAttribute("data-sort"));
      }
    });
  }
  if (els.modalClose) els.modalClose.addEventListener("click", closeModal);
  if (els.modalBackdrop) els.modalBackdrop.addEventListener("click", closeModal);
  document.addEventListener("keydown", onDocumentKeydown);
}

/* ---------- Section 24: inisialisasi ---------- */
function init() {
  cacheElements();
  readUrlParams();      // baca URL query; nilai tidak valid diabaikan setelah data dimuat
  if (els.filterQ) els.filterQ.value = state.filters.q; // filter-q tidak bergantung pada opsi data
  wireEvents();
  updateView();
  loadData();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}

/* ---------- Section 25: ekspos untuk verifikasi T5 ---------- */
window.FormasiApp = {
  state,
  loadData,
  updateView,
  resetAll,
  removeFilter,
  applyFilters,
  sortRows,
  onSortHeader,
  openModal,
  closeModal,
  goToPage,
  totalPages,
  pageRows,
};
