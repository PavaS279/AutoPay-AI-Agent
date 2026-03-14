const API_BASE = window.AUTOPAY_CONFIG?.apiBase || "http://localhost:8080";

const form = document.getElementById("intent-form");
const input = document.getElementById("intent-input");
const runBtn = document.getElementById("run-btn");
const runStatus = document.getElementById("run-status");
const analysisView = document.getElementById("analysis-view");
const progressOverview = document.getElementById("progress-overview");
const paymentModeInputs = document.querySelectorAll('input[name="payment-mode"]');

const historyList = document.getElementById("history-list");
const historyMeta = document.getElementById("history-meta");
const refreshHistoryBtn = document.getElementById("refresh-history-btn");
const clearHistoryBtn = document.getElementById("clear-history-btn");

const tabDemo = document.getElementById("tab-demo");
const tabConnections = document.getElementById("tab-connections");
const panelDemo = document.getElementById("panel-demo");
const panelConnections = document.getElementById("panel-connections");

const connectionsForm = document.getElementById("connections-form");
const dynamicSearchEnabled = document.getElementById("dynamic-search-enabled");
const serpapiKeyInput = document.getElementById("serpapi-key-input");
const toggleKeyVisibility = document.getElementById("toggle-key-visibility");
const saveConnectionsBtn = document.getElementById("save-connections-btn");
const testConnectionsBtn = document.getElementById("test-connections-btn");
const reloadConnectionsBtn = document.getElementById("reload-connections-btn");
const connectionStatusEl = document.getElementById("connection-status");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let latestPurchase = null;
let historyRuns = [];
let activeHistoryId = null;

const STAGE_ORDER = ["intent", "commerce", "selection", "negotiation", "fraud", "decisioning", "payment"];
const STAGE_LABELS = {
    intent: "Intent",
    commerce: "Marketplace Search",
    selection: "Best Product Selection",
    negotiation: "Negotiation",
    fraud: "Fraud Check",
    decisioning: "Intelligence Decisioning",
    payment: "Payment Trigger",
    payment_retry: "Smart Retry Engine",
};

function formatCurrency(value) {
    return `INR ${Number(value || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}

function formatDateTime(isoTime) {
    if (!isoTime) return "";
    const date = new Date(isoTime);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
    });
}

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function deriveStageState(trace) {
    const byStage = {};
    for (const stage of STAGE_ORDER) {
        byStage[stage] = { status: "pending", message: "Waiting..." };
    }
    for (const step of trace || []) {
        byStage[step.stage] = {
            status: (step.status || "completed").toLowerCase(),
            message: step.message || "",
        };
    }
    return byStage;
}

function summarizeStageCounts(stageState) {
    let completed = 0;
    let running = 0;
    let blocked = 0;
    for (const stage of STAGE_ORDER) {
        const status = stageState[stage]?.status || "pending";
        if (status === "completed") completed += 1;
        if (status === "running") running += 1;
        if (status === "blocked") blocked += 1;
    }
    const percent = Math.round((completed / STAGE_ORDER.length) * 100);
    return { completed, running, blocked, percent };
}

function renderProgressOverview(stageState, contextText = "Live pipeline") {
    if (!progressOverview) return;
    const summary = summarizeStageCounts(stageState);
    const chips = STAGE_ORDER.map((stage) => {
        const status = stageState[stage]?.status || "pending";
        return `<span class="progress-chip ${escapeHtml(status)}">${escapeHtml(STAGE_LABELS[stage])}</span>`;
    }).join("");

    progressOverview.innerHTML = `
        <section class="dashboard-card progress-card">
            <div class="progress-head">
                <div>
                    <h3>Run Progress</h3>
                    <p class="meta">${escapeHtml(contextText)}</p>
                </div>
                <p class="progress-percent">${summary.percent}%</p>
            </div>
            <div class="progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${summary.percent}">
                <div class="progress-fill" style="width:${summary.percent}%"></div>
            </div>
            <p class="meta">Completed: ${summary.completed}/${STAGE_ORDER.length} | Running: ${summary.running} | Blocked: ${summary.blocked}</p>
            <div class="progress-chip-row">${chips}</div>
        </section>
    `;
}

function renderStageTracker(stageState, contextText = "Live pipeline") {
    const cards = STAGE_ORDER.map((stage) => {
        const state = stageState[stage] || { status: "pending", message: "Waiting..." };
        return `
            <article class="stage-card ${escapeHtml(state.status)}">
                <p class="stage-name">${STAGE_LABELS[stage]}</p>
                <p class="stage-status">${escapeHtml(state.status.toUpperCase())}</p>
                <p class="stage-msg">${escapeHtml(state.message || "Waiting...")}</p>
            </article>
        `;
    }).join("");

    renderProgressOverview(stageState, contextText);
    runStatus.innerHTML = `
        <section class="dashboard-card">
            <h3>Pipeline Progress</h3>
            <div class="stage-grid">${cards}</div>
        </section>
    `;
}

function productCompositeScore(product, intentBudget) {
    const price = Number(product.price_inr || 0);
    const budgetFit = intentBudget > 0 ? Math.max(0, 1 - Math.abs(price - intentBudget) / intentBudget) : 0;
    const trust = (Number(product.seller_rating || 0) / 5) * 0.7 + Math.min(Number(product.reviews_count || 0) / 5000, 1) * 0.3;
    const relevance = Number(product.relevance_score || 0);
    return relevance * 0.45 + budgetFit * 0.25 + trust * 0.3;
}

function buildWhyBest(data) {
    const selected = data.selected_product || {};
    const candidates = data.shortlisted_products || [];
    const budget = Number(data.intent?.budget_inr || 0);
    const selectedScore = productCompositeScore(selected, budget);
    const maxScore = Math.max(...candidates.map((item) => productCompositeScore(item, budget)), 0);
    const reasons = [];

    if (selectedScore >= maxScore - 0.001) reasons.push("Highest overall relevance and trust score among shortlisted options.");
    if (selected.price_inr <= budget) reasons.push(`Within your budget target (${formatCurrency(budget)}).`);
    if (Number(selected.seller_rating || 0) >= 4.3) reasons.push(`Strong seller quality (${selected.seller_rating}/5 rating).`);
    if (Number(selected.reviews_count || 0) >= 500) reasons.push(`Reliable demand signal (${selected.reviews_count} reviews).`);
    reasons.push(data.negotiated_offer?.reasoning || "Negotiation logic optimized final payable amount.");

    return reasons.slice(0, 4);
}

function renderComparisonTable(data) {
    const budget = Number(data.intent?.budget_inr || 0);
    const rows = (data.shortlisted_products || [])
        .map((item) => ({
            ...item,
            score: productCompositeScore(item, budget),
            selected: item.id === data.selected_product?.id,
        }))
        .sort((a, b) => b.score - a.score)
        .map(
            (item) => `
            <tr class="${item.selected ? "selected-row" : ""}">
                <td>${item.selected ? "Best Match" : "-"}</td>
                <td>${escapeHtml(item.title)}</td>
                <td>${escapeHtml((item.platform || "demo").toUpperCase())} (${escapeHtml((item.source_type || "catalog").toUpperCase())})</td>
                <td>${formatCurrency(item.price_inr)}</td>
                <td>${item.seller_rating}/5</td>
                <td>${item.reviews_count}</td>
                <td>${(item.score * 100).toFixed(1)}</td>
            </tr>
        `,
        )
        .join("");

    return `
        <section class="dashboard-card">
            <h3>Marketplace Comparison</h3>
            <div class="table-wrap">
                <table class="comparison-table">
                    <thead>
                        <tr>
                            <th>Decision</th>
                            <th>Product</th>
                            <th>Source</th>
                            <th>Price</th>
                            <th>Rating</th>
                            <th>Reviews</th>
                            <th>Score</th>
                        </tr>
                    </thead>
                    <tbody>${rows}</tbody>
                </table>
            </div>
        </section>
    `;
}

function getSelectedPaymentMode() {
    const checked = Array.from(paymentModeInputs).find((node) => node.checked);
    return checked ? checked.value : "auto";
}

function renderPaymentActions(data) {
    const payment = data.payment || {};
    const mode = data.payment_mode || "auto";
    const actions = [];

    if (mode === "confirm_then_pay" && payment.status === "requires_confirmation") {
        actions.push('<button type="button" class="inline-action-btn" data-action="confirm-payment">Confirm Payment</button>');
    }
    if (payment.order_id) {
        actions.push('<button type="button" class="inline-action-btn ghost-btn" data-action="refresh-payment">Refresh Payment Status</button>');
    }

    if (!actions.length) return "";

    return `
        <section class="dashboard-card">
            <h3>Payment Actions</h3>
            <p class="meta">Mode: ${escapeHtml(mode.toUpperCase())}</p>
            <div class="inline-actions">${actions.join("")}</div>
        </section>
    `;
}

function renderAnalysis(data) {
    const selected = data.selected_product || {};
    const negotiated = data.negotiated_offer || {};
    const fraud = data.fraud_assessment || {};
    const payment = data.payment || {};
    const decisioning = data.decisioning || {};
    const reasons = buildWhyBest(data)
        .map((reason) => `<li>${escapeHtml(reason)}</li>`)
        .join("");
    const decisioningReasons = (decisioning.reasons || [])
        .map((reason) => `<li>${escapeHtml(reason)}</li>`)
        .join("");
    const retryCount = Array.isArray(data.retry_attempts) ? data.retry_attempts.length : 0;

    analysisView.innerHTML = `
        <div class="analysis-grid">
            <section class="dashboard-card">
                <h3>Best Product Decision</h3>
                <p><strong>${escapeHtml(selected.title || "N/A")}</strong></p>
                <p class="meta">
                    Source: ${escapeHtml((selected.platform || "demo").toUpperCase())}
                    (${escapeHtml((selected.source_type || "catalog").toUpperCase())})
                    | Seller: ${escapeHtml(selected.seller || "N/A")}
                </p>
                <p class="metric-line"><span>Base Price</span><strong>${formatCurrency(selected.price_inr)}</strong></p>
                <p class="metric-line"><span>Negotiated Price</span><strong>${formatCurrency(negotiated.final_price_inr)}</strong></p>
                <p class="metric-line"><span>Coupon</span><strong class="mono">${escapeHtml(negotiated.coupon_code || "N/A")}</strong></p>
                <p class="metric-line"><span>Discount</span><strong>${Number(negotiated.discount_percent || 0)}%</strong></p>
            </section>

            <section class="dashboard-card">
                <h3>Why This Is Best</h3>
                <ul class="why-list">${reasons}</ul>
            </section>

            <section class="dashboard-card">
                <h3>Intelligence Decisioning</h3>
                <p class="metric-line"><span>Strategy</span><strong>${escapeHtml((decisioning.strategy || "n/a").toUpperCase())}</strong></p>
                <p class="metric-line"><span>Confidence</span><strong>${Number(decisioning.confidence || 0).toFixed(2)}</strong></p>
                <p class="metric-line"><span>Recommended Mode</span><strong>${escapeHtml((decisioning.recommended_payment_mode || data.payment_mode || "auto").toUpperCase())}</strong></p>
                <p class="metric-line"><span>Smart Retry Attempts</span><strong>${retryCount}</strong></p>
                <ul class="why-list">${decisioningReasons || "<li>No additional override reasons.</li>"}</ul>
            </section>

            <section class="dashboard-card">
                <h3>Risk And Payment</h3>
                <p class="metric-line"><span>Fraud Risk</span><strong>${escapeHtml((fraud.risk_level || "unknown").toUpperCase())} (${Number(fraud.risk_score || 0)}/100)</strong></p>
                <p class="metric-line"><span>Payment Status</span><strong>${escapeHtml((payment.status || "unknown").toUpperCase())}</strong></p>
                <p class="metric-line"><span>Order ID</span><strong class="mono">${escapeHtml(payment.order_id || "N/A")}</strong></p>
                <p class="metric-line"><span>Payment Mode</span><strong>${escapeHtml((data.payment_mode || "auto").toUpperCase())}</strong></p>
                ${
                    payment.payment_url
                        ? `<p><a class="pay-link" href="${escapeHtml(payment.payment_url)}" target="_blank" rel="noreferrer">Open Payment URL</a></p>`
                        : ""
                }
            </section>
        </div>
        ${renderPaymentActions(data)}
        ${renderComparisonTable(data)}
    `;
    analysisView.classList.remove("hidden");
}

function renderExecutionLog(trace) {
    const latestByStage = {};
    const retrySteps = [];
    for (const step of trace || []) {
        if (step.stage === "payment_retry") {
            retrySteps.push(step);
            continue;
        }
        latestByStage[step.stage] = step;
    }
    const ordered = STAGE_ORDER.map((stage) => latestByStage[stage]).filter(Boolean);
    ordered.push(...retrySteps);
    const steps = ordered
        .map(
            (step) => `
            <li>
                <span class="mono">${escapeHtml(STAGE_LABELS[step.stage] || step.stage)}</span>:
                ${escapeHtml(step.message)}
            </li>
        `,
        )
        .join("");

    if (!steps) return;
    runStatus.insertAdjacentHTML(
        "beforeend",
        `
        <section class="dashboard-card">
            <h3>Execution Log</h3>
            <ul class="log-list">${steps}</ul>
        </section>
        `,
    );
}

function renderHistoryList() {
    if (!historyList) return;
    if (!historyRuns.length) {
        historyList.innerHTML = '<p class="meta">No runs yet. Execute a query to build history.</p>';
        return;
    }

    historyList.innerHTML = historyRuns
        .map((entry) => {
            const isActive = entry.id === activeHistoryId;
            const price = entry.final_price_inr ? formatCurrency(entry.final_price_inr) : "-";
            const status = (entry.payment_status || "unknown").toUpperCase();
            return `
                <button type="button" class="history-item ${isActive ? "active" : ""}" data-history-id="${escapeHtml(entry.id)}">
                    <p class="history-message">${escapeHtml(entry.message)}</p>
                    <p class="history-meta">${escapeHtml(formatDateTime(entry.created_at))} | ${escapeHtml(entry.selected_product_title || "No product")}</p>
                    <p class="history-meta">${escapeHtml((entry.platform || "demo").toUpperCase())}/${escapeHtml((entry.source || "catalog").toUpperCase())} | ${price} | ${escapeHtml(status)}</p>
                </button>
            `;
        })
        .join("");
}

async function loadChatHistory() {
    const payload = await fetchJson(`${API_BASE}/api/chat/history?limit=30`);
    historyRuns = payload.items || [];
    if (historyMeta) {
        historyMeta.textContent = `Stored at: ${payload.storage_path || "backend/data/chat_history.json"}`;
    }
    if (!activeHistoryId && historyRuns.length) {
        activeHistoryId = historyRuns[0].id;
    }
    renderHistoryList();
}

async function clearChatHistory() {
    await fetchJson(`${API_BASE}/api/chat/history`, { method: "DELETE" });
    historyRuns = [];
    activeHistoryId = null;
    renderHistoryList();
}

function loadRunFromHistory(runId) {
    const entry = historyRuns.find((item) => item.id === runId);
    if (!entry) return;
    activeHistoryId = runId;
    latestPurchase = entry.purchase_response;
    input.value = entry.message;

    const stageState = deriveStageState(latestPurchase.trace || []);
    renderStageTracker(stageState, `History replay (${formatDateTime(entry.created_at)})`);
    renderAnalysis(latestPurchase);
    renderExecutionLog(latestPurchase.trace || []);
    renderHistoryList();
}

async function runPurchaseFlow(message, paymentMode) {
    const response = await fetch(`${API_BASE}/api/purchase`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            message,
            payment_mode: paymentMode,
        }),
    });

    const payload = await response.json();
    if (!response.ok) {
        const error = new Error(payload.detail || "Pipeline failed");
        error.status = response.status;
        error.path = "/api/purchase";
        throw error;
    }
    return payload;
}

async function confirmPaymentAction() {
    if (!latestPurchase || !latestPurchase.confirmation_payload) {
        throw new Error("No confirmation payload available.");
    }
    const payload = latestPurchase.confirmation_payload;
    const payment = await fetchJson(`${API_BASE}/api/purchase/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            amount_inr: payload.amount_inr,
            product_name: payload.product_name,
            upi_id: payload.upi_id || "demo@upi",
        }),
    });
    latestPurchase.payment = payment;
    renderAnalysis(latestPurchase);
    runStatus.insertAdjacentHTML(
        "beforeend",
        `<section class="dashboard-card"><h3>Payment Update</h3><p>${escapeHtml(payment.message || "Payment confirmation submitted.")}</p></section>`,
    );
}

async function refreshPaymentStatusAction() {
    if (!latestPurchase || !latestPurchase.payment || !latestPurchase.payment.order_id) {
        throw new Error("No order id available to refresh.");
    }
    const payment = await fetchJson(`${API_BASE}/api/purchase/status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            order_id: latestPurchase.payment.order_id,
        }),
    });
    latestPurchase.payment = payment;
    renderAnalysis(latestPurchase);
}

function setTab(tabName) {
    const demoActive = tabName === "demo";
    panelDemo.classList.toggle("hidden", !demoActive);
    panelConnections.classList.toggle("hidden", demoActive);
    tabDemo.classList.toggle("active", demoActive);
    tabConnections.classList.toggle("active", !demoActive);
}

async function fetchJson(url, options = {}) {
    const response = await fetch(url, options);
    const payload = await response.json();
    if (!response.ok) {
        const error = new Error(payload.detail || payload.message || "Request failed");
        error.status = response.status;
        error.path = (() => {
            try {
                return new URL(url, window.location.origin).pathname;
            } catch {
                return String(url);
            }
        })();
        throw error;
    }
    return payload;
}

function getSelectedSources() {
    return Array.from(document.querySelectorAll('input[name="source"]:checked')).map((node) => node.value);
}

function setSelectedSources(sources) {
    const selected = new Set(sources || []);
    document.querySelectorAll('input[name="source"]').forEach((node) => {
        node.checked = selected.has(node.value);
    });
}

function renderConnectionStatus(connectionData, testData = null) {
    const cards = (connectionData.sources || []).map((item) => {
        const sourceResult = testData && testData.by_source ? testData.by_source[item.source] : null;
        return `
            <article class="source-pill">
                <h4>${escapeHtml(item.source.toUpperCase())}</h4>
                <p class="meta">Enabled: ${item.enabled ? "Yes" : "No"}</p>
                <p class="meta">Status: ${escapeHtml(item.status)}</p>
                ${sourceResult !== null && sourceResult !== undefined ? `<p class="meta">Live products: ${sourceResult}</p>` : ""}
            </article>
        `;
    });

    connectionStatusEl.innerHTML = `
        <p><strong>Dynamic Search:</strong> ${connectionData.dynamic_search_enabled ? "ON" : "OFF"}</p>
        <p><strong>SerpAPI Key:</strong> ${connectionData.serpapi_key_configured ? escapeHtml(connectionData.serpapi_key_masked) : "Not configured"}</p>
        ${testData ? `<p><strong>Test Result:</strong> ${escapeHtml(testData.message)} (total: ${testData.results_found || 0})</p>` : ""}
        <div class="status-grid">${cards.join("")}</div>
    `;
}

async function loadConnections() {
    const data = await fetchJson(`${API_BASE}/api/connections`);
    dynamicSearchEnabled.checked = !!data.dynamic_search_enabled;
    if (data.serpapi_key_configured) {
        serpapiKeyInput.placeholder = `Configured: ${data.serpapi_key_masked}`;
    } else {
        serpapiKeyInput.placeholder = "Paste SERPAPI_API_KEY";
    }
    setSelectedSources((data.sources || []).filter((item) => item.enabled).map((item) => item.source));
    renderConnectionStatus(data);
}

async function saveConnections() {
    const payload = {
        serpapi_api_key: serpapiKeyInput.value.trim(),
        dynamic_search_enabled: dynamicSearchEnabled.checked,
        sources: getSelectedSources(),
    };

    const data = await fetchJson(`${API_BASE}/api/connections`, {
        method: "PUT",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
    });

    if (payload.serpapi_api_key) {
        serpapiKeyInput.value = "";
    }
    renderConnectionStatus(data);
}

async function testConnections() {
    const data = await fetchJson(`${API_BASE}/api/connections/test`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            query: "best mobile phone under 15000 in india",
            budget_inr: 15000,
        }),
    });
    const current = await fetchJson(`${API_BASE}/api/connections`);
    renderConnectionStatus(current, data);
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = input.value.trim();
    if (!message) return;

    runBtn.disabled = true;
    runBtn.textContent = "Running...";
    const paymentMode = getSelectedPaymentMode();
    analysisView.classList.add("hidden");
    analysisView.innerHTML = "";
    activeHistoryId = null;

    const stageState = deriveStageState([]);
    stageState.intent = { status: "running", message: `Understanding request: "${message}"` };
    renderStageTracker(stageState, "Live pipeline");

    try {
        const result = await runPurchaseFlow(message, paymentMode);
        latestPurchase = result;
        const liveState = deriveStageState([]);
        for (const step of result.trace || []) {
            liveState[step.stage] = {
                status: (step.status || "completed").toLowerCase(),
                message: step.message,
            };
            renderStageTracker(liveState, "Live pipeline");
            await sleep(160);
        }
        renderAnalysis(result);
        renderExecutionLog(result.trace || []);
        await loadChatHistory();
        if (historyRuns.length) {
            activeHistoryId = historyRuns[0].id;
            renderHistoryList();
        }
    } catch (error) {
        renderProgressOverview(deriveStageState([]), "Run failed");
        const routeHint =
            error && error.status === 404
                ? " API route missing on running backend. Restart backend from latest code."
                : "";
        runStatus.innerHTML = `
            <section class="dashboard-card error-card">
                <h3>Pipeline Failed</h3>
                <p>${escapeHtml(error.message)}${escapeHtml(routeHint)}</p>
            </section>
        `;
    } finally {
        runBtn.disabled = false;
        runBtn.textContent = "Run Agent";
    }
});

analysisView.addEventListener("click", async (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) return;
    const action = target.getAttribute("data-action");
    if (!action) return;

    target.setAttribute("disabled", "true");
    try {
        if (action === "confirm-payment") {
            await confirmPaymentAction();
        } else if (action === "refresh-payment") {
            await refreshPaymentStatusAction();
        }
    } catch (error) {
        runStatus.insertAdjacentHTML(
            "beforeend",
            `<section class="dashboard-card error-card"><h3>Payment Action Failed</h3><p>${escapeHtml(error.message || "Unknown error")}</p></section>`,
        );
    } finally {
        target.removeAttribute("disabled");
    }
});

historyList.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) return;
    const button = target.closest("button[data-history-id]");
    if (!button) return;
    const runId = button.getAttribute("data-history-id");
    if (!runId) return;
    loadRunFromHistory(runId);
});

refreshHistoryBtn.addEventListener("click", async () => {
    refreshHistoryBtn.disabled = true;
    refreshHistoryBtn.textContent = "Refreshing...";
    try {
        await loadChatHistory();
    } catch (error) {
        historyList.innerHTML = `<p class="meta">History load failed: ${escapeHtml(error.message)}</p>`;
    } finally {
        refreshHistoryBtn.disabled = false;
        refreshHistoryBtn.textContent = "Refresh";
    }
});

clearHistoryBtn.addEventListener("click", async () => {
    clearHistoryBtn.disabled = true;
    clearHistoryBtn.textContent = "Clearing...";
    try {
        await clearChatHistory();
        runStatus.innerHTML = "";
        analysisView.classList.add("hidden");
        analysisView.innerHTML = "";
        progressOverview.innerHTML = "";
    } catch (error) {
        historyList.innerHTML = `<p class="meta">History clear failed: ${escapeHtml(error.message)}</p>`;
    } finally {
        clearHistoryBtn.disabled = false;
        clearHistoryBtn.textContent = "Clear";
    }
});

tabDemo.addEventListener("click", () => setTab("demo"));
tabConnections.addEventListener("click", async () => {
    setTab("connections");
    try {
        await loadConnections();
    } catch (error) {
        connectionStatusEl.innerHTML = `<p class="meta">Failed to load connections: ${escapeHtml(error.message)}</p>`;
    }
});

connectionsForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    saveConnectionsBtn.disabled = true;
    saveConnectionsBtn.textContent = "Saving...";
    try {
        await saveConnections();
    } catch (error) {
        connectionStatusEl.innerHTML = `<p class="meta">Save failed: ${escapeHtml(error.message)}</p>`;
    } finally {
        saveConnectionsBtn.disabled = false;
        saveConnectionsBtn.textContent = "Save Connections";
    }
});

testConnectionsBtn.addEventListener("click", async () => {
    testConnectionsBtn.disabled = true;
    testConnectionsBtn.textContent = "Testing...";
    try {
        await testConnections();
    } catch (error) {
        connectionStatusEl.innerHTML = `<p class="meta">Test failed: ${escapeHtml(error.message)}</p>`;
    } finally {
        testConnectionsBtn.disabled = false;
        testConnectionsBtn.textContent = "Test Connection";
    }
});

reloadConnectionsBtn.addEventListener("click", async () => {
    reloadConnectionsBtn.disabled = true;
    reloadConnectionsBtn.textContent = "Reloading...";
    try {
        await loadConnections();
    } catch (error) {
        connectionStatusEl.innerHTML = `<p class="meta">Reload failed: ${escapeHtml(error.message)}</p>`;
    } finally {
        reloadConnectionsBtn.disabled = false;
        reloadConnectionsBtn.textContent = "Reload Status";
    }
});

toggleKeyVisibility.addEventListener("click", () => {
    const isPassword = serpapiKeyInput.type === "password";
    serpapiKeyInput.type = isPassword ? "text" : "password";
    toggleKeyVisibility.textContent = isPassword ? "Hide" : "Show";
});

loadConnections().catch(() => {});
loadChatHistory().catch((error) => {
    const hint =
        error && error.status === 404
            ? " /api/chat/history is not available on the running backend. Restart backend to load latest routes."
            : "";
    historyList.innerHTML = `<p class="meta">History unavailable: ${escapeHtml(error.message)}${escapeHtml(hint)}</p>`;
});

