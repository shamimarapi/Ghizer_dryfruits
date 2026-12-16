const API = "/api";
const CART_STORAGE_KEY = "faam.organicharvest.cart.v1";
const TOKEN_STORAGE_KEY = "faam.organicharvest.token.v1";
const FALLBACK_IMAGE = "/static/images/dry-fruit-mix.jpg";
const money = (value) => `PKR ${new Intl.NumberFormat("en-PK", { maximumFractionDigits: 0 }).format(Number(value || 0))}`;
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[character]));

const state = {
  catalog: [],
  products: [],
  categories: [],
  category: "",
  search: "",
  sort: "featured",
  cart: readCart(),
  token: localStorage.getItem(TOKEN_STORAGE_KEY),
  user: null,
  couponCode: "",
  quote: null,
  quoteRequest: 0,
  authMode: "login",
  activeProduct: null,
};

function readCart() {
  try {
    const stored = JSON.parse(localStorage.getItem(CART_STORAGE_KEY) || "[]");
    return Array.isArray(stored) ? stored.filter((item) =>
      Number.isInteger(Number(item.variant_id)) && Number.isInteger(Number(item.quantity)) && Number(item.quantity) > 0
    ) : [];
  } catch (error) {
    console.error("Could not read the saved shopping bag.", error);
    return [];
  }
}

function saveCart() {
  localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(state.cart));
  document.getElementById("cart-count").textContent = String(
    state.cart.reduce((total, item) => total + item.quantity, 0),
  );
  document.getElementById("drawer-count").textContent =
    `(${state.cart.reduce((total, item) => total + item.quantity, 0)})`;
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (state.token && options.auth !== false) {
    headers.set("Authorization", `Bearer ${state.token}`);
  }
  const response = await fetch(`${API}${path}`, { ...options, headers });
  if (response.status === 204) return null;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(body.detail)
      ? body.detail.map((issue) => issue.msg).join(" ")
      : body.detail;
    throw new Error(detail || "Something went wrong. Please try again.");
  }
  return body;
}

function showToast(message) {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(showToast.timeout);
  showToast.timeout = setTimeout(() => toast.classList.remove("visible"), 3300);
}

function showDialog(dialog) {
  if (!dialog.open) dialog.showModal();
  document.body.classList.add("modal-open");
}

function hideDialog(dialog) {
  if (dialog.open) dialog.close();
  if (!document.querySelector("dialog[open]")) document.body.classList.remove("modal-open");
}

function safeImage(url) {
  if (typeof url === "string" && (/^https?:\/\//i.test(url) || /^\/(?:uploads|static\/images)\/[\w.-]+$/.test(url))) {
    return url;
  }
  return FALLBACK_IMAGE;
}

function imageTag(url, alt, className = "") {
  return `<img class="${className}" src="${escapeHtml(safeImage(url))}" alt="${escapeHtml(alt)}" loading="lazy">`;
}

function availableVariants(product) {
  return [...(product.variants || [])].sort((a, b) => a.weight_grams - b.weight_grams);
}

function defaultVariant(product) {
  const variants = availableVariants(product);
  return variants.find((variant) => variant.stock_quantity > 0) || variants[0];
}

function weightLabel(grams) {
  return grams >= 1000 ? `${grams / 1000}kg` : `${grams}g`;
}

function productCard(product) {
  const variants = availableVariants(product);
  const selected = defaultVariant(product);
  if (!selected) return "";
  const onSale = selected.compare_at_price_pkr && Number(selected.compare_at_price_pkr) > Number(selected.price_pkr);
  return `<article class="product-card" data-product-card="${product.id}">
    <div class="product-image-wrap" data-view-product="${product.id}" role="button" tabindex="0" aria-label="View ${escapeHtml(product.name)}">
      ${imageTag(product.image_url, product.name, "product-image")}
      ${onSale ? '<span class="product-badge">A little less</span>' : ""}
      ${Number(product.rating) > 0 ? `<span class="product-badge rating-badge">★ ${escapeHtml(product.rating)}</span>` : ""}
    </div>
    <div class="product-info">
      <p class="product-category">${escapeHtml(product.category?.name || "Faam harvest")}</p>
      <h3><button class="product-title-button" type="button" data-view-product="${product.id}">${escapeHtml(product.name)}</button></h3>
      <div class="product-rating" aria-label="${Number(product.rating) || 0} out of 5 stars"><span>★★★★★</span><span>${Number(product.rating) > 0 ? `(${escapeHtml(Number(product.rating).toFixed(1))})` : "Naturally selected"}</span></div>
      <div class="product-buy-row">
        <div class="product-price"><span data-price-for="${product.id}">${money(selected.price_pkr)}</span>${onSale ? `<del data-compare-for="${product.id}">${money(selected.compare_at_price_pkr)}</del>` : `<del class="hidden" data-compare-for="${product.id}"></del>`}</div>
        <label class="sr-only" for="weight-${product.id}">Choose package size for ${escapeHtml(product.name)}</label>
        <select class="weight-select" id="weight-${product.id}" data-weight-select="${product.id}">
          ${variants.map((variant) => `<option value="${variant.id}" ${variant.id === selected.id ? "selected" : ""} ${variant.stock_quantity < 1 ? "disabled" : ""}>${weightLabel(variant.weight_grams)}${variant.stock_quantity < 1 ? " — sold out" : ""}</option>`).join("")}
        </select>
      </div>
      <button class="add-button" type="button" data-add-product="${product.id}" ${selected.stock_quantity < 1 ? "disabled" : ""}>${selected.stock_quantity < 1 ? "Out of stock" : "Add to bag"}</button>
    </div>
  </article>`;
}

function renderCategoryTiles() {
  const target = document.getElementById("category-grid");
  target.innerHTML = state.categories.map((category) => {
    const products = state.catalog.filter((product) => product.category_id === category.id);
    return `<a class="category-card" href="#shop" data-category-link="${escapeHtml(category.slug)}">
      <div class="category-photo">${imageTag(category.image_url || products[0]?.image_url, category.name)}</div>
      <div class="category-info"><strong>${escapeHtml(category.name)}</strong><span>${products.length} ${products.length === 1 ? "good thing" : "good things"}</span></div>
    </a>`;
  }).join("");
  renderCategoryFilters();
}

function renderCategoryFilters() {
  const categories = [{ slug: "", name: "Everything" }, ...state.categories];
  document.getElementById("filter-row").innerHTML = categories.map((category) =>
    `<button class="filter-chip ${state.category === category.slug ? "active" : ""}" type="button" data-category-filter="${escapeHtml(category.slug)}">${escapeHtml(category.name)}</button>`,
  ).join("");
}

function renderHomeSections() {
  const featured = state.catalog.filter((product) => product.is_featured).slice(0, 4);
  const arrivals = [...state.catalog].sort((a, b) => new Date(b.created_at) - new Date(a.created_at)).slice(0, 4);
  const offers = state.catalog.filter((product) => product.variants.some((variant) =>
    variant.compare_at_price_pkr && Number(variant.compare_at_price_pkr) > Number(variant.price_pkr),
  )).slice(0, 4);
  const bestsellerGrid = document.getElementById("bestseller-grid");
  const newArrivalGrid = document.getElementById("new-arrival-grid");
  const offersGrid = document.getElementById("offers-grid");
  if (bestsellerGrid) bestsellerGrid.innerHTML = featured.map(productCard).join("");
  if (newArrivalGrid) newArrivalGrid.innerHTML = arrivals.map(productCard).join("");
  if (offersGrid) offersGrid.innerHTML = offers.map(productCard).join("");
}

function renderProductList() {
  const target = document.getElementById("product-grid");
  target.innerHTML = state.products.map(productCard).join("");
  document.getElementById("empty-products").classList.toggle("hidden", state.products.length > 0);
}

async function loadStore() {
  try {
    const [categories, products] = await Promise.all([
      api("/categories", { auth: false }),
      api("/products?limit=100&sort=featured", { auth: false }),
    ]);
    state.categories = categories;
    state.catalog = products;
    renderCategoryTiles();
    renderHomeSections();
    await refreshProductList();
  } catch (error) {
    document.getElementById("category-grid").innerHTML =
      `<p class="loading-note">The storehouse is taking a moment. ${escapeHtml(error.message)}</p>`;
    document.getElementById("product-grid").innerHTML =
      `<p class="loading-note">We couldn't reach the store just now. Please refresh to try again.</p>`;
    console.error("Could not load the Faam catalog.", error);
  }
}

async function refreshProductList() {
  const params = new URLSearchParams({ sort: state.sort, limit: "100" });
  if (state.search) params.set("q", state.search);
  if (state.category) params.set("category", state.category);
  const products = await api(`/products?${params.toString()}`, { auth: false });
  state.products = products;
  renderProductList();
}

function selectedVariant(productId) {
  const select = document.querySelector(`[data-weight-select="${productId}"]`);
  const product = state.catalog.find((item) => item.id === Number(productId));
  return product?.variants.find((variant) => variant.id === Number(select?.value)) || defaultVariant(product || {});
}

function addProductToCart(productId, variantId = null, quantity = 1) {
  const product = state.catalog.find((item) => item.id === Number(productId));
  const variant = variantId
    ? product?.variants.find((item) => item.id === Number(variantId))
    : selectedVariant(productId);
  if (!product || !variant) {
    showToast("That package is no longer available.");
    return;
  }
  if (state.token) {
    addRemoteCartItem(variant.id, quantity);
    return;
  }
  const existing = state.cart.find((item) => item.variant_id === variant.id);
  if ((existing?.quantity || 0) + quantity > variant.stock_quantity) {
    showToast("We don't have that many in the storehouse just now.");
    return;
  }
  if (existing) existing.quantity += quantity;
  else state.cart.push({
    item_id: null,
    variant_id: variant.id,
    product_id: product.id,
    product_name: product.name,
    image_url: product.image_url,
    weight_grams: variant.weight_grams,
    unit_price_pkr: variant.price_pkr,
    quantity,
    stock_quantity: variant.stock_quantity,
  });
  saveCart();
  state.quote = null;
  renderCart();
  openCart();
  recalculateQuote();
  showToast(`${product.name} added to your bag.`);
}

async function addRemoteCartItem(variantId, quantity) {
  try {
    await api("/cart/items", { method: "POST", body: JSON.stringify({ variant_id: variantId, quantity }) });
    await refreshRemoteCart();
    openCart();
    recalculateQuote();
    showToast("A little goodness added to your bag.");
  } catch (error) {
    showToast(error.message);
  }
}

async function refreshRemoteCart() {
  const cart = await api("/cart");
  state.cart = cart.items.map((item) => ({
    item_id: item.item_id,
    variant_id: item.variant_id,
    product_id: item.product_id,
    product_name: item.product_name,
    image_url: item.image_url,
    weight_grams: item.weight_grams,
    unit_price_pkr: item.unit_price_pkr,
    quantity: item.quantity,
    stock_quantity: item.stock_quantity,
  }));
  saveCart();
  renderCart();
}

function openCart() {
  document.getElementById("scrim").classList.remove("hidden");
  document.getElementById("cart-drawer").classList.add("open");
  document.getElementById("cart-drawer").setAttribute("aria-hidden", "false");
  document.body.classList.add("modal-open");
}

function closeCart() {
  document.getElementById("scrim").classList.add("hidden");
  document.getElementById("cart-drawer").classList.remove("open");
  document.getElementById("cart-drawer").setAttribute("aria-hidden", "true");
  if (!document.querySelector("dialog[open]")) document.body.classList.remove("modal-open");
}

function renderCart() {
  const empty = state.cart.length === 0;
  document.getElementById("cart-empty").classList.toggle("hidden", !empty);
  document.getElementById("cart-summary").classList.toggle("hidden", empty);
  const container = document.getElementById("cart-items");
  container.innerHTML = state.cart.map((item) => `<article class="cart-line">
    ${imageTag(item.image_url, item.product_name)}
    <div class="cart-line-copy"><strong>${escapeHtml(item.product_name)}</strong><small>${weightLabel(item.weight_grams)} · ${money(item.unit_price_pkr)} each</small>
      <div class="quantity-control"><button type="button" aria-label="Decrease quantity" data-quantity-change="${item.variant_id}" data-delta="-1">−</button><span>${item.quantity}</span><button type="button" aria-label="Increase quantity" data-quantity-change="${item.variant_id}" data-delta="1">+</button></div>
    </div>
    <div class="cart-line-side"><span>${money(Number(item.unit_price_pkr) * item.quantity)}</span><button class="remove-item" type="button" data-remove-item="${item.variant_id}">Remove</button></div>
  </article>`).join("");
  saveCart();
  const quote = state.quote;
  document.getElementById("cart-subtotal").textContent = quote ? money(quote.subtotal_pkr) : empty ? money(0) : "Checking…";
  document.getElementById("cart-delivery").textContent = quote
    ? quote.delivery_fee_pkr === "0.00" || Number(quote.delivery_fee_pkr) === 0 ? "On us" : money(quote.delivery_fee_pkr)
    : empty ? "—" : "Checking…";
  document.getElementById("cart-total").textContent = quote ? money(quote.total_pkr) : empty ? money(0) : "Checking…";
  document.getElementById("discount-row").classList.toggle("hidden", !quote || Number(quote.discount_pkr) <= 0);
  if (quote && Number(quote.discount_pkr) > 0) {
    document.getElementById("cart-discount").textContent = `− ${money(quote.discount_pkr)}`;
  }
  const deliveryNote = document.getElementById("delivery-note");
  deliveryNote.textContent = quote
    ? (Number(quote.delivery_fee_pkr) === 0 ? "Your delivery is on us." : "Complimentary delivery on orders over PKR 5,000.")
    : empty ? "" : "Confirming today's prices and delivery.";
  document.getElementById("checkout-open").disabled = !quote || empty;
  document.getElementById("coupon-code").value = state.couponCode;
}

async function recalculateQuote() {
  const requestId = ++state.quoteRequest;
  if (!state.cart.length) {
    state.quote = null;
    renderCart();
    return;
  }
  state.quote = null;
  renderCart();
  try {
    const quote = await api("/checkout/quote", {
      method: "POST",
      auth: false,
      body: JSON.stringify({
        items: state.cart.map((item) => ({ variant_id: item.variant_id, quantity: item.quantity })),
        coupon_code: state.couponCode || null,
      }),
    });
    if (requestId !== state.quoteRequest) return;
    state.quote = quote;
    document.getElementById("coupon-message").textContent = quote.coupon_code
      ? `A little extra with ${quote.coupon_code}.`
      : "";
    renderCart();
  } catch (error) {
    if (requestId !== state.quoteRequest) return;
    document.getElementById("coupon-message").textContent = state.couponCode ? error.message : "";
    document.getElementById("delivery-note").textContent = error.message;
    document.getElementById("cart-subtotal").textContent = "Please check your bag";
    document.getElementById("cart-delivery").textContent = "—";
    document.getElementById("cart-total").textContent = "—";
    document.getElementById("checkout-open").disabled = true;
  }
}

async function changeQuantity(variantId, delta) {
  const item = state.cart.find((entry) => entry.variant_id === variantId);
  if (!item) return;
  const newQuantity = item.quantity + delta;
  if (newQuantity > item.stock_quantity) {
    showToast("That's all we have in the storehouse just now.");
    return;
  }
  try {
    if (state.token && item.item_id) {
      await api(`/cart/items/${item.item_id}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity: newQuantity }),
      });
      await refreshRemoteCart();
    } else {
      if (newQuantity < 1) state.cart = state.cart.filter((entry) => entry.variant_id !== variantId);
      else item.quantity = newQuantity;
      state.quote = null;
      saveCart();
      renderCart();
    }
    recalculateQuote();
  } catch (error) {
    showToast(error.message);
  }
}

async function removeCartItem(variantId) {
  const item = state.cart.find((entry) => entry.variant_id === variantId);
  if (!item) return;
  try {
    if (state.token && item.item_id) {
      await api(`/cart/items/${item.item_id}`, { method: "DELETE" });
      await refreshRemoteCart();
    } else {
      state.cart = state.cart.filter((entry) => entry.variant_id !== variantId);
      state.quote = null;
      saveCart();
      renderCart();
    }
    recalculateQuote();
  } catch (error) {
    showToast(error.message);
  }
}

function openCheckout() {
  if (!state.quote || !state.cart.length) {
    showToast("Please wait while we confirm your bag.");
    return;
  }
  document.getElementById("checkout-summary").innerHTML =
    `<span>${state.cart.reduce((sum, item) => sum + item.quantity, 0)} carefully chosen item(s)</span><strong>${money(state.quote.total_pkr)}</strong>`;
  const form = document.getElementById("checkout-form");
  if (state.user) {
    form.elements.customer_name.value = state.user.full_name;
    form.elements.phone.value = state.user.phone || "";
    form.elements.email.value = state.user.email;
  }
  document.getElementById("checkout-error").classList.add("hidden");
  showDialog(document.getElementById("checkout-modal"));
}

async function placeOrder(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const errorNote = document.getElementById("checkout-error");
  errorNote.classList.add("hidden");
  button.disabled = true;
  button.textContent = "Preparing your order…";
  try {
    const data = Object.fromEntries(new FormData(form).entries());
    const order = await api("/checkout", {
      method: "POST",
      body: JSON.stringify({
        ...data,
        email: data.email || null,
        coupon_code: state.couponCode || null,
        items: state.cart.map((item) => ({ variant_id: item.variant_id, quantity: item.quantity })),
      }),
    });
    state.cart = [];
    state.quote = null;
    state.couponCode = "";
    localStorage.removeItem(CART_STORAGE_KEY);
    closeCart();
    hideDialog(document.getElementById("checkout-modal"));
    renderCart();
    const transferNote = order.payment_method === "bank_transfer"
      ? " Our team will send bank-transfer instructions separately; no payment was taken online."
      : "";
    document.getElementById("confirmation-content").innerHTML =
      `<p class="eyebrow">A LOVELY CHOICE</p><h2>Thank you, ${escapeHtml(order.customer_name.split(" ")[0])}.</h2>
      <p>Your order has found its way to us. We'll take it from here.</p>
      <div class="confirmation-number"><span>Order number</span><strong>${escapeHtml(order.order_number)}</strong></div>
      <div class="confirmation-number"><span>Order total</span><strong>${money(order.total_pkr)}</strong></div>
      <p class="payment-note">${escapeHtml(transferNote.trim() || `Your order is ${order.status}. We'll be in touch soon.`)}</p>
      <p class="confirmation-help">Keep your order number and phone handy to track your delivery.</p>
      <button class="button button-dark modal-submit" type="button" data-confirm-close>Back to the store <span>→</span></button>`;
    showDialog(document.getElementById("confirmation-modal"));
  } catch (error) {
    errorNote.textContent = error.message;
    errorNote.classList.remove("hidden");
  } finally {
    button.disabled = false;
    button.innerHTML = 'Place my order <span>→</span>';
  }
}

async function applyCoupon(event) {
  event.preventDefault();
  const code = document.getElementById("coupon-code").value.trim();
  if (!code) {
    state.couponCode = "";
    state.quote = null;
    await recalculateQuote();
    return;
  }
  state.couponCode = code;
  await recalculateQuote();
}

function setAuthMode(mode) {
  state.authMode = mode;
  const register = mode === "register";
  document.getElementById("account-title").textContent = register ? "Make yourself at home." : "Come on in.";
  document.querySelectorAll("[data-auth-mode]").forEach((button) => {
    button.classList.toggle("active", button.dataset.authMode === mode);
  });
  document.querySelector(".account-name-field").classList.toggle("hidden", !register);
  document.querySelector(".account-phone-field").classList.toggle("hidden", !register);
  document.getElementById("account-form").elements.password.autocomplete = register ? "new-password" : "current-password";
  document.getElementById("account-submit").innerHTML = register ? "Create my account <span>→</span>" : "Sign in <span>→</span>";
  document.getElementById("account-error").classList.add("hidden");
}

function renderAccount() {
  const signedIn = Boolean(state.user);
  document.getElementById("account-tabs").classList.toggle("hidden", signedIn);
  document.getElementById("account-form").classList.toggle("hidden", signedIn);
  document.getElementById("account-signed-in").classList.toggle("hidden", !signedIn);
  if (signedIn) {
    document.getElementById("account-title").textContent = "Good to see you.";
    document.getElementById("account-welcome").textContent = `Welcome back, ${state.user.full_name}.`;
    document.getElementById("admin-open").classList.toggle("hidden", state.user.role !== "admin");
  } else {
    setAuthMode("login");
  }
}

async function submitAccount(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const errorNote = document.getElementById("account-error");
  errorNote.classList.add("hidden");
  const values = Object.fromEntries(new FormData(form).entries());
  try {
    if (state.authMode === "register") {
      await api("/auth/register", {
        method: "POST",
        auth: false,
        body: JSON.stringify({
          full_name: values.full_name,
          email: values.email,
          phone: values.phone || null,
          password: values.password,
        }),
      });
    }
    const token = await api("/auth/login/json", {
      method: "POST",
      auth: false,
      body: JSON.stringify({ email: values.email, password: values.password }),
    });
    state.token = token.access_token;
    localStorage.setItem(TOKEN_STORAGE_KEY, state.token);
    state.user = await api("/auth/me");
    await mergeGuestCart();
    renderAccount();
    showToast(`Welcome${state.user.full_name ? `, ${state.user.full_name.split(" ")[0]}` : ""}.`);
  } catch (error) {
    errorNote.textContent = error.message;
    errorNote.classList.remove("hidden");
  }
}

async function mergeGuestCart() {
  const guestItems = [...state.cart];
  const remote = await api("/cart");
  for (const item of guestItems) {
    const existing = remote.items.find((line) => line.variant_id === item.variant_id);
    const existingQuantity = existing?.quantity || 0;
    const additional = Math.min(item.quantity, Math.max(0, item.stock_quantity - existingQuantity));
    if (additional > 0) {
      await api("/cart/items", {
        method: "POST",
        body: JSON.stringify({ variant_id: item.variant_id, quantity: additional }),
      });
    }
  }
  await refreshRemoteCart();
  recalculateQuote();
}

async function restoreSession() {
  if (!state.token) {
    saveCart();
    renderCart();
    return;
  }
  try {
    state.user = await api("/auth/me");
    await refreshRemoteCart();
    recalculateQuote();
  } catch (error) {
    state.token = null;
    state.user = null;
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    console.error("Your saved session could not be restored.", error);
    saveCart();
    renderCart();
  }
}

async function openOrders() {
  const target = document.getElementById("account-orders");
  target.innerHTML = '<p class="loading-note">Finding your orders...</p>';
  try {
    const orders = await api("/orders/mine");
    target.innerHTML = orders.length ? orders.map((order) => `<div class="account-order"><strong>${escapeHtml(order.order_number)}</strong><span>${escapeHtml(order.status)}</span><span>${money(order.total_pkr)}</span></div>`).join("") : "<p>You haven't placed an order yet. The storehouse is ready when you are.</p>";
  } catch (error) {
    target.textContent = error.message;
  }
}

function logout() {
  state.token = null;
  state.user = null;
  state.quote = null;
  localStorage.removeItem(TOKEN_STORAGE_KEY);
  saveCart();
  renderCart();
  renderAccount();
  hideDialog(document.getElementById("account-modal"));
  showToast("You have signed out.");
}

function showProductDetails(productId) {
  const product = state.catalog.find((item) => item.id === Number(productId));
  if (!product) return;
  state.activeProduct = product;
  const variants = availableVariants(product);
  const first = variants.find((variant) => variant.stock_quantity > 0) || variants[0];
  document.getElementById("product-detail").innerHTML = `<button type="button" class="close-button product-close" data-close-modal aria-label="Close">×</button>
    <div class="product-detail-layout">${imageTag(product.image_url, product.name, "product-detail-image")}
      <div class="product-detail-copy"><p class="eyebrow">${escapeHtml(product.category?.name || "FROM FAAM")}</p><h2>${escapeHtml(product.name)}</h2>
      <p class="product-detail-rating">★★★★★ <span>${Number(product.rating) > 0 ? `${escapeHtml(Number(product.rating).toFixed(1))} / 5` : "A Faam organic favourite"}</span></p>
      <p class="product-detail-description">${escapeHtml(product.description)}</p><p class="product-detail-sku">A little note from the storehouse · ${escapeHtml(product.sku)}</p>
      <label class="product-detail-weight">Choose your package<select id="detail-weight-select">${variants.map((variant) => `<option value="${variant.id}" ${variant.id === first?.id ? "selected" : ""} ${variant.stock_quantity < 1 ? "disabled" : ""}>${weightLabel(variant.weight_grams)} · ${money(variant.price_pkr)}${variant.stock_quantity < 1 ? " · sold out" : ""}</option>`).join("")}</select></label>
      <p class="product-detail-price" id="detail-price">${money(first?.price_pkr)}</p><p class="product-stock">${first?.stock_quantity > 0 ? "In the storehouse and ready to go" : "This harvest is resting for now"}</p>
      <button type="button" class="button button-dark detail-add" data-detail-add="${product.id}" ${first?.stock_quantity < 1 ? "disabled" : ""}>Add to my bag <span>→</span></button></div>
    </div>`;
  showDialog(document.getElementById("product-modal"));
}

function updateSelectedPrice(select) {
  const productId = Number(select.dataset.weightSelect);
  const variant = selectedVariant(productId);
  if (!variant) return;
  const price = document.querySelector(`[data-price-for="${productId}"]`);
  const compare = document.querySelector(`[data-compare-for="${productId}"]`);
  const button = document.querySelector(`[data-add-product="${productId}"]`);
  if (price) price.textContent = money(variant.price_pkr);
  if (compare) {
    const discounted = variant.compare_at_price_pkr && Number(variant.compare_at_price_pkr) > Number(variant.price_pkr);
    compare.textContent = discounted ? money(variant.compare_at_price_pkr) : "";
    compare.classList.toggle("hidden", !discounted);
  }
  if (button) {
    button.disabled = variant.stock_quantity < 1;
    button.textContent = variant.stock_quantity < 1 ? "Out of stock" : "Add to bag";
  }
}

async function submitTracking(event) {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(event.currentTarget).entries());
  const errorNote = document.getElementById("track-error");
  const result = document.getElementById("track-result");
  errorNote.classList.add("hidden");
  result.innerHTML = "";
  try {
    const order = await api(`/orders/track/${encodeURIComponent(values.order_number.trim())}?phone=${encodeURIComponent(values.phone.trim())}`, { auth: false });
    result.innerHTML = `<div class="track-result"><strong>${escapeHtml(order.order_number)}</strong><br>Status: ${escapeHtml(order.status)}<br>Total: ${money(order.total_pkr)}<br>Placed: ${new Date(order.created_at).toLocaleDateString()}</div>`;
  } catch (error) {
    errorNote.textContent = error.message;
    errorNote.classList.remove("hidden");
  }
}

async function applyCategory(category) {
  state.category = category;
  renderCategoryFilters();
  try {
    await refreshProductList();
  } catch (error) {
    showToast(error.message);
  }
}

function slugify(value) {
  return value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

async function loadAdminDashboard() {
  try {
    const [metrics, orders, products, reviews] = await Promise.all([
      api("/admin/dashboard"),
      api("/admin/orders"),
      api("/admin/products"),
      api("/admin/reviews"),
    ]);
    document.getElementById("admin-metrics").innerHTML = [
      ["Delivered sales", money(metrics.total_sales_pkr)],
      ["All orders", metrics.order_count],
      ["Customers", metrics.customer_count],
      ["Need a look", metrics.pending_orders],
    ].map(([label, value]) => `<div class="metric-card"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join("");
    document.getElementById("admin-orders").innerHTML = orders.length ? orders.map((order) => `<div class="admin-row">
      <div><strong>${escapeHtml(order.order_number)} · ${escapeHtml(order.customer_name)}</strong><small>${money(order.total_pkr)} · ${escapeHtml(order.city)} · ${new Date(order.created_at).toLocaleDateString()}</small></div>
      <select aria-label="Update status for ${escapeHtml(order.order_number)}" data-order-status="${escapeHtml(order.order_number)}">
        ${["pending", "confirmed", "processing", "shipped", "delivered", "cancelled"].map((status) => `<option value="${status}" ${status === order.status ? "selected" : ""}>${status}</option>`).join("")}
      </select></div>`).join("") : '<p class="loading-note">The first order is still to come.</p>';
    document.getElementById("admin-products").innerHTML = products.map((product) => `<div class="admin-product">
      <div class="admin-row"><div><strong>${escapeHtml(product.name)}</strong><small>${escapeHtml(product.sku)} · ${product.is_active ? "Available" : "Archived"}</small></div>
        <button type="button" data-edit-product="${product.id}">Edit</button><button type="button" data-archive-product="${product.id}" ${product.is_active ? "" : "disabled"}>Archive</button></div>
      <div class="admin-variant-list">${product.variants.map((variant) => `<div class="admin-variant-row"><span>${weightLabel(variant.weight_grams)}</span><label>Price<input type="number" min="0" step="1" value="${Number(variant.price_pkr)}" data-variant-price="${variant.id}" aria-label="Price for ${escapeHtml(product.name)} ${weightLabel(variant.weight_grams)}"></label><label>Stock<input type="number" min="0" step="1" value="${variant.stock_quantity}" data-variant-stock="${variant.id}" aria-label="Stock for ${escapeHtml(product.name)} ${weightLabel(variant.weight_grams)}"></label><button type="button" data-save-variant="${variant.id}">Save</button></div>`).join("")}</div>
      <label class="admin-upload">Replace product photo<input type="file" accept="image/png,image/jpeg,image/webp" data-upload-product="${product.id}"></label>
    </div>`).join("");
    document.getElementById("admin-category-select").innerHTML = state.categories.map((category) =>
      `<option value="${category.id}">${escapeHtml(category.name)}</option>`,
    ).join("");
    document.getElementById("admin-categories").innerHTML = state.categories.map((category) =>
      `<div class="admin-row"><div><strong>${escapeHtml(category.name)}</strong><small>${escapeHtml(category.slug)}</small></div><button type="button" data-edit-category="${category.id}">Edit</button></div>`,
    ).join("");
    document.getElementById("admin-reviews").innerHTML = reviews.length ? reviews.map((review) =>
      `<div class="admin-row"><div><strong>${escapeHtml(review.product_name)} · ${"★".repeat(review.rating)}</strong><small>${escapeHtml(review.customer_name)} · ${escapeHtml(review.comment || "No written comment")}</small></div><button type="button" data-approve-review="${review.id}">Approve</button></div>`,
    ).join("") : '<p class="loading-note">No reviews waiting for approval.</p>';
    showDialog(document.getElementById("admin-modal"));
  } catch (error) {
    showToast(error.message);
  }
}

async function handleAdminOrderStatus(select) {
  try {
    await api(`/admin/orders/${encodeURIComponent(select.dataset.orderStatus)}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: select.value }),
    });
    showToast("Order status updated.");
    await loadAdminDashboard();
  } catch (error) {
    showToast(error.message);
    await loadAdminDashboard();
  }
}

async function createAdminProduct(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const values = Object.fromEntries(new FormData(form).entries());
  const message = document.getElementById("admin-product-message");
  message.classList.add("hidden");
  try {
    const price = Number(values.price);
    await api("/admin/products", {
      method: "POST",
      body: JSON.stringify({
        category_id: Number(values.category_id),
        name: values.name,
        slug: slugify(values.name),
        sku: values.sku,
        description: values.description,
        base_price_pkr: price,
        image_url: values.image_url || "",
        is_active: true,
        is_featured: false,
        variants: [
          { weight_grams: 250, price_pkr: price, compare_at_price_pkr: null, stock_quantity: Number(values.stock) },
          { weight_grams: 500, price_pkr: price * 2, compare_at_price_pkr: null, stock_quantity: Number(values.stock) },
          { weight_grams: 1000, price_pkr: price * 4, compare_at_price_pkr: null, stock_quantity: Number(values.stock) },
        ],
      }),
    });
    form.reset();
    await loadStore();
    await loadAdminDashboard();
    showToast("Your new product is in the storehouse.");
  } catch (error) {
    message.textContent = error.message;
    message.classList.remove("hidden");
  }
}

async function createAdminCategory(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const values = Object.fromEntries(new FormData(form).entries());
  try {
    await api("/admin/categories", {
      method: "POST",
      body: JSON.stringify({
        name: values.name,
        slug: slugify(values.name),
        description: "",
        image_url: values.image_url || "",
      }),
    });
    form.reset();
    await loadStore();
    await loadAdminDashboard();
    showToast("The new category is ready.");
  } catch (error) {
    showToast(error.message);
  }
}

async function createAdminCoupon(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const values = Object.fromEntries(new FormData(form).entries());
  try {
    await api("/admin/coupons", {
      method: "POST",
      body: JSON.stringify({
        ...values,
        code: values.code.toUpperCase(),
        discount_value: Number(values.discount_value),
        minimum_order_pkr: Number(values.minimum_order_pkr),
      }),
    });
    form.reset();
    showToast("Your discount code is ready to share.");
  } catch (error) {
    showToast(error.message);
  }
}

async function editAdminProduct(productId) {
  const product = state.catalog.find((item) => item.id === Number(productId));
  if (!product) return;
  const name = window.prompt("Product name:", product.name);
  if (name === null) return;
  const description = window.prompt("Product description:", product.description);
  if (description === null) return;
  try {
    await api(`/admin/products/${product.id}`, {
      method: "PATCH",
      body: JSON.stringify({ name: name.trim(), description }),
    });
    await loadStore();
    await loadAdminDashboard();
    showToast("Product details updated.");
  } catch (error) {
    showToast(error.message);
  }
}

async function archiveAdminProduct(productId) {
  if (!window.confirm("Archive this product so customers can no longer order it?")) return;
  try {
    await api(`/admin/products/${productId}`, { method: "DELETE" });
    await loadStore();
    await loadAdminDashboard();
    showToast("Product archived.");
  } catch (error) {
    showToast(error.message);
  }
}

async function saveAdminVariant(variantId) {
  const price = document.querySelector(`[data-variant-price="${variantId}"]`);
  const stock = document.querySelector(`[data-variant-stock="${variantId}"]`);
  try {
    await api(`/admin/variants/${variantId}`, {
      method: "PATCH",
      body: JSON.stringify({ price_pkr: Number(price.value), stock_quantity: Number(stock.value) }),
    });
    await loadStore();
    await loadAdminDashboard();
    showToast("Package price and stock updated.");
  } catch (error) {
    showToast(error.message);
  }
}

async function uploadProductImage(input) {
  const file = input.files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  try {
    await api(`/admin/products/${input.dataset.uploadProduct}/images`, { method: "POST", body: form });
    await loadStore();
    await loadAdminDashboard();
    showToast("The product photo has been updated.");
  } catch (error) {
    showToast(error.message);
    input.value = "";
  }
}

async function editAdminCategory(categoryId) {
  const category = state.categories.find((item) => item.id === Number(categoryId));
  if (!category) return;
  const name = window.prompt("Category name:", category.name);
  if (name === null) return;
  const description = window.prompt("Short category description:", category.description || "");
  if (description === null) return;
  try {
    await api(`/admin/categories/${category.id}`, {
      method: "PATCH",
      body: JSON.stringify({ name: name.trim(), description }),
    });
    await loadStore();
    await loadAdminDashboard();
    showToast("Category details updated.");
  } catch (error) {
    showToast(error.message);
  }
}

async function approveAdminReview(reviewId) {
  try {
    await api(`/admin/reviews/${reviewId}/approve`, { method: "PATCH" });
    await loadAdminDashboard();
    showToast("Review approved and product rating updated.");
  } catch (error) {
    showToast(error.message);
  }
}

async function subscribeNewsletter(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const message = document.getElementById("newsletter-message");
  try {
    const result = await api("/newsletter", {
      method: "POST",
      auth: false,
      body: JSON.stringify({ email: form.elements.email.value }),
    });
    message.textContent = result.message;
    form.reset();
  } catch (error) {
    message.textContent = error.message;
  }
}

document.getElementById("search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  state.search = document.getElementById("search-input").value.trim();
  try {
    await refreshProductList();
    document.getElementById("shop").scrollIntoView({ behavior: "smooth" });
  } catch (error) {
    showToast(error.message);
  }
});

document.getElementById("search-input").addEventListener("input", (event) => {
  clearTimeout(document.getElementById("search-input").searchTimer);
  document.getElementById("search-input").searchTimer = setTimeout(async () => {
    state.search = event.target.value.trim();
    try { await refreshProductList(); } catch (error) { showToast(error.message); }
  }, 280);
});

document.getElementById("sort-products").addEventListener("change", async (event) => {
  state.sort = event.target.value;
  try { await refreshProductList(); } catch (error) { showToast(error.message); }
});
document.getElementById("filter-row").addEventListener("click", (event) => {
  const button = event.target.closest("[data-category-filter]");
  if (button) applyCategory(button.dataset.categoryFilter);
});
document.getElementById("category-grid").addEventListener("click", (event) => {
  const link = event.target.closest("[data-category-link]");
  if (link) {
    event.preventDefault();
    applyCategory(link.dataset.categoryLink);
    document.getElementById("shop").scrollIntoView({ behavior: "smooth" });
  }
});
document.getElementById("clear-filters").addEventListener("click", async (event) => {
  event.preventDefault();
  state.category = "";
  state.search = "";
  document.getElementById("search-input").value = "";
  document.getElementById("sort-products").value = "featured";
  state.sort = "featured";
  renderCategoryFilters();
  await refreshProductList();
});
document.getElementById("product-grid").addEventListener("change", (event) => {
  if (event.target.matches("[data-weight-select]")) updateSelectedPrice(event.target);
});

document.body.addEventListener("click", (event) => {
  const addButton = event.target.closest("[data-add-product]");
  if (addButton) {
    addProductToCart(addButton.dataset.addProduct);
    return;
  }
  const detailAddButton = event.target.closest("[data-detail-add]");
  if (detailAddButton) {
    const productId = Number(detailAddButton.dataset.detailAdd);
    const variantId = Number(document.getElementById("detail-weight-select").value);
    addProductToCart(productId, variantId);
    hideDialog(document.getElementById("product-modal"));
    return;
  }
  const detailLink = event.target.closest("[data-view-product]");
  if (detailLink) {
    showProductDetails(detailLink.dataset.viewProduct);
    return;
  }
  const quantityButton = event.target.closest("[data-quantity-change]");
  if (quantityButton) {
    changeQuantity(Number(quantityButton.dataset.quantityChange), Number(quantityButton.dataset.delta));
    return;
  }
  const removeButton = event.target.closest("[data-remove-item]");
  if (removeButton) {
    removeCartItem(Number(removeButton.dataset.removeItem));
    return;
  }
  if (event.target.closest("[data-close-drawer]")) closeCart();
  if (event.target.closest("[data-close-modal]")) {
    const dialog = event.target.closest("dialog");
    if (dialog) hideDialog(dialog);
  }
  if (event.target.closest("[data-confirm-close]")) hideDialog(document.getElementById("confirmation-modal"));
  if (event.target.closest("#cart-open")) {
    openCart();
    recalculateQuote();
  }
  if (event.target.closest("#account-button")) {
    renderAccount();
    showDialog(document.getElementById("account-modal"));
  }
  if (event.target.closest("#track-order-open")) showDialog(document.getElementById("track-modal"));
  if (event.target.closest("#checkout-open")) openCheckout();
  if (event.target.closest("#logout-button")) logout();
  if (event.target.closest("#orders-open")) openOrders();
  if (event.target.closest("#admin-open")) loadAdminDashboard();
  const editButton = event.target.closest("[data-edit-product]");
  if (editButton) editAdminProduct(Number(editButton.dataset.editProduct));
  const archiveButton = event.target.closest("[data-archive-product]");
  if (archiveButton) archiveAdminProduct(Number(archiveButton.dataset.archiveProduct));
  const variantButton = event.target.closest("[data-save-variant]");
  if (variantButton) saveAdminVariant(Number(variantButton.dataset.saveVariant));
  const categoryButton = event.target.closest("[data-edit-category]");
  if (categoryButton) editAdminCategory(Number(categoryButton.dataset.editCategory));
  const reviewButton = event.target.closest("[data-approve-review]");
  if (reviewButton) approveAdminReview(Number(reviewButton.dataset.approveReview));
});

document.body.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && event.target.matches("[data-view-product]")) {
    showProductDetails(event.target.dataset.viewProduct);
  }
});

document.getElementById("scrim").addEventListener("click", closeCart);
document.querySelectorAll("[data-close-drawer]").forEach((button) => button.addEventListener("click", closeCart));
document.querySelectorAll("[data-auth-mode]").forEach((button) => button.addEventListener("click", () => setAuthMode(button.dataset.authMode)));
document.getElementById("account-form").addEventListener("submit", submitAccount);
document.getElementById("checkout-form").addEventListener("submit", placeOrder);
document.getElementById("coupon-form").addEventListener("submit", applyCoupon);
document.getElementById("track-form").addEventListener("submit", submitTracking);
document.getElementById("admin-product-form").addEventListener("submit", createAdminProduct);
document.getElementById("admin-category-form").addEventListener("submit", createAdminCategory);
document.getElementById("admin-coupon-form").addEventListener("submit", createAdminCoupon);
document.getElementById("newsletter-form").addEventListener("submit", subscribeNewsletter);
document.getElementById("admin-orders").addEventListener("change", (event) => {
  if (event.target.matches("[data-order-status]")) handleAdminOrderStatus(event.target);
});
document.getElementById("admin-products").addEventListener("change", (event) => {
  if (event.target.matches("[data-upload-product]")) uploadProductImage(event.target);
});
document.getElementById("menu-toggle").addEventListener("click", (event) => {
  const nav = document.querySelector(".main-nav");
  const isOpen = nav.classList.toggle("open");
  event.currentTarget.setAttribute("aria-expanded", String(isOpen));
});
document.querySelectorAll(".main-nav a").forEach((link) => link.addEventListener("click", () => {
  document.querySelector(".main-nav").classList.remove("open");
  document.getElementById("menu-toggle").setAttribute("aria-expanded", "false");
}));
document.getElementById("product-detail").addEventListener("change", (event) => {
  if (event.target.id !== "detail-weight-select") return;
  const variant = state.activeProduct?.variants.find((item) => item.id === Number(event.target.value));
  if (!variant) return;
  document.getElementById("detail-price").textContent = money(variant.price_pkr);
  document.querySelector(".product-stock").textContent = variant.stock_quantity > 0
    ? "In the storehouse and ready to go" : "This harvest is resting for now";
  document.querySelector("[data-detail-add]").disabled = variant.stock_quantity < 1;
});
document.querySelectorAll("dialog").forEach((dialog) => dialog.addEventListener("close", () => {
  if (!document.querySelector("dialog[open]")) document.body.classList.remove("modal-open");
}));
document.getElementById("current-year").textContent = String(new Date().getFullYear());

loadStore();
restoreSession();
