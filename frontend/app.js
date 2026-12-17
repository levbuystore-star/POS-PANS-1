(() => {
  "use strict";

  // -------------------- STATE --------------------
  const state = {
    token: localStorage.getItem("pansaar_token") || "",
    serverUrl: (localStorage.getItem("pansaar_server_url") || "").replace(/\/+$/, ""),
    user: null,
    branches: [],
    activeBranchId: null,
    products: [],
    formulas: [],
    customers: [],
    suppliers: [],
    purchases: [],
    sales: [],
    transfers: [],
    expenses: [],
    auditLogs: [],
    staff: [],
    dashboard: null,
    settings: { shop_name: "Main Herbal Store & Apothecary", shop_urdu_name: "", shop_address: "", shop_phone: "", receipt_footer: "Shukriya!", slow_stock_days: 30 },
    lastProdReport: null,
    cart: [],
    posCategory: "All",
    invFilter: "all",
    weightModalProduct: null,
    barcodeModalProduct: null,
    activeReceiptSale: null,
  };

  // -------------------- HELPERS --------------------
  const $ = (id) => document.getElementById(id);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const fmtRs = (n) => `Rs. ${Number(n || 0).toLocaleString("en-PK", { maximumFractionDigits: 2 })}`;
  const fmtQty = (n) => {
    const num = Number(n || 0);
    return Number.isInteger(num) ? String(num) : num.toFixed(3).replace(/\.?0+$/, "");
  };

  function formatWeightDisplay(qty, unit, itemType) {
    const q = Number(qty || 0);
    if (unit === "kg" && q > 0 && q < 1) {
      return `${Math.round(q * 1000)}g`;
    }
    if (unit === "liter" && q > 0 && q < 1) {
      return `${Math.round(q * 1000)}ml`;
    }
    if (itemType === "tola_precious" || unit === "tola") {
      return `${fmtQty(q)} Tola`;
    }
    return `${fmtQty(q)} ${unit || ""}`.trim();
  }

  function normalizePkPhone(phone) {
    let digits = String(phone || "").replace(/\D/g, "");
    if (!digits) return "";
    if (digits.startsWith("03") && digits.length === 11) {
      return "92" + digits.slice(1);
    }
    if (digits.startsWith("0092")) {
      return digits.slice(2);
    }
    if (digits.startsWith("3") && digits.length === 10) {
      return "92" + digits;
    }
    return digits;
  }

  function openWhatsApp(phone, text) {
    const norm = normalizePkPhone(phone);
    const encoded = encodeURIComponent(text);
    const url = norm ? `https://wa.me/${norm}?text=${encoded}` : `https://wa.me/?text=${encoded}`;
    window.open(url, "_blank", "noopener");
  }

  function toast(msg, isError = false) {
    const el = document.createElement("div");
    el.className = `toast${isError ? " error" : ""}`;
    el.textContent = msg;
    $("toast-container").appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  function apiBase() {
    return state.serverUrl || "";
  }

  async function api(path, options = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
    if (state.token) {
      headers["Authorization"] = `Bearer ${state.token}`;
    }
    const res = await fetch(`${apiBase()}${path}`, { ...options, headers });
    if (res.status === 401) {
      handleForceLogout("Session expired. Please sign in again.");
      throw new Error("Unauthorized");
    }
    const ct = res.headers.get("content-type") || "";
    const data = ct.includes("application/json") ? await res.json() : await res.text();
    if (!res.ok) {
      const msg = typeof data === "object" && data.detail ? data.detail : `Request failed (${res.status})`;
      throw new Error(msg);
    }
    return data;
  }

  function openModal(id) {
    $(id).classList.remove("hidden");
  }

  function closeModal(id) {
    $(id).classList.add("hidden");
  }

  function triggerPrint(bodyClass) {
    document.body.classList.remove("print-receipt", "print-barcode", "print-nuskha");
    if (bodyClass) document.body.classList.add(bodyClass);
    setTimeout(() => {
      window.print();
      setTimeout(() => document.body.classList.remove("print-receipt", "print-barcode", "print-nuskha"), 500);
    }, 100);
  }

  // -------------------- CODE39 OFFLINE SVG BARCODE GENERATOR --------------------
  const CODE39_MAP = {
    "0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn",
    "4": "nnnwwnnnw", "5": "wnnwwnnnn", "6": "nnwwwnnnn", "7": "nnnwnnwnw",
    "8": "wnnwnnwnn", "9": "nnwwnnwnn", "A": "wnnnnwnnw", "B": "nnwnnwnnw",
    "C": "wnwnnwnnn", "D": "nnnnwwnnw", "E": "wnnnwwnnn", "F": "nnwnwwnnn",
    "G": "nnnnnwwnw", "H": "wnnnnwwnn", "I": "nnwnnwwnn", "J": "nnnnwwwnn",
    "K": "wnnnnnnww", "L": "nnwnnnnww", "M": "wnwnnnnwn", "N": "nnnnwnnww",
    "O": "wnnnwnnwn", "P": "nnwnwnnwn", "Q": "nnnnnnwww", "R": "wnnnnnwwn",
    "S": "nnwnnnwwn", "T": "nnnnwnwwn", "U": "wwnnnnnnw", "V": "nwwnnnnnw",
    "W": "wwwnnnnnn", "X": "nwnnwnnnw", "Y": "wwnnwnnnn", "Z": "nwwnwnnnn",
    "-": "nwnnnnwnw", ".": "wwnnnnwnn", " ": "nwwnnnwnn", "$": "nwnwnwnnn",
    "/": "nwnwnnnwn", "+": "nwnnnwnwn", "%": "nnnwnwnwn", "*": "nwnnwnwnn",
  };

  function generateCode39SVG(rawText) {
    const clean = String(rawText || "000000")
      .toUpperCase()
      .replace(/[^0-9A-Z\-\.\ \$\/\+%]/g, "");
    const encoded = `*${clean}*`;
    const narrow = 1.6;
    const wide = 4.0;
    const height = 42;
    let x = 6;
    const rects = [];

    for (let i = 0; i < encoded.length; i++) {
      const pattern = CODE39_MAP[encoded[i]] || CODE39_MAP["0"];
      for (let j = 0; j < pattern.length; j++) {
        const w = pattern[j] === "w" ? wide : narrow;
        if (j % 2 === 0) {
          rects.push(`<rect x="${x.toFixed(1)}" y="0" width="${w.toFixed(1)}" height="${height}" fill="#000"/>`);
        }
        x += w;
      }
      x += narrow; // inter-character gap
    }
    const totalW = Math.ceil(x + 6);
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${totalW} ${height}" width="${totalW}" height="${height}">${rects.join("")}</svg>`;
  }

  // -------------------- AUTH & BOOTSTRAP --------------------
  function handleForceLogout(_msg) { return; }
  function _unusedLogoutOld() {
    state.token = "";
    state.user = null;
    localStorage.removeItem("pansaar_token");
    $("app-shell").classList.add("hidden");
    $("login-overlay").classList.remove("hidden");
    if (msg) {
      $("login-error").textContent = msg;
      $("login-error").classList.remove("hidden");
    }
  }

  function applyRolePermissions() { switchTab("pos"); }
  function _unusedPermsOld() {
    const role = state.user?.role || "cashier";
    $("user-badge").textContent = `${state.user.full_name} (${role.toUpperCase()})`;

    document.querySelectorAll("#tab-nav .tab-btn").forEach((btn) => {
      const roles = (btn.dataset.roles || "").split(",");
      btn.classList.toggle("hidden", !roles.includes(role));
    });

    document.querySelectorAll(".admin-only").forEach((el) => {
      el.classList.toggle("hidden", role !== "admin");
    });
    document.querySelectorAll(".mgr-admin-only").forEach((el) => {
      el.classList.toggle("hidden", !["admin", "manager"].includes(role));
    });

    switchTab("pos");
  }

  async function bootstrapApp() {
    try {
      state.user = await api("/api/auth/me");
      $("app-shell").classList.remove("hidden");
      applyRolePermissions();

      state.settings = await api("/api/settings");
      applyStoreSettingsUI();
      state.branches = await api("/api/branches");
      const branchSel = $("active-branch-select");
      branchSel.innerHTML = state.branches
        .map((b) => `<option value="${b.id}">${esc(b.name)}</option>`)
        .join("");
      state.activeBranchId = state.user.branch_id || (state.branches[0] ? state.branches[0].id : null);
      if (state.activeBranchId) branchSel.value = String(state.activeBranchId);

      const savedOwnerWa = localStorage.getItem("pansaar_owner_wa") || "";
      if ($("owner-wa-phone")) $("owner-wa-phone").value = savedOwnerWa;

      await Promise.all([loadProducts(), loadCustomers(), loadNuskhas()]);
      renderPOSCategories();
      renderPOSGrid();
      renderCart();
      $("pos-search-input").focus();
    } catch (err) {
      handleForceLogout(err.message === "Unauthorized" ? "" : err.message);
    }
  }


  function applyStoreSettingsUI() {
    const s = state.settings || {};
    const name = s.shop_name || "Main Herbal Store & Apothecary";
    if ($("topbar-shop-name")) $("topbar-shop-name").textContent = `🏪 ${name}`;
    document.title = `${name} — Nexora POS v3.0`;
    const syncBtn = $("topbar-sync-btn");
    if (syncBtn) {
      syncBtn.textContent = s.sync_email ? `☁️ ${s.sync_email}` : "☁️ Gmail Sync";
    }
    const lastEl = $("ss-last-synced");
    if (lastEl) {
      lastEl.textContent = s.last_synced_at
        ? `Last synced: ${new Date(s.last_synced_at).toLocaleString()}`
        : "Last synced: Never";
    }
  }

  function openStoreSettingsModal() {
    const s = state.settings || {};
    $("ss-shop-name").value = s.shop_name || "";
    $("ss-shop-urdu").value = s.shop_urdu_name || "";
    $("ss-shop-address").value = s.shop_address || "";
    $("ss-shop-phone").value = s.shop_phone || "";
    $("ss-footer").value = s.receipt_footer || "";
    $("ss-slow-days").value = String(s.slow_stock_days || 30);
    if ($("ss-sync-email")) $("ss-sync-email").value = s.sync_email || "";
    if ($("ss-sync-url")) $("ss-sync-url").value = s.sync_cloud_url || "";
    openModal("store-settings-modal");
  }

  // -------------------- DATA LOADERS --------------------
  async function loadProducts() {
    const q = state.activeBranchId ? `?branch_id=${state.activeBranchId}` : "";
    state.products = await api(`/api/products${q}`);
  }

  async function loadNuskhas() {
    state.nuskhas = await api("/api/nuskhas");
  }

  async function loadCustomers() {
    state.customers = await api("/api/customers");
    const sel = $("pos-customer-select");
    const prev = sel.value;
    sel.innerHTML = state.customers
      .map(
        (c) =>
          `<option value="${c.id}">${esc(c.name)}${
            c.khata_balance > 0 ? ` (Credit: ${fmtRs(c.khata_balance)})` : ""
          }</option>`
      )
      .join("");
    if (prev && state.customers.some((c) => String(c.id) === prev)) sel.value = prev;
  }

  async function loadSales() {
    state.sales = await api("/api/sales");
    renderSalesTable();
  }

  async function loadPurchasesAndSuppliers() {
    const [sup, po] = await Promise.all([api("/api/suppliers"), api("/api/purchases")]);
    state.suppliers = sup;
    state.purchases = po;
    renderSuppliersTable();
    renderPurchasesTable();
  }

  async function loadBranchesAndTransfers() {
    const [matrixData, transfers] = await Promise.all([api("/api/branches/stock"), api("/api/transfers")]);
    state.transfers = transfers;
    renderBranchMatrix(matrixData);
    renderTransfersTable();
  }

  async function loadReportsTab() {
    const [dash, exps, logs] = await Promise.all([
      api("/api/dashboard"),
      api("/api/expenses"),
      api("/api/audit-logs"),
    ]);
    state.dashboard = dash;
    state.expenses = exps;
    state.auditLogs = logs;
    renderDashboard();
    renderExpensesTable();
    renderAuditLogs();
    await runProductSalesReport();
  }

  async function loadStaffTab() {
    state.staff = await api("/api/users");
    renderStaffTable();
  }

  // -------------------- TAB NAVIGATION --------------------
  function switchTab(tabName) {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
    document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));

    if (tabName === "pos") {
      loadProducts().then(() => {
        renderPOSCategories();
        renderPOSGrid();
      });
    } else if (tabName === "inventory") {
      loadProducts().then(renderInventoryTable);
    } else if (tabName === "formulas") {
      Promise.all([loadProducts(), loadNuskhas()]).then(renderNuskhaCards);
    } else if (tabName === "purchases") {
      Promise.all([loadProducts(), loadPurchasesAndSuppliers()]);
    } else if (tabName === "branches") {
      loadBranchesAndTransfers();
    } else if (tabName === "customers") {
      loadCustomers().then(renderCustomersTable);
    } else if (tabName === "balances") {
      loadCustomers().then(renderBalancesTable);
    } else if (tabName === "sales") {
      loadSales();
    } else if (tabName === "reports") {
      loadReportsTab();
    } else if (tabName === "staff") {
      loadStaffTab();
    }
  }

  // -------------------- TAB 1: POS BILLING --------------------
  function renderPOSCategories() {
    const cats = ["All", ...new Set(state.products.map((p) => p.category))];
    $("pos-cat-pills").innerHTML = cats
      .map(
        (c) =>
          `<button class="pill${state.posCategory === c ? " active" : ""}" data-pos-cat="${esc(c)}">${esc(c)}</button>`
      )
      .join("");
  }

  function renderPOSGrid() {
    const q = $("pos-search-input").value.trim().toLowerCase();
    const filtered = state.products.filter((p) => {
      if (state.posCategory !== "All" && p.category !== state.posCategory) return false;
      if (!q) return true;
      const hay = `${p.barcode} ${p.sku} ${p.name} ${p.urdu_name} ${p.alias_names} ${p.rack_location} ${p.category}`.toLowerCase();
      return hay.includes(q);
    });

    if (!filtered.length) {
      $("pos-product-grid").innerHTML = `<div class="muted" style="grid-column:1/-1;padding:24px;text-align:center;">No matching herbs or Unani items found.</div>`;
      return;
    }

    $("pos-product-grid").innerHTML = filtered
      .map((p) => {
        const low = p.branch_stock <= p.low_stock_alert;
        const nearExp = p.expiry_status === "expired" || p.expiry_status === "expiring_30";
        const alertClass = low || nearExp ? " alert-red" : "";
        const expTag =
          p.expiry_status === "expired"
            ? `<span class="badge-red">EXPIRED</span>`
            : p.expiry_status === "expiring_30"
            ? `<span class="badge-red">Exp ${p.days_to_expiry}d</span>`
            : "";
        return `
          <div class="prod-card${alertClass}" data-prod-id="${p.id}">
            <div class="prod-card-top">
              <span class="rack-badge">📍 ${esc(p.rack_location || "Main")}</span>
              <span class="type-badge">${esc(p.item_type === "packed_unit" ? "Packed" : p.unit)}</span>
            </div>
            <div class="prod-name">${esc(p.name)}</div>
            <div class="prod-urdu urdu">${esc(p.urdu_name)}</div>
            <div class="prod-price">${fmtRs(p.sale_price)} <small>/${esc(p.unit)}</small></div>
            <div class="prod-meta">
              <span class="${low ? "badge-red" : ""}">Stock: ${fmtQty(p.branch_stock)} ${esc(p.unit)}</span>
              ${expTag}
            </div>
          </div>`;
      })
      .join("");
  }

  function handleProductClick(productId) {
    const prod = state.products.find((p) => p.id === productId);
    if (!prod) return;
    if (prod.branch_stock <= 0) {
      toast(`Out of stock in selected branch for ${prod.name}`, true);
      return;
    }
    if (["loose_weight", "liquid_ml", "tola_precious"].includes(prod.item_type)) {
      openWeightModal(prod);
    } else {
      addToCart(prod, 1, `1 ${prod.unit}`, false);
    }
  }

  // Smart Weight & Amount Modal (Tolai Calculator)
  function openWeightModal(prod) {
    state.weightModalProduct = prod;
    $("wm-title").textContent = `${prod.name} ${prod.urdu_name ? `(${prod.urdu_name})` : ""}`;
    $("wm-subtitle").textContent = `${fmtRs(prod.sale_price)} per ${prod.unit} • Rack: ${prod.rack_location || "N/A"}`;
    $("wm-avail-stock").textContent = `${fmtQty(prod.branch_stock)} ${prod.unit}`;

    let presets = [];
    if (prod.item_type === "tola_precious" || prod.unit === "tola") {
      $("wm-weight-label").textContent = "Enter Weight (in Tola)";
      $("wm-weight-help").textContent = "1 Tola = 11.664g";
      presets = [
        { label: "0.25 Tola", qty: 0.25, disp: "0.25 Tola" },
        { label: "0.5 Tola", qty: 0.5, disp: "0.5 Tola" },
        { label: "1 Tola", qty: 1, disp: "1 Tola" },
        { label: "2 Tola", qty: 2, disp: "2 Tola" },
      ];
    } else if (prod.item_type === "liquid_ml") {
      $("wm-weight-label").textContent = prod.unit === "liter" ? "Enter Volume (in ml)" : "Enter Volume (in ml)";
      $("wm-weight-help").textContent = prod.unit === "liter" ? "1000 ml = 1 Liter" : "Direct ml";
      const factor = prod.unit === "liter" ? 1000 : 1;
      presets = [
        { label: "50 ml", qty: 50 / factor, disp: "50ml" },
        { label: "100 ml", qty: 100 / factor, disp: "100ml" },
        { label: "250 ml", qty: 250 / factor, disp: "250ml" },
        { label: "500 ml", qty: 500 / factor, disp: "500ml" },
        { label: "1000 ml (1L)", qty: 1000 / factor, disp: "1000ml" },
      ];
    } else {
      $("wm-weight-label").textContent = prod.unit === "kg" ? "Enter Weight (in Grams)" : `Enter Weight (${prod.unit})`;
      $("wm-weight-help").textContent = prod.unit === "kg" ? "1000g = 1 KG (250g = 1 Pao)" : "Direct unit";
      const factor = prod.unit === "kg" ? 1000 : 1;
      presets = [
        { label: "10g", qty: 10 / factor, disp: "10g" },
        { label: "25g", qty: 25 / factor, disp: "25g" },
        { label: "50g", qty: 50 / factor, disp: "50g" },
        { label: "100g", qty: 100 / factor, disp: "100g" },
        { label: "250g", qty: 250 / factor, disp: "250g" },
        { label: "500g", qty: 500 / factor, disp: "500g" },
        { label: "1000g (1 KG)", qty: 1000 / factor, disp: "1 KG" },
      ];
    }

    $("wm-presets").innerHTML = presets
      .map(
        (pr) =>
          `<button type="button" class="wm-preset-btn" data-preset-qty="${pr.qty}" data-preset-disp="${esc(pr.disp)}">${esc(pr.label)}</button>`
      )
      .join("");

    $("wm-weight-input").value = "";
    $("wm-rupees-input").value = "";
    $("wm-calc-qty").textContent = "0";
    $("wm-calc-price").textContent = "Rs. 0";
    openModal("weight-modal");
    $("wm-rupees-input").focus();
  }

  function updateWeightModalFromWeight() {
    const prod = state.weightModalProduct;
    if (!prod) return;
    const raw = parseFloat($("wm-weight-input").value);
    if (!raw || raw <= 0) {
      $("wm-calc-qty").textContent = "0";
      $("wm-calc-price").textContent = "Rs. 0";
      return;
    }
    const qtyInUnit = prod.unit === "kg" || prod.unit === "liter" ? raw / 1000 : raw;
    const price = qtyInUnit * prod.sale_price;
    $("wm-rupees-input").value = price.toFixed(0);
    $("wm-calc-qty").textContent = formatWeightDisplay(qtyInUnit, prod.unit, prod.item_type);
    $("wm-calc-price").textContent = fmtRs(price);
  }

  function updateWeightModalFromRupees() {
    const prod = state.weightModalProduct;
    if (!prod || prod.sale_price <= 0) return;
    const rs = parseFloat($("wm-rupees-input").value);
    if (!rs || rs <= 0) {
      $("wm-calc-qty").textContent = "0";
      $("wm-calc-price").textContent = "Rs. 0";
      return;
    }
    const qtyInUnit = rs / prod.sale_price;
    const displayInput = prod.unit === "kg" || prod.unit === "liter" ? qtyInUnit * 1000 : qtyInUnit;
    $("wm-weight-input").value = displayInput.toFixed(prod.unit === "kg" || prod.unit === "liter" ? 1 : 3);
    $("wm-calc-qty").textContent = formatWeightDisplay(qtyInUnit, prod.unit, prod.item_type);
    $("wm-calc-price").textContent = fmtRs(rs);
  }

  function addToCart(prod, qty, unitLabel, isNuskha = false) {
    const q = Math.round(Number(qty) * 10000) / 10000;
    if (q <= 0) return;

    const existing = state.cart.find((c) => c.product_id === prod.id && c.is_nuskha_component === isNuskha);
    const totalInCart = state.cart
      .filter((c) => c.product_id === prod.id)
      .reduce((acc, c) => acc + c.qty, 0);

    if (totalInCart + q > prod.branch_stock + 1e-5) {
      toast(`Only ${fmtQty(prod.branch_stock)} ${prod.unit} available in this branch.`, true);
      return;
    }

    if (existing) {
      existing.qty = Math.round((existing.qty + q) * 10000) / 10000;
      existing.unit_label = formatWeightDisplay(existing.qty, prod.unit, prod.item_type);
    } else {
      state.cart.push({
        product_id: prod.id,
        name: prod.name,
        urdu_name: prod.urdu_name || "",
        unit: prod.unit,
        item_type: prod.item_type,
        qty: q,
        unit_label: unitLabel || formatWeightDisplay(q, prod.unit, prod.item_type),
        unit_price: prod.sale_price,
        tax_rate: prod.tax_rate || 0,
        max_stock: prod.branch_stock,
        is_nuskha_component: isNuskha,
      });
    }
    renderCart();
  }

  function renderCart() {
    const box = $("pos-cart-items");
    if (!state.cart.length) {
      box.innerHTML = `<div class="muted" style="padding:20px;text-align:center;">Cart is empty. Click an herb or scan a barcode.</div>`;
    } else {
      box.innerHTML = state.cart
        .map((c, idx) => {
          const lineTotal = c.qty * c.unit_price * (1 + (c.tax_rate || 0) / 100);
          return `
            <div class="cart-item">
              <div>
                <div class="ci-title">${esc(c.name)} ${c.is_nuskha_component ? '<span class="status-pill pill-gold">Formula</span>' : ""}</div>
                <div class="ci-sub">${esc(c.unit_label)} × ${fmtRs(c.unit_price)}/${esc(c.unit)} = <strong>${fmtRs(lineTotal)}</strong></div>
              </div>
              <div class="ci-actions">
                <input type="number" class="ci-qty" data-cart-idx="${idx}" value="${c.qty}" step="0.01" min="0.001" max="${c.max_stock}" />
                <button class="btn btn-danger btn-xs" data-remove-idx="${idx}">✕</button>
              </div>
            </div>`;
        })
        .join("");
    }
    recalcCartTotals();
  }

  function recalcCartTotals() {
    let subtotal = 0;
    let tax = 0;
    state.cart.forEach((c) => {
      const sub = c.qty * c.unit_price;
      subtotal += sub;
      tax += sub * ((c.tax_rate || 0) / 100);
    });
    const grinding = Math.max(0, parseFloat($("pos-grinding-fee").value) || 0);
    const discount = Math.max(0, parseFloat($("pos-discount").value) || 0);
    const grand = Math.max(0, subtotal + grinding + tax - discount);

    const selCustId = Number($("pos-customer-select").value);
    const selCust = state.customers.find((c) => c.id === selCustId);
    const hasPrev = selCust && selCust.name !== "Walk-in Customer" && Number(selCust.khata_balance || 0) > 0;
    const prevRow = $("pos-prev-bal-row");
    const incPrev = $("pos-include-prev-bal") ? $("pos-include-prev-bal").checked : true;
    const prevBal = hasPrev ? Number(selCust.khata_balance || 0) : 0;

    if (prevRow) {
      prevRow.classList.toggle("hidden", !hasPrev);
      $("pos-prev-bal-amount").textContent = fmtRs(prevBal);
    }

    const totalPayable = grand + (incPrev ? prevBal : 0);

    $("pos-subtotal").textContent = fmtRs(subtotal);
    $("pos-tax").textContent = fmtRs(tax);
    $("pos-grinding-display").textContent = fmtRs(grinding);
    $("pos-grand-total").textContent = fmtRs(grand);
    if ($("pos-total-payable")) $("pos-total-payable").textContent = fmtRs(totalPayable);

    const paidRaw = $("pos-paid-amount").value;
    const method = $("pos-payment-method").value;
    const paid = paidRaw === "" ? (method.startsWith("Credit") ? 0 : totalPayable) : Math.max(0, parseFloat(paidRaw) || 0);
    const balanceDue = Math.max(0, totalPayable - paid);
    const change = Math.max(0, paid - totalPayable);

    if ($("pos-balance-due")) $("pos-balance-due").textContent = fmtRs(balanceDue);
    $("pos-change-amount").textContent = fmtRs(change);
    return { subtotal, tax, grinding, discount, grand, prevBal: incPrev ? prevBal : 0, totalPayable, paid, balanceDue };
  }

  async function completeCheckout() {
    if (!state.cart.length) {
      toast("Cart is empty!", true);
      return;
    }
    const { grinding, discount, grand } = recalcCartTotals();
    const method = $("pos-payment-method").value;
    const paidRaw = $("pos-paid-amount").value;
    const { totalPayable } = recalcCartTotals();
    const paid = paidRaw === "" ? (method.startsWith("Credit") ? 0 : totalPayable) : parseFloat(paidRaw) || 0;

    try {
      const sale = await api("/api/sales", {
        method: "POST",
        body: JSON.stringify({
          branch_id: Number(state.activeBranchId),
          customer_id: Number($("pos-customer-select").value) || null,
          grinding_mixing_fee: grinding,
          discount,
          payment_method: method,
          paid_amount: paid,
          include_previous_balance: $("pos-include-prev-bal") ? $("pos-include-prev-bal").checked : true,
          note: $("pos-note").value.trim(),
          items: state.cart.map((c) => ({
            product_id: c.product_id,
            qty: c.qty,
            unit_label: c.unit_label,
            unit_price: c.unit_price,
            is_nuskha_component: c.is_nuskha_component,
          })),
        }),
      });
      state.cart = [];
      $("pos-grinding-fee").value = "0";
      $("pos-discount").value = "0";
      $("pos-paid-amount").value = "";
      $("pos-note").value = "";
      renderCart();
      await Promise.all([loadProducts(), loadCustomers()]);
      renderPOSGrid();
      toast(`Bill ${sale.invoice_no} completed!`);
      openReceiptModal(sale);
    } catch (err) {
      toast(err.message, true);
    }
  }

  // -------------------- 80MM THERMAL RECEIPT & WHATSAPP BILL --------------------
  function openReceiptModal(sale) {
    state.activeReceiptSale = sale;
    const dt = sale.created_at ? new Date(sale.created_at).toLocaleString() : "";
    const rows = sale.items
      .map(
        (it) => `
        <tr>
          <td>
            <strong>${esc(it.product_name)}</strong>
            ${it.urdu_name ? `<div class="urdu" style="font-size:12px;">${esc(it.urdu_name)}</div>` : ""}
            <small>${esc(it.unit_label)} @ ${fmtRs(it.unit_price)}</small>
          </td>
          <td class="r-num">${fmtRs(it.line_total)}</td>
        </tr>`
      )
      .join("");

    $("receipt-print-area").innerHTML = `
      <h4>${esc(state.settings.shop_name || sale.branch_name || "Nexora POS")}</h4>
      ${state.settings.shop_urdu_name ? `<div class="rc-center urdu" style="font-size:13px;">${esc(state.settings.shop_urdu_name)}</div>` : ""}
      <div class="rc-center">${esc(state.settings.shop_address || sale.branch_address || "")}</div>
      <div class="rc-center">${esc(state.settings.shop_phone || sale.branch_phone || "")}</div>
      <hr />
      <div><strong>Inv:</strong> ${esc(sale.invoice_no)}</div>
      <div><strong>Date:</strong> ${esc(dt)}</div>
      <div><strong>Cashier:</strong> ${esc(sale.cashier_name)}</div>
      <div><strong>Customer:</strong> ${esc(sale.customer_name)}</div>
      <hr />
      <table><tbody>${rows}</tbody></table>
      <hr />
      <table>
        <tr><td>Subtotal</td><td class="r-num">${fmtRs(sale.subtotal)}</td></tr>
        ${sale.grinding_mixing_fee > 0 ? `<tr><td>Grinding / Mixing</td><td class="r-num">${fmtRs(sale.grinding_mixing_fee)}</td></tr>` : ""}
        ${sale.tax_total > 0 ? `<tr><td>Tax</td><td class="r-num">${fmtRs(sale.tax_total)}</td></tr>` : ""}
        ${sale.discount > 0 ? `<tr><td>Discount</td><td class="r-num">-${fmtRs(sale.discount)}</td></tr>` : ""}
        <tr><td><strong>CURRENT BILL</strong></td><td class="r-num"><strong>${fmtRs(sale.grand_total)}</strong></td></tr>
        ${sale.previous_balance > 0 ? `<tr><td>Previous Balance Due</td><td class="r-num">${fmtRs(sale.previous_balance)}</td></tr>` : ""}
        ${sale.previous_balance > 0 ? `<tr><td><strong>TOTAL PAYABLE</strong></td><td class="r-num"><strong>${fmtRs(sale.grand_total + sale.previous_balance)}</strong></td></tr>` : ""}
        <tr><td>Paid (${esc(sale.payment_method)})</td><td class="r-num">${fmtRs(sale.paid_amount)}</td></tr>
        ${sale.balance_due > 0 ? `<tr><td><strong>BALANCE DUE</strong></td><td class="r-num"><strong>${fmtRs(sale.balance_due)}</strong></td></tr>` : ""}
        ${sale.change_amount > 0 ? `<tr><td>Change Return</td><td class="r-num">${fmtRs(sale.change_amount)}</td></tr>` : ""}
      </table>
      ${sale.note ? `<hr /><div><strong>Dosage / Note:</strong> ${esc(sale.note)}</div>` : ""}
      <hr />
      <div class="rc-center">${esc(state.settings.receipt_footer || "Shukriya!")}<br/>Powered by Nexora POS v2.6</div>
    `;
    openModal("receipt-modal");
  }

  function shareReceiptWhatsApp(downloadOnly = false) {
    const s = state.activeReceiptSale;
    if (!s) return;
    const canvas = buildReceiptCanvas(s);
    shareCanvasAsWhatsAppImage(canvas, `${s.invoice_no}.png`, downloadOnly === true);
    return;
  }
  function _unusedWaText() {
    const lines = [
      `🏪 *${state.settings.shop_name || s.branch_name || "Nexora POS"}*`,
      `Invoice: *${s.invoice_no}*`,
      `Customer: ${s.customer_name}`,
      `Date: ${s.created_at ? new Date(s.created_at).toLocaleString() : ""}`,
      `--------------------`,
      ...s.items.map(
        (it) => `• ${it.product_name}${it.urdu_name ? ` (${it.urdu_name})` : ""} — ${it.unit_label} = ${fmtRs(it.line_total)}`
      ),
      `--------------------`,
    ];
    if (s.grinding_mixing_fee > 0) lines.push(`Grinding/Mixing Fee: ${fmtRs(s.grinding_mixing_fee)}`);
    if (s.discount > 0) lines.push(`Discount: -${fmtRs(s.discount)}`);
    lines.push(`*Grand Total: ${fmtRs(s.grand_total)}*`);
    lines.push(`Payment: ${s.payment_method} (Paid: ${fmtRs(s.paid_amount)})`);
    if (s.note) lines.push(`Dosage/Note: ${s.note}`);
    lines.push(`Thank you for your business! 🌿`);
    openWhatsApp(s.customer_phone || "", lines.join("\n"));
  }

  // -------------------- NUSKHA POS SELECTOR & CUSTOM MIX --------------------
  function openNuskhaPosModal() {
    const sel = $("npos-select");
    sel.innerHTML = state.nuskhas
      .map((n) => `<option value="${n.id}">${esc(n.code)} — ${esc(n.name)} (${esc(n.urdu_name)})</option>`)
      .join("");
    $("npos-multiplier").value = "1";
    updateNuskhaPosPreview();

    $("custom-mix-rows").innerHTML = "";
    addCustomMixRow();
    openModal("nuskha-pos-modal");
  }

  function updateNuskhaPosPreview() {
    const nid = Number($("npos-select").value);
    const mult = Math.max(0.5, parseFloat($("npos-multiplier").value) || 1);
    const formula = state.nuskhas.find((n) => n.id === nid);
    if (!formula) {
      $("npos-preview").innerHTML = `<div class="muted">No saved Formula templates available.</div>`;
      return;
    }
    $("npos-mixing-fee").value = String(Math.round(formula.default_mixing_fee * mult));
    const itemsHtml = formula.items
      .map((it) => {
        const scaledQty = Math.round(it.qty_in_product_unit * mult * 10000) / 10000;
        return `<div>• ${esc(it.product_name)}: <strong>${formatWeightDisplay(scaledQty, it.unit, it.item_type)}</strong> (${fmtRs(scaledQty * it.unit_sale_price)})</div>`;
      })
      .join("");
    $("npos-preview").innerHTML = `
      <div><strong>${esc(formula.name)}</strong> <span class="urdu">${esc(formula.urdu_name)}</span> (${esc(formula.category)})</div>
      <div style="margin:6px 0;">${itemsHtml}</div>
      <div class="muted">Dosage: ${esc(formula.instructions || "Use as directed")}</div>
    `;
  }

  function loadSavedNuskhaToCart() {
    const nid = Number($("npos-select").value);
    const mult = Math.max(0.5, parseFloat($("npos-multiplier").value) || 1);
    const fee = Math.max(0, parseFloat($("npos-mixing-fee").value) || 0);
    const formula = state.nuskhas.find((n) => n.id === nid);
    if (!formula) return;

    let addedCount = 0;
    formula.items.forEach((it) => {
      const prod = state.products.find((p) => p.id === it.product_id);
      if (!prod) return;
      const qty = Math.round(it.qty_in_product_unit * mult * 10000) / 10000;
      addToCart(prod, qty, formatWeightDisplay(qty, prod.unit, prod.item_type), true);
      addedCount++;
    });

    const curFee = parseFloat($("pos-grinding-fee").value) || 0;
    $("pos-grinding-fee").value = String(curFee + fee);
    if (formula.instructions && !$("pos-note").value.trim()) {
      $("pos-note").value = `${formula.name}: ${formula.instructions}`;
    }
    recalcCartTotals();
    closeModal("nuskha-pos-modal");
    toast(`Loaded Formula '${formula.name}' (${addedCount} herbs) into bill!`);
  }

  function addCustomMixRow() {
    const row = document.createElement("div");
    row.className = "dyn-row";
    const opts = state.products
      .map((p) => `<option value="${p.id}">${esc(p.name)} (${esc(p.unit)} - ${fmtRs(p.sale_price)})</option>`)
      .join("");
    row.innerHTML = `
      <select class="cm-prod">${opts}</select>
      <input type="number" class="cm-qty" step="0.001" min="0.001" placeholder="Qty (e.g. 0.05 kg)" />
      <input type="text" class="cm-label" placeholder="Label (50g)" />
      <button type="button" class="btn btn-danger btn-xs cm-del">✕</button>
    `;
    row.querySelector(".cm-del").addEventListener("click", () => row.remove());
    $("custom-mix-rows").appendChild(row);
  }

  function loadCustomMixToCart() {
    const rows = document.querySelectorAll("#custom-mix-rows .dyn-row");
    let count = 0;
    rows.forEach((r) => {
      const pid = Number(r.querySelector(".cm-prod").value);
      const qty = parseFloat(r.querySelector(".cm-qty").value);
      const lbl = r.querySelector(".cm-label").value.trim();
      const prod = state.products.find((p) => p.id === pid);
      if (prod && qty > 0) {
        addToCart(prod, qty, lbl || formatWeightDisplay(qty, prod.unit, prod.item_type), true);
        count++;
      }
    });
    const fee = Math.max(0, parseFloat($("npos-mixing-fee").value) || 0);
    if (fee > 0) {
      $("pos-grinding-fee").value = String((parseFloat($("pos-grinding-fee").value) || 0) + fee);
      recalcCartTotals();
    }
    if (count > 0) {
      closeModal("nuskha-pos-modal");
      toast(`Added ${count} custom mix herbs to bill.`);
    } else {
      toast("Enter at least one valid herb quantity.", true);
    }
  }

  // -------------------- TAB 2: INVENTORY & BARCODE STICKERS --------------------
  function renderInventoryTable() {
    const q = $("inv-search-input").value.trim().toLowerCase();
    const list = state.products.filter((p) => {
      if (state.invFilter === "low_stock" && !p.is_low_stock) return false;
      if (state.invFilter === "slow_stock" && !p.is_slow_stock) return false;
      if (state.invFilter === "expiring_30" && p.expiry_status !== "expiring_30") return false;
      if (state.invFilter === "expired" && p.expiry_status !== "expired") return false;
      if (state.invFilter === "loose" && p.item_type === "packed_unit") return false;
      if (state.invFilter === "packed" && p.item_type !== "packed_unit") return false;
      if (!q) return true;
      const hay = `${p.sku} ${p.barcode} ${p.name} ${p.urdu_name} ${p.category} ${p.brand_or_origin} ${p.rack_location}`.toLowerCase();
      return hay.includes(q);
    });

    $("inventory-tbody").innerHTML = list
      .map((p) => {
        const expBadge =
          p.expiry_status === "expired"
            ? `<span class="status-pill pill-red">EXPIRED (${esc(p.expiry_date)})</span>`
            : p.expiry_status === "expiring_30"
            ? `<span class="status-pill pill-gold">Exp ${p.days_to_expiry}d (${esc(p.expiry_date)})</span>`
            : `<span class="muted">${esc(p.expiry_date || "—")}</span>`;
        return `
          <tr>
            <td><strong>${esc(p.sku)}</strong><br/><small class="muted">${esc(p.barcode)}</small></td>
            <td><strong>${esc(p.name)}</strong><br/><span class="urdu" style="color:#a7f3d0;">${esc(p.urdu_name)}</span></td>
            <td>${esc(p.category)}<br/><small class="muted">${esc(p.item_type)} (${esc(p.unit)})</small></td>
            <td><span class="rack-badge">${esc(p.rack_location || "—")}</span><br/><small class="muted">${esc(p.brand_or_origin)}</small></td>
            <td><small>${esc(p.batch_no || "—")}</small><br/>${expBadge}</td>
            <td class="num">${p.cost_price !== null ? fmtRs(p.cost_price) : "—"}</td>
            <td class="num"><strong>${fmtRs(p.sale_price)}</strong>/${esc(p.unit)}</td>
            <td class="num ${p.is_low_stock ? "badge-red" : ""}">${fmtQty(p.stock_qty)} ${esc(p.unit)}${p.is_slow_stock ? `<br/><span class="status-pill pill-gold">Slow (${p.days_since_last_sale !== null ? p.days_since_last_sale + "d" : "Never"})</span>` : ""}</td>
            <td>
              <div class="btn-group">
                <button class="btn btn-secondary btn-xs" data-bc-id="${p.id}">🏷️ Barcode</button>
                <button class="btn btn-secondary btn-xs" data-edit-prod="${p.id}">Edit</button>
                <button class="btn btn-danger btn-xs" data-del-prod="${p.id}">Archive</button>
              </div>
            </td>
          </tr>`;
      })
      .join("");
  }

  function openProductModal(prod = null) {
    $("pm-title").textContent = prod ? `Edit: ${prod.name}` : "Add Herb / Product";
    $("pm-id").value = prod ? prod.id : "";
    $("pm-sku").value = prod ? prod.sku : `PNS-${Math.floor(1000 + Math.random() * 9000)}`;
    $("pm-barcode").value = prod ? prod.barcode : `8961${Math.floor(10000000 + Math.random() * 89999999)}`;
    $("pm-rack").value = prod ? prod.rack_location : "";
    $("pm-name").value = prod ? prod.name : "";
    $("pm-urdu").value = prod ? prod.urdu_name : "";
    $("pm-alias").value = prod ? prod.alias_names : "";
    $("pm-category").value = prod ? prod.category : "Jari Booti (Herbs)";
    $("pm-item-type").value = prod ? prod.item_type : "loose_weight";
    $("pm-unit").value = prod ? prod.unit : "kg";
    $("pm-brand").value = prod ? prod.brand_or_origin : "";
    $("pm-batch").value = prod ? prod.batch_no : "";
    $("pm-expiry").value = prod ? prod.expiry_date : "";
    $("pm-cost").value = prod && prod.cost_price !== null ? prod.cost_price : 0;
    $("pm-sale").value = prod ? prod.sale_price : 0;
    $("pm-tax").value = prod ? prod.tax_rate : 0;
    $("pm-stock").value = prod ? prod.stock_qty : 0;
    $("pm-alert").value = prod ? prod.low_stock_alert : 1;
    openModal("product-modal");
  }

  function openBarcodeModal(prodId) {
    const prod = state.products.find((p) => p.id === prodId);
    if (!prod) return;
    state.barcodeModalProduct = prod;
    $("bc-store-name").value = state.settings.shop_name || "Nexora POS";
    $("bc-copies").value = "6";
    renderBarcodeStickers();
    openModal("barcode-modal");
  }

  function renderBarcodeStickers() {
    const p = state.barcodeModalProduct;
    if (!p) return;
    const copies = Math.min(60, Math.max(1, parseInt($("bc-copies").value, 10) || 1));
    const storeName = $("bc-store-name").value.trim() || "PansaarPOS Dawakhana";
    const svg = generateCode39SVG(p.barcode);
    const sticker = `
      <div class="barcode-sticker">
        <div class="bs-store">${esc(storeName)}</div>
        <div class="bs-name">${esc(p.name)}</div>
        ${p.urdu_name ? `<div class="bs-urdu urdu">${esc(p.urdu_name)}</div>` : ""}
        <div class="bs-meta">Rack: ${esc(p.rack_location || "N/A")} ${p.expiry_date ? `| Exp: ${esc(p.expiry_date)}` : ""}</div>
        ${svg}
        <div class="bs-code">${esc(p.barcode)}</div>
        <div class="bs-price">${fmtRs(p.sale_price)} / ${esc(p.unit)}</div>
      </div>`;
    $("barcode-print-area").innerHTML = Array(copies).fill(sticker).join("");
  }

  // -------------------- TAB 3: NUSKHA FORMULAS --------------------
  function renderNuskhaCards() {
    if (!state.nuskhas.length) {
      $("nuskha-cards-grid").innerHTML = `<div class="muted">No Formula formulas saved yet.</div>`;
      return;
    }
    $("nuskha-cards-grid").innerHTML = state.nuskhas
      .map((n) => {
        const ings = n.items
          .map(
            (it) =>
              `<li><span>${esc(it.product_name)}</span><strong>${esc(it.display_weight_label)} (${fmtRs(it.line_sale)})</strong></li>`
          )
          .join("");
        return `
          <div class="nuskha-card">
            <div class="nuskha-card-head">
              <div>
                <span class="status-pill pill-gold">${esc(n.code)} • ${esc(n.category)}</span>
                <h3 style="margin-top:4px;">${esc(n.name)}</h3>
                <div class="urdu" style="color:#a7f3d0;font-size:15px;">${esc(n.urdu_name)}</div>
              </div>
              <div class="btn-group">
                <button class="btn btn-secondary btn-xs" data-edit-nuskha="${n.id}">Edit</button>
                <button class="btn btn-danger btn-xs" data-del-nuskha="${n.id}">✕</button>
              </div>
            </div>
            <ul class="nuskha-ing-list">${ings}</ul>
            <div class="muted"><strong>Dosage:</strong> ${esc(n.instructions || "—")}</div>
            <div class="nuskha-pricing">
              <span>Mixing Fee: <strong>${fmtRs(n.default_mixing_fee)}</strong></span>
              <span>Suggested Retail: <strong style="color:var(--gold);">${fmtRs(n.suggested_retail_price)}</strong></span>
              ${n.total_cost !== null ? `<span>Cost: <strong>${fmtRs(n.total_cost)}</strong> | Profit: <strong style="color:var(--primary);">${fmtRs(n.estimated_profit)}</strong></span>` : ""}
            </div>
            <div class="btn-group">
              <button class="btn btn-primary btn-sm" data-load-nuskha-pos="${n.id}">⚖️ Load into POS</button>
              <button class="btn btn-secondary btn-sm" data-print-nuskha="${n.id}">🏷️ Print Jar Label</button>
            </div>
          </div>`;
      })
      .join("");
  }

  function addNuskhaFormItemRow(item = null) {
    const row = document.createElement("div");
    row.className = "dyn-row";
    const opts = state.products
      .map(
        (p) =>
          `<option value="${p.id}"${item && item.product_id === p.id ? " selected" : ""}>${esc(p.name)} (${esc(p.unit)})</option>`
      )
      .join("");
    row.innerHTML = `
      <select class="nf-item-prod">${opts}</select>
      <input type="number" class="nf-item-qty" step="0.001" min="0.001" value="${item ? item.qty_in_product_unit : ""}" placeholder="Qty (e.g. 0.1)" required />
      <input type="text" class="nf-item-lbl" value="${esc(item ? item.display_weight_label : "")}" placeholder="Display (100g)" />
      <button type="button" class="btn btn-danger btn-xs nf-item-del">✕</button>
    `;
    row.querySelector(".nf-item-del").addEventListener("click", () => row.remove());
    $("nf-items-container").appendChild(row);
  }

  function openNuskhaFormModal(formula = null) {
    $("nfm-title").textContent = formula ? `Edit Formula: ${formula.name}` : "New Formula Formula";
    $("nf-id").value = formula ? formula.id : "";
    $("nf-code").value = formula ? formula.code : `NSK-${Math.floor(100 + Math.random() * 900)}`;
    $("nf-name").value = formula ? formula.name : "";
    $("nf-urdu").value = formula ? formula.urdu_name : "";
    $("nf-category").value = formula ? formula.category : "Safuf";
    $("nf-fee").value = formula ? formula.default_mixing_fee : 100;
    $("nf-instructions").value = formula ? formula.instructions : "";
    $("nf-items-container").innerHTML = "";
    if (formula && formula.items.length) {
      formula.items.forEach((it) => addNuskhaFormItemRow(it));
    } else {
      addNuskhaFormItemRow();
    }
    openModal("nuskha-form-modal");
  }

  function openNuskhaLabelModal(formulaId) {
    const n = state.nuskhas.find((x) => x.id === formulaId);
    if (!n) return;
    const activeBr = state.branches.find((b) => b.id === Number(state.activeBranchId));
    $("nuskha-label-print-area").innerHTML = `
      <div style="text-align:center;font-weight:800;font-size:13px;color:#0f5132;">🌿 ${esc(activeBr ? activeBr.name : "PansaarPOS Dawakhana")}</div>
      <div style="text-align:center;font-weight:700;font-size:15px;margin-top:4px;">${esc(n.name)}</div>
      <div class="urdu" style="text-align:center;font-size:16px;">${esc(n.urdu_name)}</div>
      <hr style="margin:6px 0;border:none;border-top:1px dashed #333;" />
      <div><strong>Ingredients:</strong></div>
      <ul style="padding-left:16px;margin:4px 0;">
        ${n.items.map((it) => `<li>${esc(it.product_name)} — <strong>${esc(it.display_weight_label)}</strong></li>`).join("")}
      </ul>
      <hr style="margin:6px 0;border:none;border-top:1px dashed #333;" />
      <div><strong>Dosage & Usage Instructions:</strong><br/>${esc(n.instructions || "Use as directed by your practitioner.")}</div>
      <div style="margin-top:6px;font-size:10px;text-align:center;color:#444;">Prepared Fresh: ${new Date().toLocaleDateString()} | Code: ${esc(n.code)}</div>
    `;
    openModal("nuskha-label-modal");
  }

  // -------------------- TAB 4: PURCHASES & SUPPLIERS --------------------
  function renderSuppliersTable() {
    $("suppliers-tbody").innerHTML = state.suppliers
      .map(
        (s) => `
        <tr>
          <td><strong>${esc(s.name)}</strong><br/><small class="muted">${esc(s.company)}</small></td>
          <td>${esc(s.phone || "—")}</td>
          <td>${esc(s.specialty || "—")}</td>
          <td class="num ${s.payable_balance > 0 ? "badge-warn" : ""}"><strong>${fmtRs(s.payable_balance)}</strong></td>
          <td><button class="btn btn-gold btn-xs" data-pay-sup="${s.id}">Pay Supplier</button></td>
        </tr>`
      )
      .join("");
  }

  function renderPurchasesTable() {
    $("purchases-tbody").innerHTML = state.purchases
      .map(
        (po) => `
        <tr>
          <td><strong>${esc(po.po_no)}</strong><br/><small class="muted">${po.created_at ? new Date(po.created_at).toLocaleDateString() : ""}</small></td>
          <td>${esc(po.supplier_name)}</td>
          <td>${esc(po.branch_name)}</td>
          <td>${po.items.map((i) => `${esc(i.product_name)} (${fmtQty(i.qty)} ${esc(i.unit)})`).join(", ")}</td>
          <td class="num">${fmtRs(po.total_amount)}</td>
          <td class="num">${fmtRs(po.paid_amount)}</td>
          <td class="num ${po.due_amount > 0 ? "badge-warn" : ""}">${fmtRs(po.due_amount)}</td>
        </tr>`
      )
      .join("");
  }

  function addPoItemRow() {
    const row = document.createElement("div");
    row.className = "po-dyn-row";
    const opts = state.products
      .map((p) => `<option value="${p.id}" data-cost="${p.cost_price || 0}">${esc(p.name)} (${esc(p.unit)})</option>`)
      .join("");
    row.innerHTML = `
      <select class="po-prod">${opts}</select>
      <input type="number" class="po-qty" step="0.001" min="0.001" placeholder="Qty" required />
      <input type="number" class="po-cost" step="0.01" min="0" placeholder="Unit Cost" required />
      <input type="text" class="po-batch" placeholder="Batch No" />
      <input type="date" class="po-expiry" />
      <button type="button" class="btn btn-danger btn-xs po-del">✕</button>
    `;
    const sel = row.querySelector(".po-prod");
    const costInp = row.querySelector(".po-cost");
    costInp.value = sel.selectedOptions[0]?.dataset.cost || "0";
    sel.addEventListener("change", () => {
      costInp.value = sel.selectedOptions[0]?.dataset.cost || "0";
    });
    row.querySelector(".po-del").addEventListener("click", () => row.remove());
    $("po-items-container").appendChild(row);
  }

  function openPoModal() {
    $("po-supplier").innerHTML = state.suppliers
      .map((s) => `<option value="${s.id}">${esc(s.name)} — ${esc(s.company)}</option>`)
      .join("");
    $("po-branch").innerHTML = state.branches
      .map((b) => `<option value="${b.id}">${esc(b.name)}</option>`)
      .join("");
    $("po-paid").value = "0";
    $("po-note").value = "";
    $("po-items-container").innerHTML = "";
    addPoItemRow();
    openModal("po-modal");
  }

  // -------------------- TAB 5: BRANCHES & TRANSFERS --------------------
  function renderBranchMatrix(data) {
    const branches = data.branches || [];
    $("branch-matrix-thead").innerHTML = `
      <tr>
        <th>Product &amp; Rack</th>
        ${branches.map((b) => `<th class="num">${esc(b.name)}</th>`).join("")}
        <th class="num">Total Stock</th>
      </tr>`;

    $("branch-matrix-tbody").innerHTML = (data.matrix || [])
      .map(
        (r) => `
        <tr>
          <td><strong>${esc(r.name)}</strong> <span class="urdu">${esc(r.urdu_name)}</span><br/><small class="muted">${esc(r.rack_location)} • ${esc(r.unit)}</small></td>
          ${branches.map((b) => `<td class="num">${fmtQty(r.branch_stocks[String(b.id)] || 0)} ${esc(r.unit)}</td>`).join("")}
          <td class="num"><strong>${fmtQty(r.total_stock)} ${esc(r.unit)}</strong></td>
        </tr>`
      )
      .join("");
  }

  function renderTransfersTable() {
    $("transfers-tbody").innerHTML = state.transfers
      .map(
        (t) => `
        <tr>
          <td><strong>${esc(t.transfer_no)}</strong></td>
          <td>${t.created_at ? new Date(t.created_at).toLocaleString() : ""}</td>
          <td>${esc(t.product_name)}</td>
          <td>${esc(t.from_branch_name)} → <strong>${esc(t.to_branch_name)}</strong></td>
          <td class="num"><strong>${fmtQty(t.qty)} ${esc(t.unit)}</strong></td>
          <td>${esc(t.transferred_by)}</td>
          <td>${esc(t.note)}</td>
        </tr>`
      )
      .join("");
  }

  function openTransferModal() {
    const bOpts = state.branches.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("");
    $("tr-from").innerHTML = bOpts;
    $("tr-to").innerHTML = bOpts;
    if (state.branches.length > 1) {
      $("tr-from").value = String(state.branches[1].id);
      $("tr-to").value = String(state.branches[0].id);
    }
    $("tr-product").innerHTML = state.products
      .map((p) => `<option value="${p.id}">${esc(p.name)} (${esc(p.unit)})</option>`)
      .join("");
    $("tr-qty").value = "";
    $("tr-note").value = "";
    openModal("transfer-modal");
  }

  // -------------------- TAB 6: CUSTOMERS & KHATA --------------------
  function renderCustomersTable() {
    const canManage = state.user && ["admin", "manager"].includes(state.user.role);
    $("customers-tbody").innerHTML = state.customers
      .map((c) => {
        const typeClass =
          c.customer_type === "Hakeem_Wholesale" ? "pill-gold" : c.customer_type === "Regular" ? "pill-blue" : "pill-green";
        return `
          <tr>
            <td><strong>${esc(c.name)}</strong></td>
            <td><span class="status-pill ${typeClass}">${esc(c.customer_type)}</span></td>
            <td>${esc(c.phone || "—")}</td>
            <td>${esc(c.address || "—")}</td>
            <td class="num">${fmtRs(c.credit_limit)}</td>
            <td class="num ${c.khata_balance > 0 ? "badge-red" : ""}"><strong>${fmtRs(c.khata_balance)}</strong></td>
            <td>
              <div class="btn-group">
                ${canManage && c.khata_balance > 0 ? `<button class="btn btn-primary btn-xs" data-recv-cust="${c.id}">Receive Payment</button>` : ""}
                ${c.khata_balance > 0 ? `<button class="btn btn-success btn-xs" data-wa-khata="${c.id}">📲 WA Reminder</button>` : ""}
              </div>
            </td>
          </tr>`;
      })
      .join("");
  }


  // -------------------- CANVAS PNG IMAGE GENERATOR FOR WHATSAPP --------------------
  function buildReportCanvas(title, subtitle, lines, footer) {
    const width = 760;
    const pad = 34;
    const lineH = 30;
    const height = Math.max(360, 175 + lines.length * lineH + 75);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");

    // Dark emerald branded card background
    const bgGrad = ctx.createLinearGradient(0, 0, width, height);
    bgGrad.addColorStop(0, "#0b1713");
    bgGrad.addColorStop(1, "#0f241d");
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, width, height);

    // Outer border
    ctx.strokeStyle = "#10b981";
    ctx.lineWidth = 4;
    ctx.strokeRect(12, 12, width - 24, height - 24);

    // Header bar
    ctx.fillStyle = "#10b981";
    ctx.fillRect(28, 28, width - 56, 86);
    ctx.fillStyle = "#041c13";
    ctx.font = "bold 28px Segoe UI, Arial, sans-serif";
    ctx.fillText(title, pad + 14, 68);
    ctx.font = "16px Segoe UI, Arial, sans-serif";
    ctx.fillText(subtitle, pad + 14, 96);

    // Lines
    let y = 152;
    lines.forEach((ln) => {
      if (ln.type === "divider") {
        ctx.strokeStyle = "rgba(167, 243, 208, 0.25)";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(pad, y - 10);
        ctx.lineTo(width - pad, y - 10);
        ctx.stroke();
        y += 12;
        return;
      }
      ctx.font = ln.bold ? "bold 20px Segoe UI, Arial, sans-serif" : "18px Segoe UI, Arial, sans-serif";
      ctx.fillStyle = ln.color || (ln.bold ? "#ffffff" : "#d1fae5");
      ctx.fillText(String(ln.left || ""), pad, y);
      if (ln.right !== undefined && ln.right !== "") {
        ctx.textAlign = "right";
        ctx.fillStyle = ln.rightColor || ln.color || (ln.bold ? "#fcd34d" : "#a7f3d0");
        ctx.fillText(String(ln.right), width - pad, y);
        ctx.textAlign = "left";
      }
      y += lineH;
    });

    // Footer
    ctx.fillStyle = "#8fa99e";
    ctx.font = "14px Segoe UI, Arial, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(footer || "Powered by Nexora POS v3.0", width / 2, height - 30);
    ctx.textAlign = "left";
    return canvas;
  }

  async function shareCanvasAsWhatsAppImage(canvas, filename, downloadOnly = false) {
    return new Promise((resolve) => {
      canvas.toBlob(async (blob) => {
        if (!blob) return resolve();
        const file = new File([blob], filename, { type: "image/png" });

        if (!downloadOnly && navigator.canShare && navigator.canShare({ files: [file] })) {
          try {
            await navigator.share({
              files: [file],
              title: filename.replace(/\.png$/i, ""),
            });
            toast("Image shared! Choose WhatsApp from the share menu.");
            return resolve();
          } catch (_) {
            // Fall through to download
          }
        }

        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);

        toast(
          downloadOnly
            ? `Saved image: ${filename}`
            : `Image downloaded (${filename}). Attach it directly in WhatsApp!`
        );
        resolve();
      }, "image/png");
    });
  }

  function buildReceiptCanvas(sale) {
    const shop = state.settings.shop_name || sale.branch_name || "Nexora POS";
    const lines = [
      { left: `Invoice: ${sale.invoice_no}`, right: new Date(sale.created_at || Date.now()).toLocaleDateString(), bold: true },
      { left: `Customer: ${sale.customer_name || "Walk-in"}`, right: sale.payment_method },
      { type: "divider" },
    ];
    (sale.items || []).forEach((it) => {
      lines.push({ left: `${it.product_name} (${it.unit_label})`, right: fmtRs(it.line_total) });
    });
    lines.push({ type: "divider" });
    lines.push({ left: "Subtotal", right: fmtRs(sale.subtotal) });
    if (sale.grinding_mixing_fee > 0) lines.push({ left: "Grinding / Mixing Fee", right: fmtRs(sale.grinding_mixing_fee) });
    if (sale.discount > 0) lines.push({ left: "Discount", right: `-${fmtRs(sale.discount)}` });
    lines.push({ left: "Current Bill", right: fmtRs(sale.grand_total), bold: true });
    if (sale.previous_balance > 0) {
      lines.push({ left: "Previous Balance Due", right: fmtRs(sale.previous_balance), color: "#fcd34d" });
      lines.push({ left: "Total Payable", right: fmtRs(sale.grand_total + sale.previous_balance), bold: true });
    }
    lines.push({ left: "Paid Amount", right: fmtRs(sale.paid_amount), color: "#4ade80", bold: true });
    if (sale.balance_due > 0) {
      lines.push({ left: "BALANCE DUE (Remaining)", right: fmtRs(sale.balance_due), color: "#f87171", rightColor: "#f87171", bold: true });
    }
    if (sale.change_amount > 0) {
      lines.push({ left: "Change Return", right: fmtRs(sale.change_amount) });
    }
    return buildReportCanvas(
      shop,
      `${state.settings.shop_address || ""}  ${state.settings.shop_phone ? "• " + state.settings.shop_phone : ""}`.trim() || "Official Customer Invoice",
      lines,
      state.settings.receipt_footer || "Thank you for your business!"
    );
  }

  // -------------------- DEDICATED BALANCE DUE LEDGER --------------------
  function renderBalancesTable() {
    const q = ($("bal-search-input")?.value || "").trim().toLowerCase();
    const owing = state.customers.filter((c) => {
      if (Number(c.khata_balance || 0) <= 0) return false;
      if (!q) return true;
      return `${c.name} ${c.phone} ${c.address}`.toLowerCase().includes(q);
    });
    const totalDue = owing.reduce((acc, c) => acc + Number(c.khata_balance || 0), 0);
    if ($("bal-kpi-total")) $("bal-kpi-total").textContent = fmtRs(totalDue);
    if ($("bal-kpi-count")) $("bal-kpi-count").textContent = String(owing.length);

    $("balances-tbody").innerHTML = owing.length
      ? owing
          .map(
            (c) => `
          <tr>
            <td><strong>${esc(c.name)}</strong></td>
            <td><span class="status-pill pill-gold">${esc(c.customer_type)}</span></td>
            <td>${esc(c.phone || "—")}</td>
            <td>${esc(c.address || "—")}</td>
            <td class="num">${fmtRs(c.credit_limit)}</td>
            <td class="num badge-red"><strong>${fmtRs(c.khata_balance)}</strong></td>
            <td>
              <div class="btn-group">
                <button class="btn btn-primary btn-xs" data-bal-pay="${c.id}">Receive Payment</button>
                <button class="btn btn-secondary btn-xs" data-bal-bill="${c.id}">🧾 New Bill (+Bal)</button>
                <button class="btn btn-success btn-xs" data-bal-wa-img="${c.id}">📲 Reminder Image</button>
              </div>
            </td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="7" class="muted" style="text-align:center;padding:24px;">All customer accounts are settled! No pending balances.</td></tr>`;
  }

  // -------------------- TAB 7: SALES & RETURNS --------------------
  function renderSalesTable() {
    const canReturn = state.user && ["admin", "manager"].includes(state.user.role);
    $("sales-tbody").innerHTML = state.sales
      .map(
        (s) => `
        <tr>
          <td><strong>${esc(s.invoice_no)}</strong></td>
          <td>${s.created_at ? new Date(s.created_at).toLocaleString() : ""}</td>
          <td>${esc(s.cashier_name)}<br/><small class="muted">${esc(s.branch_name)}</small></td>
          <td>${esc(s.customer_name)}</td>
          <td>${esc(s.payment_method)}</td>
          <td class="num">${fmtRs(s.grinding_mixing_fee)}</td>
          <td class="num"><strong>${fmtRs(s.grand_total)}</strong></td>
          <td><span class="status-pill ${s.status === "completed" ? "pill-green" : "pill-red"}">${esc(s.status)}</span></td>
          <td>
            <div class="btn-group">
              <button class="btn btn-secondary btn-xs" data-reprint-sale="${s.id}">🖨️ Print / WA</button>
              ${canReturn && s.status === "completed" ? `<button class="btn btn-danger btn-xs" data-return-sale="${s.id}">↩ Return</button>` : ""}
            </div>
          </td>
        </tr>`
      )
      .join("");
  }

  // -------------------- TAB 8: REPORTS, PROFIT CALCULATOR, EXPIRY & EXCEL --------------------
  function renderDashboard() {
    const d = state.dashboard;
    if (!d) return;
    $("kpi-revenue").textContent = fmtRs(d.total_revenue);
    $("kpi-profit").textContent = fmtRs(d.net_profit);
    $("kpi-khata").textContent = fmtRs(d.customer_khata_receivable);
    $("kpi-payable").textContent = fmtRs(d.supplier_payable);
    $("kpi-low-stock").textContent = String(d.low_stock_count);
    $("kpi-slow-stock").textContent = String(d.slow_stock_count || 0);
    $("kpi-expiring").textContent = String(d.expiring_count);
    if ($("slow-days-label")) $("slow-days-label").textContent = String(d.slow_stock_days || 30);

    $("expiry-alerts-tbody").innerHTML = d.expiry_alerts.length
      ? d.expiry_alerts
          .map(
            (a) => `
          <tr>
            <td><strong>${esc(a.name)}</strong> <span class="urdu">${esc(a.urdu_name)}</span></td>
            <td>${esc(a.batch_no || "—")}</td>
            <td>${esc(a.rack_location || "—")}</td>
            <td class="num">${fmtQty(a.stock_qty)} ${esc(a.unit)}</td>
            <td>${esc(a.expiry_date)}</td>
            <td><span class="status-pill ${a.status === "expired" ? "pill-red" : "pill-gold"}">${a.status === "expired" ? `EXPIRED (${Math.abs(a.days_to_expiry)}d ago)` : `In ${a.days_to_expiry} days`}</span></td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="6" class="muted" style="text-align:center;">No batches expiring within 60 days.</td></tr>`;

    $("low-stock-alerts-tbody").innerHTML = (d.low_stock_alerts || []).length
      ? d.low_stock_alerts
          .map(
            (a) => `
          <tr>
            <td><strong>${esc(a.name)}</strong> <span class="urdu">${esc(a.urdu_name)}</span></td>
            <td>${esc(a.rack_location || "—")}</td>
            <td class="num badge-red"><strong>${fmtQty(a.stock_qty)} ${esc(a.unit)}</strong></td>
            <td class="num">${fmtQty(a.low_stock_alert)} ${esc(a.unit)}</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="4" class="muted" style="text-align:center;">All items are above minimum stock levels.</td></tr>`;

    $("slow-stock-alerts-tbody").innerHTML = (d.slow_stock_alerts || []).length
      ? d.slow_stock_alerts
          .map(
            (a) => `
          <tr>
            <td><strong>${esc(a.name)}</strong> <span class="urdu">${esc(a.urdu_name)}</span></td>
            <td>${esc(a.rack_location || "—")}</td>
            <td class="num">${fmtQty(a.stock_qty)} ${esc(a.unit)}</td>
            <td><span class="status-pill pill-gold">${a.days_since_last_sale !== null ? `${a.days_since_last_sale} days ago` : "Never Sold"}</span></td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="4" class="muted" style="text-align:center;">No slow-moving stock detected.</td></tr>`;
  }

  async function runProductSalesReport() {
    const params = new URLSearchParams();
    const q = $("rep-prod-q").value.trim();
    const cat = $("rep-prod-cat").value;
    const period = $("rep-prod-period").value;
    if (q) params.set("q", q);
    if (cat) params.set("category", cat);
    params.set("period", period);
    if (period === "custom") {
      if ($("rep-start-date").value) params.set("start_date", $("rep-start-date").value);
      if ($("rep-end-date").value) params.set("end_date", $("rep-end-date").value);
    }

    const rep = await api(`/api/reports/product-sales?${params.toString()}`);
    state.lastProdReport = rep;
    $("rep-tot-qty").textContent = fmtQty(rep.totals.qty_sold);
    $("rep-tot-sales").textContent = fmtRs(rep.totals.total_sales);
    $("rep-tot-cost").textContent = fmtRs(rep.totals.total_cost);
    $("rep-tot-profit").textContent = fmtRs(rep.totals.total_profit);
    $("rep-tot-margin").textContent = `${rep.totals.margin_pct}%`;

    $("rep-prod-tbody").innerHTML = rep.products.length
      ? rep.products
          .map(
            (r) => `
          <tr>
            <td><strong>${esc(r.name)}</strong> <span class="urdu">${esc(r.urdu_name)}</span></td>
            <td>${esc(r.category)}</td>
            <td class="num">${fmtQty(r.qty_sold)} ${esc(r.unit)}</td>
            <td class="num">${r.bills_count}</td>
            <td class="num">${fmtRs(r.total_sales)}</td>
            <td class="num">${fmtRs(r.total_cost)}</td>
            <td class="num badge-green"><strong>${fmtRs(r.profit)}</strong></td>
            <td class="num">${r.margin_pct}%</td>
          </tr>`
          )
          .join("")
      : `<tr><td colspan="8" class="muted" style="text-align:center;">No completed sales found for this filter.</td></tr>`;
  }

  function renderExpensesTable() {
    $("expenses-tbody").innerHTML = state.expenses
      .map(
        (e) => `
        <tr>
          <td>${e.created_at ? new Date(e.created_at).toLocaleDateString() : ""}</td>
          <td>${esc(e.category)}</td>
          <td class="num"><strong>${fmtRs(e.amount)}</strong></td>
          <td>${esc(e.note)}</td>
          <td><button class="btn btn-danger btn-xs" data-del-exp="${e.id}">✕</button></td>
        </tr>`
      )
      .join("");
  }

  function renderAuditLogs() {
    $("audit-tbody").innerHTML = state.auditLogs
      .map(
        (l) => `
        <tr>
          <td><small>${l.created_at ? new Date(l.created_at).toLocaleString() : ""}</small></td>
          <td><strong>${esc(l.actor)}</strong></td>
          <td><span class="status-pill pill-blue">${esc(l.action)}</span></td>
          <td><small>${esc(l.details)}</small></td>
        </tr>`
      )
      .join("");
  }

  async function downloadExcelReport() {
    try {
      const res = await fetch(`${apiBase()}/api/export/excel`, {
        headers: { Authorization: `Bearer ${state.token}` },
      });
      if (!res.ok) throw new Error("Failed to export Excel report.");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `NexoraPOS_Report_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      toast("6-sheet Excel report downloaded!");
    } catch (err) {
      toast(err.message, true);
    }
  }

  // -------------------- TAB 9: STAFF & ROLES --------------------
  function renderStaffTable() {
    $("staff-tbody").innerHTML = state.staff
      .map(
        (u) => `
        <tr>
          <td><strong>${esc(u.username)}</strong></td>
          <td>${esc(u.full_name)}</td>
          <td><span class="status-pill ${u.role === "admin" ? "pill-gold" : u.role === "manager" ? "pill-blue" : "pill-green"}">${esc(u.role)}</span></td>
          <td>${esc(u.branch_name || "All")}</td>
          <td><span class="status-pill ${u.is_active ? "pill-green" : "pill-red"}">${u.is_active ? "Active" : "Disabled"}</span></td>
          <td>
            ${
              u.id === state.user.id
                ? `<span class="muted">Current Admin</span>`
                : `<button class="btn btn-secondary btn-xs" data-toggle-staff="${u.id}">${u.is_active ? "Disable" : "Enable"}</button>`
            }
          </td>
        </tr>`
      )
      .join("");
  }

  // -------------------- EVENT BINDINGS --------------------
  function bindEvents() {

    $("open-store-settings-btn").addEventListener("click", openStoreSettingsModal);
    $("store-settings-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        state.settings = await api("/api/settings", {
          method: "PUT",
          body: JSON.stringify({
            shop_name: $("ss-shop-name").value.trim(),
            shop_urdu_name: $("ss-shop-urdu").value.trim(),
            shop_address: $("ss-shop-address").value.trim(),
            shop_phone: $("ss-shop-phone").value.trim(),
            receipt_footer: $("ss-footer").value.trim(),
            slow_stock_days: parseInt($("ss-slow-days").value, 10) || 30,
            sync_email: $("ss-sync-email")?.value.trim() || "",
            sync_cloud_url: $("ss-sync-url")?.value.trim() || "",
          }),
        });
        applyStoreSettingsUI();
        closeModal("store-settings-modal");
        toast("Shop Name & Settings saved!");
      } catch (err) {
        toast(err.message, true);
      }
    });

    // Login form
    if ($("login-server-url")) $("login-server-url").value = state.serverUrl;
    $("login-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      $("login-error").classList.add("hidden");
      const rawUrl = $("login-server-url").value.trim().replace(/\/+$/, "");
      state.serverUrl = rawUrl;
      localStorage.setItem("pansaar_server_url", rawUrl);

      try {
        const data = await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({
            username: $("login-username").value.trim(),
            password: $("login-password").value,
          }),
        });
        state.token = data.access_token;
        localStorage.setItem("pansaar_token", state.token);
        $("login-password").value = "";
        await bootstrapApp();
      } catch (err) {
        $("login-error").textContent = err.message;
        $("login-error").classList.remove("hidden");
      }
    });

    // Logout
    $("logout-btn")?.addEventListener("click", async () => {
      try {
        await api("/api/auth/logout", { method: "POST" });
      } catch (_) {}
      handleForceLogout("");
    });

    // Branch selector
    $("active-branch-select").addEventListener("change", async (e) => {
      state.activeBranchId = Number(e.target.value);
      state.cart = [];
      await loadProducts();
      renderPOSGrid();
      renderCart();
      toast("Switched active branch.");
    });

    // Tab clicks
    $("tab-nav").addEventListener("click", (e) => {
      const btn = e.target.closest(".tab-btn");
      if (btn) switchTab(btn.dataset.tab);
    });

    // Modal close buttons
    document.body.addEventListener("click", (e) => {
      const closeBtn = e.target.closest("[data-close]");
      if (closeBtn) closeModal(closeBtn.dataset.close);
    });

    // POS Search & Enter barcode add
    $("pos-search-input").addEventListener("input", renderPOSGrid);
    $("pos-search-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const val = $("pos-search-input").value.trim().toLowerCase();
        if (!val) return;
        const exact = state.products.find(
          (p) => p.barcode.toLowerCase() === val || p.sku.toLowerCase() === val
        );
        if (exact) {
          e.preventDefault();
          handleProductClick(exact.id);
          $("pos-search-input").value = "";
          renderPOSGrid();
        }
      }
    });

    // POS category pills & product grid click
    $("pos-cat-pills").addEventListener("click", (e) => {
      const pill = e.target.closest("[data-pos-cat]");
      if (!pill) return;
      state.posCategory = pill.dataset.posCat;
      renderPOSCategories();
      renderPOSGrid();
    });

    $("pos-product-grid").addEventListener("click", (e) => {
      const card = e.target.closest("[data-prod-id]");
      if (card) handleProductClick(Number(card.dataset.prodId));
    });

    // Weight modal events
    $("wm-presets").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-preset-qty]");
      if (!btn || !state.weightModalProduct) return;
      addToCart(state.weightModalProduct, parseFloat(btn.dataset.presetQty), btn.dataset.presetDisp, false);
      closeModal("weight-modal");
    });
    $("wm-weight-input").addEventListener("input", updateWeightModalFromWeight);
    $("wm-rupees-input").addEventListener("input", updateWeightModalFromRupees);
    $("wm-add-btn").addEventListener("click", () => {
      const prod = state.weightModalProduct;
      if (!prod) return;
      const rawW = parseFloat($("wm-weight-input").value);
      if (!rawW || rawW <= 0) {
        toast("Enter a valid weight or Rupee amount.", true);
        return;
      }
      const qtyInUnit = prod.unit === "kg" || prod.unit === "liter" ? rawW / 1000 : rawW;
      addToCart(prod, qtyInUnit, formatWeightDisplay(qtyInUnit, prod.unit, prod.item_type), false);
      closeModal("weight-modal");
    });

    // Cart editing & checkout
    $("pos-cart-items").addEventListener("input", (e) => {
      const inp = e.target.closest("[data-cart-idx]");
      if (!inp) return;
      const idx = Number(inp.dataset.cartIdx);
      const val = parseFloat(inp.value);
      if (val > 0 && state.cart[idx]) {
        const capped = Math.min(val, state.cart[idx].max_stock);
        state.cart[idx].qty = Math.round(capped * 10000) / 10000;
        state.cart[idx].unit_label = formatWeightDisplay(
          state.cart[idx].qty,
          state.cart[idx].unit,
          state.cart[idx].item_type
        );
        recalcCartTotals();
      }
    });
    $("pos-cart-items").addEventListener("click", (e) => {
      const rm = e.target.closest("[data-remove-idx]");
      if (!rm) return;
      state.cart.splice(Number(rm.dataset.removeIdx), 1);
      renderCart();
    });
    $("clear-cart-btn").addEventListener("click", () => {
      state.cart = [];
      renderCart();
    });
    ["pos-grinding-fee", "pos-discount", "pos-paid-amount"].forEach((id) =>
      $(id).addEventListener("input", recalcCartTotals)
    );
    $("pos-checkout-btn").addEventListener("click", completeCheckout);
    $("pos-quick-add-cust-btn").addEventListener("click", () => openModal("customer-modal"));

    // Formula POS selector
    $("open-nuskha-pos-btn").addEventListener("click", openNuskhaPosModal);
    $("npos-select").addEventListener("change", updateNuskhaPosPreview);
    $("npos-multiplier").addEventListener("input", updateNuskhaPosPreview);
    $("npos-load-saved-btn").addEventListener("click", loadSavedNuskhaToCart);
    $("add-custom-mix-row-btn").addEventListener("click", addCustomMixRow);
    $("npos-load-custom-btn").addEventListener("click", loadCustomMixToCart);

    // Receipt print & WA
    $("receipt-print-btn").addEventListener("click", () => triggerPrint("print-receipt"));
    $("receipt-wa-btn").addEventListener("click", shareReceiptWhatsApp);

    // Barcode print
    $("bc-refresh-btn").addEventListener("click", renderBarcodeStickers);
    $("bc-copies").addEventListener("input", renderBarcodeStickers);
    $("bc-print-btn").addEventListener("click", () => triggerPrint("print-barcode"));

    // Formula jar label print
    $("formula-label-print-btn").addEventListener("click", () => triggerPrint("print-nuskha"));

    // Keyboard shortcuts: F2, F4, F6, F8
    document.addEventListener("keydown", (e) => {
      if ($("login-overlay").classList.contains("hidden") === false) return;
      if (e.key === "F2") {
        e.preventDefault();
        switchTab("pos");
        $("pos-search-input").focus();
      } else if (e.key === "F4") {
        e.preventDefault();
        state.cart = [];
        renderCart();
      } else if (e.key === "F6") {
        e.preventDefault();
        openNuskhaPosModal();
      } else if (e.key === "F8") {
        e.preventDefault();
        completeCheckout();
      }
    });

    // Inventory tab events
    $("inv-search-input").addEventListener("input", renderInventoryTable);
    $("inv-filter-pills").addEventListener("click", (e) => {
      const pill = e.target.closest("[data-filter]");
      if (!pill) return;
      state.invFilter = pill.dataset.filter;
      document.querySelectorAll("#inv-filter-pills .pill").forEach((p) => p.classList.toggle("active", p === pill));
      renderInventoryTable();
    });
    $("open-add-product-btn").addEventListener("click", () => openProductModal(null));
    $("inventory-tbody").addEventListener("click", async (e) => {
      const bc = e.target.closest("[data-bc-id]");
      if (bc) return openBarcodeModal(Number(bc.dataset.bcId));
      const ed = e.target.closest("[data-edit-prod]");
      if (ed) {
        const prod = state.products.find((p) => p.id === Number(ed.dataset.editProd));
        if (prod) openProductModal(prod);
        return;
      }
      const dl = e.target.closest("[data-del-prod]");
      if (dl && confirm("Archive this herb/product?")) {
        try {
          await api(`/api/products/${dl.dataset.delProd}`, { method: "DELETE" });
          await loadProducts();
          renderInventoryTable();
          toast("Product archived.");
        } catch (err) {
          toast(err.message, true);
        }
      }
    });

    $("product-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = $("pm-id").value;
      const body = {
        sku: $("pm-sku").value.trim(),
        barcode: $("pm-barcode").value.trim(),
        name: $("pm-name").value.trim(),
        urdu_name: $("pm-urdu").value.trim(),
        alias_names: $("pm-alias").value.trim(),
        category: $("pm-category").value,
        item_type: $("pm-item-type").value,
        unit: $("pm-unit").value,
        rack_location: $("pm-rack").value.trim(),
        brand_or_origin: $("pm-brand").value.trim(),
        batch_no: $("pm-batch").value.trim(),
        expiry_date: $("pm-expiry").value,
        cost_price: parseFloat($("pm-cost").value) || 0,
        sale_price: parseFloat($("pm-sale").value) || 0,
        tax_rate: parseFloat($("pm-tax").value) || 0,
        stock_qty: parseFloat($("pm-stock").value) || 0,
        low_stock_alert: parseFloat($("pm-alert").value) || 1,
        branch_id: Number(state.activeBranchId),
      };
      try {
        if (id) {
          await api(`/api/products/${id}`, { method: "PUT", body: JSON.stringify(body) });
        } else {
          await api("/api/products", { method: "POST", body: JSON.stringify(body) });
        }
        closeModal("product-modal");
        await loadProducts();
        renderInventoryTable();
        renderPOSGrid();
        toast("Product saved.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    // Formula tab events
    $("open-add-nuskha-btn").addEventListener("click", () => openNuskhaFormModal(null));
    $("nf-add-item-btn").addEventListener("click", () => addNuskhaFormItemRow(null));
    $("nuskha-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const id = $("nf-id").value;
      const items = [];
      document.querySelectorAll("#nf-items-container .dyn-row").forEach((r) => {
        const pid = Number(r.querySelector(".nf-item-prod").value);
        const qty = parseFloat(r.querySelector(".nf-item-qty").value);
        const lbl = r.querySelector(".nf-item-lbl").value.trim();
        if (pid && qty > 0) items.push({ product_id: pid, qty_in_product_unit: qty, display_weight_label: lbl });
      });
      const body = {
        code: $("nf-code").value.trim(),
        name: $("nf-name").value.trim(),
        urdu_name: $("nf-urdu").value.trim(),
        category: $("nf-category").value,
        default_mixing_fee: parseFloat($("nf-fee").value) || 0,
        instructions: $("nf-instructions").value.trim(),
        items,
      };
      try {
        if (id) {
          await api(`/api/nuskhas/${id}`, { method: "PUT", body: JSON.stringify(body) });
        } else {
          await api("/api/nuskhas", { method: "POST", body: JSON.stringify(body) });
        }
        closeModal("nuskha-form-modal");
        await loadNuskhas();
        renderNuskhaCards();
        toast("Formula formula saved.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    $("nuskha-cards-grid").addEventListener("click", async (e) => {
      const ld = e.target.closest("[data-load-nuskha-pos]");
      if (ld) {
        const n = state.nuskhas.find((x) => x.id === Number(ld.dataset.loadFormulaPos));
        if (!n) return;
        n.items.forEach((it) => {
          const p = state.products.find((pr) => pr.id === it.product_id);
          if (p) addToCart(p, it.qty_in_product_unit, it.display_weight_label, true);
        });
        $("pos-grinding-fee").value = String((parseFloat($("pos-grinding-fee").value) || 0) + n.default_mixing_fee);
        if (n.instructions) $("pos-note").value = `${n.name}: ${n.instructions}`;
        switchTab("pos");
        recalcCartTotals();
        toast(`Loaded '${n.name}' into POS!`);
        return;
      }
      const pr = e.target.closest("[data-print-nuskha]");
      if (pr) return openNuskhaLabelModal(Number(pr.dataset.printFormula));
      const ed = e.target.closest("[data-edit-nuskha]");
      if (ed) {
        const n = state.nuskhas.find((x) => x.id === Number(ed.dataset.editFormula));
        if (n) openNuskhaFormModal(n);
        return;
      }
      const dl = e.target.closest("[data-del-nuskha]");
      if (dl && confirm("Delete this Formula formula?")) {
        try {
          await api(`/api/nuskhas/${dl.dataset.delFormula}`, { method: "DELETE" });
          await loadNuskhas();
          renderNuskhaCards();
          toast("Formula removed.");
        } catch (err) {
          toast(err.message, true);
        }
      }
    });

    // Purchases & Suppliers events
    $("open-add-supplier-btn").addEventListener("click", () => openModal("supplier-modal"));
    $("supplier-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/suppliers", {
          method: "POST",
          body: JSON.stringify({
            name: $("sup-name").value.trim(),
            company: $("sup-company").value.trim(),
            phone: $("sup-phone").value.trim(),
            specialty: $("sup-specialty").value.trim(),
            payable_balance: parseFloat($("sup-payable").value) || 0,
          }),
        });
        closeModal("supplier-modal");
        $("supplier-form").reset();
        await loadPurchasesAndSuppliers();
        toast("Supplier added.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    $("suppliers-tbody").addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-pay-sup]");
      if (!btn) return;
      const amtStr = prompt("Enter payment amount (Rs.) to pay supplier:");
      const amt = parseFloat(amtStr);
      if (!amt || amt <= 0) return;
      try {
        await api(`/api/suppliers/${btn.dataset.paySup}/payment`, {
          method: "POST",
          body: JSON.stringify({ amount: amt, note: "Supplier settlement" }),
        });
        await loadPurchasesAndSuppliers();
        toast("Supplier payment recorded.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    $("open-new-po-btn").addEventListener("click", openPoModal);
    $("po-add-row-btn").addEventListener("click", addPoItemRow);
    $("po-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const items = [];
      document.querySelectorAll("#po-items-container .po-dyn-row").forEach((r) => {
        const pid = Number(r.querySelector(".po-prod").value);
        const qty = parseFloat(r.querySelector(".po-qty").value);
        const cost = parseFloat(r.querySelector(".po-cost").value);
        const batch = r.querySelector(".po-batch").value.trim();
        const exp = r.querySelector(".po-expiry").value;
        if (pid && qty > 0) items.push({ product_id: pid, qty, unit_cost: cost || 0, batch_no: batch, expiry_date: exp });
      });
      try {
        await api("/api/purchases", {
          method: "POST",
          body: JSON.stringify({
            supplier_id: Number($("po-supplier").value),
            branch_id: Number($("po-branch").value),
            paid_amount: parseFloat($("po-paid").value) || 0,
            note: $("po-note").value.trim(),
            items,
          }),
        });
        closeModal("po-modal");
        await Promise.all([loadProducts(), loadPurchasesAndSuppliers()]);
        toast("Purchase Order received and stock updated!");
      } catch (err) {
        toast(err.message, true);
      }
    });

    // Branches & Transfers events
    $("open-add-branch-btn").addEventListener("click", () => openModal("branch-modal"));
    $("branch-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/branches", {
          method: "POST",
          body: JSON.stringify({
            name: $("br-name").value.trim(),
            address: $("br-address").value.trim(),
            phone: $("br-phone").value.trim(),
            tax_number: $("br-tax").value.trim(),
          }),
        });
        closeModal("branch-modal");
        $("branch-form").reset();
        state.settings = await api("/api/settings");
      applyStoreSettingsUI();
      state.branches = await api("/api/branches");
        $("active-branch-select").innerHTML = state.branches.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("");
        await loadBranchesAndTransfers();
        toast("Branch created.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    $("open-transfer-btn").addEventListener("click", openTransferModal);
    $("transfer-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/transfers", {
          method: "POST",
          body: JSON.stringify({
            from_branch_id: Number($("tr-from").value),
            to_branch_id: Number($("tr-to").value),
            product_id: Number($("tr-product").value),
            qty: parseFloat($("tr-qty").value),
            note: $("tr-note").value.trim(),
          }),
        });
        closeModal("transfer-modal");
        await Promise.all([loadProducts(), loadBranchesAndTransfers()]);
        toast("Stock transferred successfully!");
      } catch (err) {
        toast(err.message, true);
      }
    });

    // Customers & Khata events
    $("open-add-customer-btn").addEventListener("click", () => openModal("customer-modal"));
    $("customer-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/customers", {
          method: "POST",
          body: JSON.stringify({
            name: $("cust-name").value.trim(),
            phone: $("cust-phone").value.trim(),
            address: $("cust-address").value.trim(),
            customer_type: $("cust-type").value,
            credit_limit: parseFloat($("cust-limit").value) || 0,
          }),
        });
        closeModal("customer-modal");
        $("customer-form").reset();
        await loadCustomers();
        renderCustomersTable();
        toast("Customer saved.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    $("customers-tbody").addEventListener("click", async (e) => {
      const rv = e.target.closest("[data-recv-cust]");
      if (rv) {
        const amt = parseFloat(prompt("Enter Khata payment received (Rs.):"));
        if (!amt || amt <= 0) return;
        try {
          await api(`/api/customers/${rv.dataset.recvCust}/payment`, {
            method: "POST",
            body: JSON.stringify({ amount: amt, note: "Credit payment recovery" }),
          });
          await loadCustomers();
          renderCustomersTable();
          toast("Credit payment recorded.");
        } catch (err) {
          toast(err.message, true);
        }
        return;
      }
      const wa = e.target.closest("[data-wa-khata]");
      if (wa) {
        const c = state.customers.find((x) => x.id === Number(wa.dataset.waKhata));
        if (!c) return;
        const msg = `Assalam-o-Alaikum ${c.name},\nFriendly reminder from Main Herbal Store & Apothecary: Your pending Khata balance is *${fmtRs(c.khata_balance)}*. JazakAllah! 🌿`;
        openWhatsApp(c.phone, msg);
      }
    });

    // Sales & Returns events
    $("sales-tbody").addEventListener("click", async (e) => {
      const rp = e.target.closest("[data-reprint-sale]");
      if (rp) {
        const s = state.sales.find((x) => x.id === Number(rp.dataset.reprintSale));
        if (s) openReceiptModal(s);
        return;
      }
      const rt = e.target.closest("[data-return-sale]");
      if (rt && confirm("Return this invoice and restore exact herb weights/units back to branch stock?")) {
        try {
          await api(`/api/sales/${rt.dataset.returnSale}/return`, { method: "POST" });
          await Promise.all([loadSales(), loadProducts(), loadCustomers()]);
          toast("Invoice returned and stock restored!");
        } catch (err) {
          toast(err.message, true);
        }
      }
    });

    // Reports & Profit Calculator events
    $("owner-wa-phone").addEventListener("change", (e) => {
      localStorage.setItem("pansaar_owner_wa", e.target.value.trim());
    });
    $("rep-prod-period").addEventListener("change", (e) => {
      const isCustom = e.target.value === "custom";
      $("rep-start-date").classList.toggle("hidden", !isCustom);
      $("rep-end-date").classList.toggle("hidden", !isCustom);
    });
    $("run-prod-report-btn").addEventListener("click", () => runProductSalesReport().catch((err) => toast(err.message, true)));
    $("export-excel-btn").addEventListener("click", downloadExcelReport);

    $("wa-daily-report-btn").addEventListener("click", () => {
      const d = state.dashboard;
      if (!d) return;
      const canvas = buildReportCanvas(
        `${state.settings.shop_name || "Nexora POS"} — Daily Report`,
        `Date: ${new Date().toLocaleDateString()}`,
        [
          { left: "Today Completed Bills", right: String(d.today_bills) },
          { left: "Today Revenue", right: fmtRs(d.today_revenue), bold: true },
          { left: "Today Expenses", right: fmtRs(d.today_expenses) },
          { left: "Today Net Profit", right: fmtRs(d.today_profit), color: "#4ade80", rightColor: "#4ade80", bold: true },
          { type: "divider" },
          { left: "Total Revenue (All Time)", right: fmtRs(d.total_revenue) },
          { left: "Net Profit (All Time)", right: fmtRs(d.net_profit), color: "#4ade80", rightColor: "#4ade80" },
          { left: "Total Balance Due (Receivable)", right: fmtRs(d.customer_khata_receivable), color: "#fcd34d" },
          { left: "Supplier Payable", right: fmtRs(d.supplier_payable) },
          { type: "divider" },
          { left: "Low Stock Alerts", right: String(d.low_stock_count) },
          { left: "Slow Stock Alerts", right: String(d.slow_stock_count || 0) },
          { left: "Expiring / Expired Batches", right: String(d.expiring_count), color: "#f87171" },
        ],
        "Generated by Nexora POS v3.0"
      );
      shareCanvasAsWhatsAppImage(canvas, `NexoraPOS_Daily_Report_${new Date().toISOString().slice(0, 10)}.png`);
    });

    $("wa-product-report-btn").addEventListener("click", () => {
      const rep = state.lastProdReport;
      if (!rep) return;
      const lines = [
        { left: "Total Sales", right: fmtRs(rep.totals.total_sales), bold: true },
        { left: "Total Cost", right: fmtRs(rep.totals.total_cost) },
        { left: "Exact Profit", right: `${fmtRs(rep.totals.total_profit)} (${rep.totals.margin_pct}%)`, color: "#4ade80", rightColor: "#4ade80", bold: true },
        { type: "divider" },
        ...rep.products.slice(0, 12).map((p) => ({
          left: `${p.name} (${fmtQty(p.qty_sold)} ${p.unit})`,
          right: `Profit: ${fmtRs(p.profit)}`,
        })),
      ];
      const canvas = buildReportCanvas(
        `${state.settings.shop_name || "Nexora POS"} — Profit Report`,
        `Period: ${rep.period.toUpperCase()}`,
        lines,
        "Generated by Nexora POS v3.0"
      );
      shareCanvasAsWhatsAppImage(canvas, `NexoraPOS_Product_Profit_${new Date().toISOString().slice(0, 10)}.png`);
    });

    $("expense-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/expenses", {
          method: "POST",
          body: JSON.stringify({
            category: $("exp-category").value,
            amount: parseFloat($("exp-amount").value),
            note: $("exp-note").value.trim(),
          }),
        });
        $("exp-amount").value = "";
        $("exp-note").value = "";
        await loadReportsTab();
        toast("Expense recorded.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    $("expenses-tbody").addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-del-exp]");
      if (!btn) return;
      try {
        await api(`/api/expenses/${btn.dataset.delExp}`, { method: "DELETE" });
        await loadReportsTab();
        toast("Expense deleted.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    // Staff events (Admin)
    $("open-add-staff-btn")?.addEventListener("click", () => {
      $("st-branch").innerHTML = state.branches.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("");
      openModal("staff-modal");
    });
    $("staff-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api("/api/users", {
          method: "POST",
          body: JSON.stringify({
            username: $("st-username").value.trim(),
            full_name: $("st-fullname").value.trim(),
            password: $("st-password").value,
            role: $("st-role").value,
            branch_id: Number($("st-branch").value) || null,
          }),
        });
        closeModal("staff-modal");
        $("staff-form").reset();
        await loadStaffTab();
        toast("Staff account created.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    $("staff-tbody")?.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-toggle-staff]");
      if (!btn) return;
      try {
        await api(`/api/users/${btn.dataset.toggleStaff}/toggle`, { method: "PUT" });
        await loadStaffTab();
        toast("Staff status updated.");
      } catch (err) {
        toast(err.message, true);
      }
    });
  }


    // Safe bindings for v3.0 features
    const safeOn = (id, evt, fn) => { const el = $(id); if (el) el.addEventListener(evt, fn); };

    safeOn("pos-customer-select", "change", recalcCartTotals);
    safeOn("pos-include-prev-bal", "change", recalcCartTotals);
    safeOn("pos-payment-method", "change", recalcCartTotals);
    safeOn("receipt-download-png-btn", "click", () => shareReceiptWhatsApp(true));
    safeOn("topbar-sync-btn", "click", openStoreSettingsModal);

    // Balance Due tab events
    safeOn("bal-search-input", "input", renderBalancesTable);
    safeOn("balances-tbody", "click", async (e) => {
      const pay = e.target.closest("[data-bal-pay]");
      if (pay) {
        const amt = parseFloat(prompt("Enter payment received (Rs.):"));
        if (!amt || amt <= 0) return;
        try {
          await api(`/api/customers/${pay.dataset.balPay}/payment`, {
            method: "POST",
            body: JSON.stringify({ amount: amt, note: "Balance recovery" }),
          });
          await loadCustomers();
          renderBalancesTable();
          toast("Payment received and balance updated!");
        } catch (err) {
          toast(err.message, true);
        }
        return;
      }
      const bill = e.target.closest("[data-bal-bill]");
      if (bill) {
        $("pos-customer-select").value = bill.dataset.balBill;
        if ($("pos-include-prev-bal")) $("pos-include-prev-bal").checked = true;
        switchTab("pos");
        recalcCartTotals();
        toast("Customer selected with previous balance auto-included!");
        return;
      }
      const waImg = e.target.closest("[data-bal-wa-img]");
      if (waImg) {
        const c = state.customers.find((x) => x.id === Number(waImg.dataset.balWaImg));
        if (!c) return;
        const canvas = buildReportCanvas(
          `${state.settings.shop_name || "Nexora POS"}`,
          "Payment Reminder Notice",
          [
            { left: "Customer Name", right: c.name, bold: true },
            { left: "Phone", right: c.phone || "—" },
            { left: "Address", right: c.address || "—" },
            { type: "divider" },
            { left: "Outstanding Balance Due", right: fmtRs(c.khata_balance), color: "#f87171", rightColor: "#f87171", bold: true },
            { type: "divider" },
            { left: "Kindly settle your balance at your convenience.", right: "" },
          ],
          state.settings.receipt_footer || "Thank you for your business!"
        );
        shareCanvasAsWhatsAppImage(canvas, `Balance_Reminder_${c.name.replace(/\W+/g, "_")}.png`);
      }
    });

    safeOn("wa-all-balances-img-btn", "click", () => {
      const owing = state.customers.filter((c) => Number(c.khata_balance || 0) > 0);
      const total = owing.reduce((a, c) => a + Number(c.khata_balance || 0), 0);
      const canvas = buildReportCanvas(
        `${state.settings.shop_name || "Nexora POS"} — Balance Due`,
        `Summary as of ${new Date().toLocaleDateString()}`,
        [
          { left: "Total Balance Due", right: fmtRs(total), color: "#f87171", rightColor: "#f87171", bold: true },
          { left: "Customers Owing", right: String(owing.length) },
          { type: "divider" },
          ...owing.slice(0, 14).map((c) => ({ left: c.name, right: fmtRs(c.khata_balance), rightColor: "#fcd34d" })),
        ],
        "Generated by Nexora POS v3.0"
      );
      shareCanvasAsWhatsAppImage(canvas, `Balance_Due_Summary_${new Date().toISOString().slice(0, 10)}.png`);
    });

    // Excel Product Export & Import
    safeOn("inv-export-excel-btn", "click", async () => {
      try {
        const res = await fetch(`${apiBase()}/api/products/export/excel`);
        if (!res.ok) throw new Error("Export failed.");
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "NexoraPOS_Products_Template.xlsx";
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        toast("Products Excel file exported!");
      } catch (err) {
        toast(err.message, true);
      }
    });

    safeOn("inv-import-excel-btn", "click", () => {
      const inp = $("inv-excel-file-input");
      if (inp) inp.click();
    });
    safeOn("inv-excel-file-input", "change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("file", file);
      try {
        const res = await fetch(`${apiBase()}/api/products/import/excel?branch_id=${state.activeBranchId || 1}`, {
          method: "POST",
          body: fd,
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Import failed.");
        await loadProducts();
        renderInventoryTable();
        renderPOSGrid();
        toast(`Excel imported: ${data.imported} added, ${data.updated} updated!`);
      } catch (err) {
        toast(err.message, true);
      }
      e.target.value = "";
    });

    // Gmail / Cloud Sync Actions
    safeOn("sync-export-json-btn", "click", async () => {
      try {
        const snap = await api("/api/sync/export");
        const blob = new Blob([JSON.stringify(snap, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `NexoraPOS_Backup_${new Date().toISOString().slice(0, 10)}.json`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        toast("Shop backup JSON saved! Store in Google Drive to share across devices.");
      } catch (err) {
        toast(err.message, true);
      }
    });

    safeOn("sync-import-json-btn", "click", () => $("sync-import-json-input")?.click());
    safeOn("sync-import-json-input", "change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      try {
        const payload = JSON.parse(await file.text());
        const res = await api("/api/sync/import", { method: "POST", body: JSON.stringify(payload) });
        await Promise.all([loadProducts(), loadCustomers()]);
        renderInventoryTable();
        renderPOSGrid();
        toast(`Restored ${res.synced_products} products & ${res.synced_customers} customers!`);
      } catch (err) {
        toast(err.message, true);
      }
      e.target.value = "";
    });

    safeOn("sync-push-btn", "click", async () => {
      const cloudUrl = ($("ss-sync-url")?.value || "").trim();
      const email = ($("ss-sync-email")?.value || "").trim();
      if (!email || !cloudUrl) return toast("Enter your Gmail and Cloud Sync URL first.", true);
      try {
        const snap = await api("/api/sync/export");
        snap.sync_email = email;
        const r = await fetch(cloudUrl, {
          method: "POST",
          headers: { "Content-Type": "text/plain" },
          body: JSON.stringify({ action: "push", email, data: snap }),
        });
        if (!r.ok) throw new Error("Cloud push failed.");
        toast(`Synced to Gmail cloud (${email})!`);
      } catch (err) {
        toast(`Cloud sync note: ${err.message}`, true);
      }
    });

    safeOn("sync-pull-btn", "click", async () => {
      const cloudUrl = ($("ss-sync-url")?.value || "").trim();
      const email = ($("ss-sync-email")?.value || "").trim();
      if (!email || !cloudUrl) return toast("Enter your Gmail and Cloud Sync URL first.", true);
      try {
        const r = await fetch(`${cloudUrl}?action=pull&email=${encodeURIComponent(email)}`);
        const payload = await r.json();
        const data = payload.data || payload;
        const res = await api("/api/sync/import", { method: "POST", body: JSON.stringify(data) });
        await Promise.all([loadProducts(), loadCustomers()]);
        renderPOSGrid();
        toast(`Pulled ${res.synced_products} products & ${res.synced_customers} customers from Gmail cloud!`);
      } catch (err) {
        toast(`Cloud pull note: ${err.message}`, true);
      }
    });

  // -------------------- INIT --------------------
  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    bootstrapApp();
  });
})();
