const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.toggle("error", err);
  t.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), 3500);
}

function esc(s) {
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}

async function loadProducts() {
  try {
    const products = await fetch("/catalog/products").then((r) => r.json());
    const sel = $("#query-product");
    if (!products.length) {
      sel.innerHTML = '<option value="">No plans available yet</option>';
      return;
    }
    sel.innerHTML =
      '<option value="">Choose a product…</option>' +
      products.map((p) => `<option value="${esc(p.product_id)}">${esc(p.label)}</option>`).join("");
  } catch {
    toast("Could not load products", true);
  }
}

async function ask(e) {
  e.preventDefault();
  const productId = $("#query-product").value;
  const question = $("#question").value.trim();
  if (!productId || !question) return;

  $("#empty-state").classList.add("hidden");
  $("#chat-thread").classList.add("hidden");
  $("#loading").classList.remove("hidden");
  $("#ask-btn").disabled = true;

  try {
    const res = await fetch(`/products/${encodeURIComponent(productId)}/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Request failed");

    $("#user-msg").textContent = question;
    $("#bot-msg").textContent = data.answer;
    $("#loading").classList.add("hidden");
    $("#chat-thread").classList.remove("hidden");
  } catch (err) {
    $("#loading").classList.add("hidden");
    $("#empty-state").classList.remove("hidden");
    toast(err.message, true);
  } finally {
    $("#ask-btn").disabled = false;
  }
}

$$(".chip").forEach((c) => c.addEventListener("click", () => { $("#question").value = c.dataset.q; }));
$("#query-form").addEventListener("submit", ask);
loadProducts();
