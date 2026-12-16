/* OJBS MARKET — витрина. Данные берёт из products.json рядом с index.html.
   Обновить каталог: в боте /export, файл кладём сюда, git push. */

const BOT_USERNAME = "OJBS_SHOP_BOT"; // ← поставь username своего бота
const BOT_LINK = `https://t.me/${BOT_USERNAME}`;

const state = { products: [], category: null, query: "" };

const $ = (sel) => document.querySelector(sel);
const grid = $("#grid");
const chips = $("#chips");
const empty = $("#empty");
const search = $("#search");

function stars(n) {
  return `<span class="price">${n}<small>⭐</small></span>`;
}

function stockLabel(p) {
  if (p.stock < 0) return { text: "в наличии", out: false };
  if (p.stock === 0) return { text: "нет в наличии", out: true };
  return { text: `${p.stock} шт.`, out: false };
}

function card(p) {
  const st = stockLabel(p);
  const href = `${BOT_LINK}?start=prod_${p.id}`;
  return `
    <article class="card">
      <div class="card-top">
        <span class="cat-pill">${escapeHtml(p.emoji || "📦")} ${escapeHtml(p.category_title || p.category_slug)}</span>
        <span class="stock ${st.out ? "out" : ""}">${st.text}</span>
      </div>
      <h3>${escapeHtml(p.title)}</h3>
      <p>${escapeHtml(p.description || "Описание уточняется в боте.")}</p>
      <div class="card-foot">
        ${stars(p.price_stars)}
        <a class="buy" href="${href}" target="_blank" rel="noopener"
           ${st.out ? 'aria-disabled="true"' : ""}>${st.out ? "Нет" : "Купить"}</a>
      </div>
    </article>`;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function categories() {
  const seen = new Map();
  for (const p of state.products) {
    if (!seen.has(p.category_slug)) {
      seen.set(p.category_slug, {
        slug: p.category_slug,
        title: p.category_title || p.category_slug,
        emoji: p.emoji || "📦",
      });
    }
  }
  return [...seen.values()];
}

function renderChips() {
  const cats = categories();
  chips.innerHTML = "";
  const all = document.createElement("button");
  all.className = "chip" + (state.category === null ? " on" : "");
  all.textContent = "Всё";
  all.onclick = () => { state.category = null; render(); };
  chips.appendChild(all);

  for (const c of cats) {
    const b = document.createElement("button");
    b.className = "chip" + (state.category === c.slug ? " on" : "");
    b.textContent = `${c.emoji} ${c.title}`;
    b.onclick = () => { state.category = c.slug; render(); };
    chips.appendChild(b);
  }
}

function visible() {
  const q = state.query.trim().toLowerCase();
  return state.products.filter((p) => {
    if (state.category && p.category_slug !== state.category) return false;
    if (!q) return true;
    return (
      p.title.toLowerCase().includes(q) ||
      (p.description || "").toLowerCase().includes(q) ||
      (p.category_title || "").toLowerCase().includes(q)
    );
  });
}

function render() {
  renderChips();
  const list = visible();
  if (!list.length) {
    grid.innerHTML = "";
    empty.hidden = false;
    return;
  }
  empty.hidden = true;
  grid.innerHTML = list.map(card).join("");
}

function wireLinks() {
  for (const id of ["topCta", "heroCta", "footBot"]) {
    const el = document.getElementById(id);
    if (el) el.href = BOT_LINK;
  }
}

async function load() {
  wireLinks();
  search.addEventListener("input", (e) => {
    state.query = e.target.value;
    render();
  });

  try {
    const res = await fetch("products.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    state.products = (data.products || []).filter((p) => p.active !== 0);
    const count = $("#statCount");
    if (count) count.textContent = state.products.length;
    const upd = $("#updated");
    if (upd && data.updated_at) {
      upd.textContent = "Каталог обновлён: " + new Date(data.updated_at).toLocaleString("ru-RU");
    }
    render();
  } catch (err) {
    grid.innerHTML = "";
    empty.hidden = false;
    empty.textContent =
      "Каталог не загрузился. Открой витрину через GitHub Pages или локальный сервер — " +
      "файл products.json должен лежать рядом.";
    console.error("catalog load failed", err);
  }
}

load();
