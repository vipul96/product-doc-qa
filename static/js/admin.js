const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

function authHeader() {
  const token = sessionStorage.getItem("adminAuth");
  return token ? { Authorization: `Basic ${token}` } : {};
}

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

async function adminApi(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { ...authHeader(), ...(options.headers || {}) },
  });
  if (res.status === 401) {
    logout();
    throw new Error("Session expired. Please sign in again.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Request failed");
  return data;
}

function showAdmin() {
  $("#login-screen").classList.add("hidden");
  $("#admin-app").classList.remove("hidden");
  loadProducts();
}

function logout() {
  sessionStorage.removeItem("adminAuth");
  $("#admin-app").classList.add("hidden");
  $("#login-screen").classList.remove("hidden");
}

async function login(e) {
  e.preventDefault();
  const user = $("#login-user").value.trim();
  const pass = $("#login-pass").value;
  const token = btoa(`${user}:${pass}`);
  sessionStorage.setItem("adminAuth", token);
  try {
    await adminApi("/admin/products");
    $("#login-error").classList.add("hidden");
    showAdmin();
  } catch {
    sessionStorage.removeItem("adminAuth");
    $("#login-error").textContent = "Invalid username or password";
    $("#login-error").classList.remove("hidden");
  }
}

async function loadProducts() {
  try {
    const products = await adminApi("/admin/products");
    const list = $("#products-list");
    if (!products.length) {
      list.innerHTML = '<p class="muted">No products yet. Add a document above.</p>';
      return;
    }
    list.innerHTML = products.map((p) => `
      <div class="product-item">
        <strong>${esc(p.product_id)}</strong>
        <small>${esc(p.source_files.join(", ") || "PDF")}</small>
      </div>`).join("");
  } catch (err) {
    $("#products-list").innerHTML = `<p class="muted">${esc(err.message)}</p>`;
  }
}

function showResult(msg, err = false) {
  const el = $("#admin-result");
  el.textContent = msg;
  el.className = `result ${err ? "error" : "success"}`;
  el.classList.remove("hidden");
}

async function ingestUrl() {
  const productId = $("#product-id").value.trim().toLowerCase().replace(/\s+/g, "-");
  const url = $("#pdf-url").value.trim();
  if (!productId || !url) return toast("Product ID and URL required", true);
  const btn = $("#ingest-url-btn");
  btn.disabled = true;
  try {
    const r = await adminApi(`/admin/products/${encodeURIComponent(productId)}/ingest-url`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, doc_type: $("#doc-type").value, language: $("#language").value }),
    });
    showResult(r.message);
    toast("Document added");
    loadProducts();
  } catch (err) {
    showResult(err.message, true);
    toast(err.message, true);
  } finally {
    btn.disabled = false;
  }
}

async function uploadFile() {
  const productId = $("#product-id").value.trim().toLowerCase().replace(/\s+/g, "-");
  const file = $("#pdf-file").files[0];
  if (!productId || !file) return toast("Product ID and PDF required", true);
  const btn = $("#upload-file-btn");
  btn.disabled = true;
  const form = new FormData();
  form.append("file", file);
  const params = new URLSearchParams({ doc_type: $("#doc-type").value, language: $("#language").value });
  try {
    const r = await adminApi(`/admin/products/${encodeURIComponent(productId)}/upload?${params}`, {
      method: "POST",
      body: form,
    });
    showResult(r.message);
    toast("Document uploaded");
    $("#pdf-file").value = "";
    $("#file-name").textContent = "";
    loadProducts();
  } catch (err) {
    showResult(err.message, true);
    toast(err.message, true);
  } finally {
    btn.disabled = false;
  }
}

$$(".tab").forEach((tab) => tab.addEventListener("click", () => {
  $$(".tab").forEach((t) => t.classList.remove("active"));
  $$(".tab-panel").forEach((p) => p.classList.remove("active"));
  tab.classList.add("active");
  $(`#tab-${tab.dataset.tab}`).classList.add("active");
}));

$("#pdf-file").addEventListener("change", () => {
  $("#file-name").textContent = $("#pdf-file").files[0]?.name || "";
});

$("#login-form").addEventListener("submit", login);
$("#logout-btn").addEventListener("click", logout);
$("#ingest-url-btn").addEventListener("click", ingestUrl);
$("#upload-file-btn").addEventListener("click", uploadFile);
$("#refresh-products").addEventListener("click", loadProducts);

$("#pdf-url").value = "https://d28c6jni2fmamz.cloudfront.net/Brochure_Super_Star_Web_026575d7c4.pdf";
$("#product-id").value = "superstar";

if (sessionStorage.getItem("adminAuth")) {
  adminApi("/admin/products").then(showAdmin).catch(logout);
}
