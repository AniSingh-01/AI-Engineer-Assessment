// Global State
let anomaliesData = [];

document.addEventListener("DOMContentLoaded", () => {
    // Initial Load
    initDashboard();
    
    // Wire up event listeners
    document.getElementById("query-form").addEventListener("submit", handleQuerySubmit);
    document.getElementById("refresh-btn").addEventListener("click", initDashboard);
    document.getElementById("copy-sql-btn").addEventListener("click", copySqlToClipboard);
    
    // Anomaly search and filters
    document.getElementById("anomaly-search").addEventListener("input", renderAnomaliesTable);
    document.getElementById("anomaly-filter-type").addEventListener("change", renderAnomaliesTable);
    
    // Suggestion tags
    const suggestionTags = document.querySelectorAll(".suggestion-tag");
    suggestionTags.forEach(tag => {
        tag.addEventListener("click", (e) => {
            const queryText = e.target.textContent;
            const queryInput = document.getElementById("query-input");
            queryInput.value = queryText;
            // Focus and trigger form submit
            queryInput.focus();
            document.getElementById("query-form").requestSubmit();
        });
    });
});

async function initDashboard() {
    console.log("[Dashboard] Initializing data fetches...");
    showPageLoading(true);
    
    try {
        await Promise.all([
            fetchHealthStatus(),
            fetchSystemMetrics(),
            fetchAnomalies()
        ]);
    } catch (error) {
        console.error("[Dashboard] Error initializing dashboard:", error);
    } finally {
        showPageLoading(false);
    }
}

function showPageLoading(isLoading) {
    const refreshBtn = document.getElementById("refresh-btn");
    if (isLoading) {
        refreshBtn.setAttribute("disabled", "true");
        refreshBtn.innerHTML = `
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" class="loader animate-spin"></svg>
            Syncing...
        `;
    } else {
        refreshBtn.removeAttribute("disabled");
        refreshBtn.innerHTML = `
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"/></svg>
            Refresh
        `;
    }
}

// 1. Fetch Health Status
async function fetchHealthStatus() {
    const llmBadge = document.getElementById("llm-badge");
    const dbBadge = document.getElementById("db-badge");
    
    try {
        const response = await fetch("/health");
        if (!response.ok) throw new Error("Health check failed");
        
        const data = await response.json();
        
        // Update LLM Badge
        llmBadge.textContent = data.llm_configuration.status;
        if (data.llm_configuration.status.includes("Active (Gemini)")) {
            llmBadge.className = "badge badge-success";
        } else {
            llmBadge.className = "badge badge-warning";
        }
        
        // Update DB Badge
        dbBadge.textContent = data.database.status;
        if (data.database.status === "Connected & Healthy") {
            dbBadge.className = "badge badge-success";
        } else {
            dbBadge.className = "badge badge-danger";
        }
        
    } catch (error) {
        console.error("Error fetching health status:", error);
        llmBadge.textContent = "Offline/Unresponsive";
        llmBadge.className = "badge badge-danger";
        dbBadge.textContent = "Offline/Unresponsive";
        dbBadge.className = "badge badge-danger";
    }
}

// 2. Fetch System Metrics
async function fetchSystemMetrics() {
    try {
        const response = await fetch("/api/metrics");
        if (!response.ok) throw new Error("Failed to load metrics");
        
        const data = await response.json();
        
        // Update KPI values
        document.getElementById("kpi-total-val").textContent = data.total_tickets.toLocaleString();
        
        // Resolution rate computation
        const resolved = data.status_counts.resolved || 0;
        const total = data.total_tickets || 0;
        const rate = total > 0 ? (resolved / total) * 100 : 0;
        document.getElementById("kpi-resolved-val").textContent = `${rate.toFixed(1)}%`;
        document.getElementById("kpi-resolved-sub").textContent = `${resolved} resolved / ${data.status_counts.open + data.status_counts.escalated} active`;
        
        // Avg Rating
        document.getElementById("kpi-rating-val").textContent = `${data.avg_customer_rating} ★`;
        
        // Anomaly Count
        document.getElementById("kpi-anomalies-val").textContent = data.anomalies_count;
        document.getElementById("anomalies-count-tag").textContent = `${data.anomalies_count} Flagged`;
        
    } catch (error) {
        console.error("Error fetching metrics:", error);
        document.getElementById("kpi-total-val").textContent = "Error";
        document.getElementById("kpi-resolved-val").textContent = "Error";
        document.getElementById("kpi-rating-val").textContent = "Error";
        document.getElementById("kpi-anomalies-val").textContent = "Error";
    }
}

// 3. Fetch Anomalies
async function fetchAnomalies() {
    try {
        const response = await fetch("/api/anomalies");
        if (!response.ok) throw new Error("Failed to load anomalies");
        
        anomaliesData = await response.json();
        renderAnomaliesTable();
        
    } catch (error) {
        console.error("Error fetching anomalies:", error);
        const tbody = document.getElementById("anomalies-tbody");
        tbody.innerHTML = `
            <tr>
                <td colspan="4" class="text-center text-coral py-8">Error loading anomalies registry. Check backend logs.</td>
            </tr>
        `;
    }
}

// Render Anomalies Table with Search and Type Filter
function renderAnomaliesTable() {
    const tbody = document.getElementById("anomalies-tbody");
    const searchVal = document.getElementById("anomaly-search").value.toLowerCase();
    const typeFilter = document.getElementById("anomaly-filter-type").value;
    
    // Filter data
    const filtered = anomaliesData.filter(anom => {
        const matchesSearch = 
            anom.ticket_id.toLowerCase().includes(searchVal) ||
            anom.anomaly_reason.toLowerCase().includes(searchVal) ||
            anom.category.toLowerCase().includes(searchVal) ||
            (anom.agent_id && anom.agent_id.toLowerCase().includes(searchVal));
            
        // Match type
        let matchesType = false;
        if (typeFilter === "all") {
            matchesType = true;
        } else {
            // Type might contain comma-separated types, check if filter matches any
            matchesType = anom.anomaly_type.includes(typeFilter);
        }
        
        return matchesSearch && matchesType;
    });
    
    // Render list
    if (filtered.length === 0) {
        tbody.innerHTML = `
            <tr>
                <td colspan="4" class="text-center text-muted py-8">No anomalies found matching filters.</td>
            </tr>
        `;
        return;
    }
    
    tbody.innerHTML = filtered.map(anom => {
        // Build prio badge
        const prio = anom.priority || "Low";
        const prioClass = `prio-${prio.toLowerCase()}`;
        
        // Build anomaly types layout
        const types = anom.anomaly_type.split(', ');
        const typePills = types.map(t => {
            let cls = 'type-stat';
            if (t.includes('SLA')) cls = 'type-sla';
            if (t.includes('Response')) cls = 'type-delay';
            return `<span class="anomaly-type-pill ${cls}">${t}</span>`;
        }).join(' ');

        return `
            <tr>
                <td>
                    <div style="font-weight: 700; color: #818cf8;">${anom.ticket_id}</div>
                    <div class="ticket-meta-detail">Created: ${formatDateString(anom.created_at)}</div>
                </td>
                <td>
                    <span class="ticket-prio-badge ${prioClass}">${prio}</span>
                    <div class="ticket-meta-detail" style="margin-top:4px;">Status: <strong>${anom.status}</strong></div>
                </td>
                <td>
                    <div>${anom.category}</div>
                    <div class="ticket-meta-detail">Agent: ${anom.agent_id || "Unassigned"}</div>
                </td>
                <td>
                    <div>${typePills}</div>
                    <div class="anomaly-desc">${anom.anomaly_reason}</div>
                    <div class="ticket-meta-detail" style="font-style: italic;">"${anom.issue_summary}"</div>
                </td>
            </tr>
        `;
    }).join('');
}

// 4. Handle NL Query Form Submit
async function handleQuerySubmit(e) {
    e.preventDefault();
    
    const queryInput = document.getElementById("query-input");
    const queryText = queryInput.value.strip ? queryInput.value.strip() : queryInput.value;
    if (!queryText) return;
    
    // Elements UI states
    const submitBtn = document.getElementById("submit-btn");
    const btnText = document.getElementById("btn-text");
    const btnLoader = document.getElementById("btn-loader");
    const errorBox = document.getElementById("query-error");
    const displayBox = document.getElementById("results-display");
    
    btnText.textContent = "Processing...";
    btnLoader.classList.remove("hidden");
    submitBtn.setAttribute("disabled", "true");
    errorBox.classList.add("hidden");
    
    try {
        const response = await fetch("/api/query", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ query: queryText })
        });
        
        if (!response.ok) {
            const errData = await response.json();
            throw new Error(errData.detail || "Server failed to process query.");
        }
        
        const data = await response.json();
        
        // Show result display
        displayBox.classList.remove("hidden");
        
        // Conversational summary
        document.getElementById("query-answer").textContent = data.answer;
        
        // Generated SQL
        document.getElementById("query-sql").textContent = data.sql;
        
        // Render raw results table
        renderResultsTable(data.results);
        
    } catch (err) {
        console.error("Query submit error:", err);
        errorBox.textContent = `Query Execution Failed: ${err.message}`;
        errorBox.classList.remove("hidden");
        displayBox.classList.add("hidden");
    } finally {
        btnText.textContent = "Execute AI Query";
        btnLoader.classList.add("hidden");
        submitBtn.removeAttribute("disabled");
    }
}

// Render Results Grid Table
function renderResultsTable(results) {
    const theadRow = document.getElementById("result-thead-row");
    const tbody = document.getElementById("result-tbody");
    const countMeta = document.getElementById("result-count");
    
    theadRow.innerHTML = "";
    tbody.innerHTML = "";
    
    if (!results || results.length === 0) {
        countMeta.textContent = "0 rows returned";
        theadRow.innerHTML = "<th>Result</th>";
        tbody.innerHTML = `<tr><td class="text-center text-muted">No data returned by query.</td></tr>`;
        return;
    }
    
    countMeta.textContent = `${results.length} row${results.length > 1 ? 's' : ''} returned`;
    
    // Extract column keys from first object
    const columns = Object.keys(results[0]);
    
    // Render headers
    theadRow.innerHTML = columns.map(col => `<th>${col}</th>`).join('');
    
    // Render rows (limit to 100 rows in display to keep dashboard performant)
    const displayRows = results.slice(0, 100);
    tbody.innerHTML = displayRows.map(row => {
        return `
            <tr>
                ${columns.map(col => {
                    const val = row[col];
                    if (val === null || val === undefined) {
                        return `<td class="text-muted">null</td>`;
                    }
                    if (typeof val === 'number' && !Number.isInteger(val)) {
                        return `<td>${val.toFixed(2)}</td>`;
                    }
                    return `<td>${escapeHtml(String(val))}</td>`;
                }).join('')}
            </tr>
        `;
    }).join('');
    
    if (results.length > 100) {
        tbody.innerHTML += `
            <tr>
                <td colspan="${columns.length}" class="text-center text-muted" style="font-style: italic;">
                    Showing first 100 rows. ${results.length - 100} more rows truncated.
                </td>
            </tr>
        `;
    }
}

// Helpers
function formatDateString(dateStr) {
    if (!dateStr) return "";
    // YYYY-MM-DD HH:MM:SS to nicer display
    try {
        const parts = dateStr.split(" ");
        return parts[0]; // Just return date part for brevity in tables
    } catch {
        return dateStr;
    }
}

function copySqlToClipboard() {
    const sqlText = document.getElementById("query-sql").textContent;
    if (!sqlText) return;
    
    navigator.clipboard.writeText(sqlText).then(() => {
        const btn = document.getElementById("copy-sql-btn");
        const originalText = btn.textContent;
        btn.textContent = "Copied!";
        btn.style.color = "#34d399";
        setTimeout(() => {
            btn.textContent = originalText;
            btn.style.color = "";
        }, 1500);
    }).catch(err => {
        console.error("Could not copy SQL:", err);
    });
}

function escapeHtml(str) {
    return str
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}
