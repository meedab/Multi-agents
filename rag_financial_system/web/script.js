// --- TOAST SYSTEM ---
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    const icon = type === 'success' ? 'check-circle' : (type === 'error' ? 'exclamation-circle' : 'info-circle');
    toast.innerHTML = `<i class="fas fa-${icon}"></i> <span>${message}</span>`;
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        setTimeout(() => toast.remove(), 500);
    }, 4000);
}

// --- PRINT TO PDF ---
function printAnalysis() {
    const panel = document.getElementById('analytics-panel');
    if (panel.classList.contains('hidden')) {
        showToast("Open an analysis first to export it.", "error");
        return;
    }
    window.print();
}

// Attach to export button (using a more specific selector if needed)
document.addEventListener('DOMContentLoaded', () => {
    // We already have CSV export on one button. 
    // Let's add PDF export to the action button with the PDF icon if it exists or create one.
});
let conversationMemory = [];
const chatHistory = document.getElementById('chat-history');
const askForm = document.getElementById('ask-form');
const questionInput = document.getElementById('question');

// --- NAVIGATION ---
function switchTab(tabId) {
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));

    document.getElementById(`${tabId}-tab`).classList.add('active');

    // Find the button by its onclick attribute or text
    const buttons = document.querySelectorAll('.nav-btn');
    buttons.forEach(btn => {
        if (btn.getAttribute('onclick') && btn.getAttribute('onclick').includes(tabId)) {
            btn.classList.add('active');
        }
    });

    if (tabId === 'library') loadLibrary();
    if (tabId === 'compare') loadComparisonOptions();
    if (tabId === 'ask') loadChatDocumentOptions();
}

async function loadChatDocumentOptions() {
    try {
        const response = await fetch('/library');
        const docs = await response.json();
        const sel = document.getElementById('active-document-select');
        if (!sel) return;

        const currentVal = sel.value;
        sel.innerHTML = '<option value="">Select a document to start analysis...</option>';
        docs.forEach(doc => {
            if (doc.status === 'ingested') {
                const opt = document.createElement('option');
                opt.value = doc.id;
                opt.textContent = `${doc.company_name} - ${doc.fiscal_year} (${doc.filename})`;
                sel.appendChild(opt);
            }
        });
        sel.value = currentVal;
    } catch (e) {
        console.error("Failed to load chat doc options", e);
    }
}

async function loadComparisonOptions() {
    try {
        const response = await fetch('/library');
        const docs = await response.json();
        const sel1 = document.getElementById('compare-doc-1');
        const sel2 = document.getElementById('compare-doc-2');

        const options = docs.map(d => `<option value='${JSON.stringify({ company_name: d.company_name, fiscal_year: d.fiscal_year })}'>${d.company_name} (${d.fiscal_year}) - ${d.filename}</option>`).join('');
        const defaultOpt = `<option value="">Select Document...</option>`;

        sel1.innerHTML = defaultOpt + options;
        sel2.innerHTML = defaultOpt + options;
    } catch (e) {
        console.error("Failed to load options", e);
    }
}

async function runComparison() {
    const doc1 = document.getElementById('compare-doc-1').value;
    const doc2 = document.getElementById('compare-doc-2').value;
    const q = document.getElementById('compare-question').value.trim();
    const btn = document.getElementById('compare-run-btn');
    const resultBox = document.getElementById('comparison-result');
    const resultText = document.getElementById('comparison-text');

    if (!doc1 || !doc2 || !q) {
        alert("Please select two documents and enter a comparative question.");
        return;
    }

    btn.disabled = true;
    btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Analyzing Documents...';
    resultBox.classList.remove('hidden');
    resultText.innerHTML = '<div class="typing-indicator"><span></span><span></span><span></span></div>';

    try {
        const response = await fetch('/compare', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                question: q,
                doc1: JSON.parse(doc1),
                doc2: JSON.parse(doc2)
            })
        });

        const data = await response.json();
        if (response.ok) {
            resultText.innerHTML = marked.parse(data.analysis);
        } else {
            resultText.textContent = "Error: " + (data.detail || "Analysis failed");
        }
    } catch (e) {
        resultText.textContent = "Network Error: " + e.message;
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<i class="fas fa-microscope"></i> Generate Side-by-Side Analysis';
    }
}

// --- CHAT LOGIC ---
questionInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        askForm.dispatchEvent(new Event('submit'));
    }
});

// Auto-resize textarea
questionInput.addEventListener('input', function () {
    this.style.height = 'auto';
    this.style.height = (this.scrollHeight) + 'px';
});

askForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const docSelect = document.getElementById('active-document-select');
    const docId = docSelect ? docSelect.value : null;

    if (!docId) {
        showToast("Please select a document context above before asking.", "error");
        return;
    }

    const question = questionInput.value.trim();
    if (!question) return;

    appendMessage('user', question);
    questionInput.value = '';
    questionInput.style.height = 'auto';

    const typingBubble = appendMessage('assistant', '<div class="typing-indicator"><span></span><span></span><span></span></div>');

    try {
        const response = await fetch('/ask/stream', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                question: question,
                document_id: docId,
                history: conversationMemory
            })
        });

        if (response.status === 202) {
            // Pipeline initializing on server - inform user and retry shortly
            typingBubble.innerHTML = `<div style="color:var(--muted)">Server is initializing the AI pipeline. Retrying in 3s...</div>`;
            setTimeout(() => {
                askForm.dispatchEvent(new Event('submit'));
            }, 3000);
            return;
        }
        if (response.status === 503) {
            // Server-side pipeline error
            let errText = 'Server unavailable';
            try {
                const payload = await response.json();
                errText = payload.error || payload.message || errText;
            } catch (e) {}
            typingBubble.innerHTML = `<div style="color:var(--danger)"><i class="fas fa-exclamation-triangle"></i> ${errText}</div>`;
            return;
        }
        if (!response.ok) throw new Error("Stream failed");

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let fullText = "";

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            const chunk = decoder.decode(value, { stream: true });
            fullText += chunk;

            // Extraction active de la réponse pour affichage progressif
            if (fullText.includes('"answer": "')) {
                let rawAns = fullText.split('"answer": "')[1]?.split('",')[0];
                if (rawAns) {
                    // Nettoyage basique des caractères d'échappement JSON
                    let cleanText = rawAns.replace(/\\n/g, '\n').replace(/\\"/g, '"');
                    typingBubble.innerHTML = marked.parse(cleanText);
                }
            }
        }

        const data = JSON.parse(fullText);

        if (data.answer) {
            typingBubble.innerHTML = marked.parse(data.answer);

            // Visual Evidence in Bubble
            const images = data.sources ? data.sources.filter(s => s.image_url) : [];
            if (images.length > 0) {
                const gallery = document.createElement('div');
                gallery.className = 'bubble-gallery';
                gallery.innerHTML = '<p class="gallery-title"><i class="fas fa-images"></i> Visual Proofs Found:</p>';
                const grid = document.createElement('div');
                grid.className = 'mini-gallery-grid';
                images.slice(0, 3).forEach(img => {
                    const card = document.createElement('div');
                    card.className = 'mini-img-card';
                    card.innerHTML = `<img src="${img.image_url}" onclick="window.open('${img.image_url}', '_blank')"><span>Page ${img.page}</span>`;
                    grid.appendChild(card);
                });
                gallery.appendChild(grid);
                typingBubble.appendChild(gallery);
            }

            // Sync memory
            conversationMemory.push({ role: "user", content: question });
            conversationMemory.push({ role: "assistant", content: data.answer });
            if (conversationMemory.length > 10) conversationMemory = conversationMemory.slice(-10);

            // Action Button
            const btn = document.createElement('button');
            btn.className = 'analysis-btn-fancy';
            btn.innerHTML = '<i class="fas fa-bolt"></i> Explore Full Analytical Deep Dive';
            btn.onclick = () => {
                updateAnalytics(data);
                const panel = document.getElementById('analytics-panel');
                panel.classList.remove('hidden');
                panel.style.display = 'flex'; // Ensure flex for proper layout
            };
            typingBubble.appendChild(btn);
            showToast("Analysis Complete: Strategic Insights generated.", "success");
            updateSuggested(data.suggested_questions);
        } else {
            typingBubble.innerHTML = `<div style="color:var(--danger)"><i class="fas fa-exclamation-triangle"></i> Error: ${data.detail || "System timeout"}</div>`;
        }
    } catch (error) {
        typingBubble.innerHTML = `<div style="color:var(--danger)"><i class="fas fa-wifi"></i> Network error: ${error.message}</div>`;
    }
    chatHistory.scrollTo({ top: chatHistory.scrollHeight, behavior: 'smooth' });
});

function appendMessage(role, content) {
    const div = document.createElement('div');
    div.className = `message ${role}`;
    div.innerHTML = `
        <div class="avatar"><i class="fas fa-${role === 'user' ? 'user-ninja' : 'robot'}"></i></div>
        <div class="bubble">${content}</div>
    `;
    chatHistory.appendChild(div);
    chatHistory.scrollTo({ top: chatHistory.scrollHeight, behavior: 'smooth' });
    return div.querySelector('.bubble');
}

// --- LIBRARY LOGIC ---
async function loadLibrary() {
    const tbody = document.getElementById('library-table-body');
    tbody.innerHTML = '<tr><td colspan="5" style="text-align:center; padding:50px; opacity:0.5;">Synchronizing with Vector Store...</td></tr>';

    try {
        const response = await fetch('/library');
        const docs = await response.json();

        tbody.innerHTML = '';
        if (docs.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" style="text-align:center; padding:50px; opacity:0.5;">No document index found. Start by ingesting a PDF.</td></tr>';
            return;
        }

        docs.forEach(doc => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><strong style="color:white;">${doc.filename}</strong></td>
                <td><span style="background:rgba(255,255,255,0.05); padding:4px 10px; border-radius:6px;">${doc.company_name}</span></td>
                <td><span style="color:var(--primary); font-weight:700;">${doc.fiscal_year}</span></td>
                <td><span class="status-tag">${doc.status}</span></td>
                <td>
                    <div style="display:flex; gap:10px;">
                        <button class="action-btn" onclick="deleteDoc(${doc.id})" title="Delete Instance" style="color:var(--danger); border-color:rgba(248,113,113,0.3);"><i class="fas fa-trash-alt"></i></button>
                        <button class="action-btn" onclick="askAboutDoc('${doc.company_name}', '${doc.fiscal_year}')" title="Analyze this document"><i class="fas fa-magnifying-glass-chart"></i></button>
                    </div>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center; color:var(--danger); padding:50px;">Failed to reach the database engine.</td></tr>';
    }
}

async function deleteDoc(id) {
    if (!confirm("CRITICAL ACTION: This will purge all vectors and assets related to this document. Continue?")) return;
    try {
        const resp = await fetch('/library/delete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id })
        });
        if (resp.ok) {
            showToast("Document successfully removed from ecosystem.", "success");
            loadLibrary();
        }
    } catch (e) { showToast("Purge sequence failed.", "error"); }
}

function askAboutDoc(company, year) {
    switchTab('ask');
    questionInput.value = `Perform a comprehensive financial analysis of ${company} for fiscal year ${year}.`;
    askForm.dispatchEvent(new Event('submit'));
}

// --- UPLOAD LOGIC ---
const uploadForm = document.getElementById('upload-form');
uploadForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = document.getElementById('upload-btn');
    const status = document.getElementById('upload-status');
    const msg = document.getElementById('status-message');
    const percentText = document.getElementById('progress-percent');
    const progFill = document.getElementById('progress-fill');

    const fileInput = document.getElementById('pdf-file');
    if (!fileInput.files[0]) {
        showToast("Access Denied: Please select a valid PDF file.", "error");
        return;
    }

    const formData = new FormData();
    formData.append('file', fileInput.files[0]);
    formData.append('company_name', document.getElementById('company-name').value);
    formData.append('fiscal_year', document.getElementById('fiscal-year').value);

    btn.disabled = true;
    btn.style.opacity = '0.5';
    status.classList.remove('hidden');
    msg.textContent = "Initiating Pipeline...";
    percentText.textContent = "0%";
    progFill.style.width = "0%";

    try {
        const response = await fetch('/upload', { method: 'POST', body: formData });
        const startData = await response.json();

        if (response.ok) {
            const docId = startData.document_id;

            // Poll for progress
            const pollInterval = setInterval(async () => {
                const statusResp = await fetch(`/upload/status/${docId}`);
                const statusData = await statusResp.json();

                const prog = statusData.progress || 0;
                progFill.style.width = `${prog}%`;
                percentText.textContent = `${prog}%`;
                msg.textContent = statusData.status || "Processing...";

                if (prog >= 100 || statusData.status === 'ingested' || statusData.status === 'failed') {
                    clearInterval(pollInterval);
                    if (statusData.status === 'failed') {
                        showToast("Ingestion Pipeline failed.", "error");
                    } else {
                        showToast(`Pipeline Complete! Document indexed successfully.`, "success");
                        setTimeout(() => {
                            status.classList.add('hidden');
                            switchTab('library');
                            btn.disabled = false;
                            btn.style.opacity = '1';
                            uploadForm.reset();
                        }, 2000);
                    }
                }
            }, 1500);
        } else {
            showToast(`Initial Handshake failed: ${startData.detail}`, "error");
            btn.disabled = false;
            btn.style.opacity = '1';
        }
    } catch (error) {
        showToast("Kernel Connection Error: " + error.message, "error");
        btn.disabled = false;
        btn.style.opacity = '1';
    }
});

function toggleAnalytics() {
    const panel = document.getElementById('analytics-panel');
    panel.classList.toggle('hidden');
}

function updateAnalytics(data) {
    document.getElementById('reformulated-question').innerHTML = `<i class="fas fa-bullseye"></i> AI Goal: ${data.reformulated_question}`;
    document.getElementById('summary-text').innerHTML = marked.parse(data.summary || '');

    const calcSection = document.getElementById('calculations-section');
    const calcText = document.getElementById('calculations-text');
    if (data.calculations && (data.calculations.extractions || data.calculations.math_explanation)) {
        calcText.innerHTML = marked.parse(`**Data Points Found:** ${data.calculations.extractions}\n\n**Computation Step:** ${data.calculations.math_explanation}`);
        calcSection.style.display = 'block';
    } else {
        calcSection.style.display = 'none';
    }

    // --- CHART RENDERING ---
    const chartsSection = document.getElementById('charts-section');
    const chartsContainer = document.getElementById('charts-container');
    chartsContainer.innerHTML = '';

    if (data.charts && data.charts.length > 0) {
        chartsSection.classList.remove('hidden');
        data.charts.forEach((chartData, idx) => {
            const canvasWrapper = document.createElement('div');
            canvasWrapper.style.cssText = 'background:rgba(15,23,42,0.4); padding:20px; border-radius:16px; border:1px solid var(--border); margin-bottom: 2rem;';

            // Add title if present
            if (chartData.title) {
                const title = document.createElement('h4');
                title.style.cssText = "color:white; margin-bottom:1rem; text-align:center;";
                title.textContent = chartData.title;
                canvasWrapper.appendChild(title);
            }

            const canvas = document.createElement('canvas');
            canvas.id = `chart-${idx}`;
            canvasWrapper.appendChild(canvas);
            chartsContainer.appendChild(canvasWrapper);

            // Construct Datasets dynamically
            const datasets = chartData.datasets.map((ds, i) => ({
                label: ds.label,
                data: ds.values,
                backgroundColor: [
                    'rgba(56, 189, 248, 0.6)',
                    'rgba(129, 140, 248, 0.6)',
                    'rgba(52, 211, 153, 0.6)',
                    'rgba(248, 113, 113, 0.6)',
                    'rgba(251, 191, 36, 0.6)'
                ],
                borderColor: 'white',
                borderWidth: 1,
                tension: 0.3 // Smooth lines if line chart
            }));

            new Chart(canvas, {
                type: chartData.chart_type || 'bar',
                data: {
                    labels: chartData.labels,
                    datasets: datasets
                },
                options: {
                    responsive: true,
                    plugins: {
                        legend: { position: 'bottom', labels: { color: 'white' } },
                        title: { display: false }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            ticks: { color: 'rgba(255,255,255,0.7)' },
                            grid: { color: 'rgba(255,255,255,0.05)' }
                        },
                        x: {
                            ticks: { color: 'rgba(255,255,255,0.7)' },
                            grid: { display: false }
                        }
                    }
                }
            });
        });
    } else {
        chartsSection.classList.add('hidden');
    }

    const tablesSection = document.getElementById('tables-section');
    tablesSection.innerHTML = '';
    (data.tables || []).forEach(t => {
        const div = document.createElement('div');
        div.className = 'section-box';
        div.innerHTML = `<label><i class="fas fa-table"></i> ${t.title}</label><div class="markdown-content">${marked.parse(t.markdown)}</div>`;
        tablesSection.appendChild(div);
    });

    const insightsList = document.getElementById('insights-list');
    insightsList.innerHTML = (data.insights || []).map(i => `<li><i class="fas fa-arrow-right" style="color:var(--primary); font-size:0.7rem; margin-right:10px;"></i> ${i}</li>`).join('');

    // --- IMAGES SECTION (NEW) ---
    if (data.images && data.images.length > 0) {
        const existingImgSection = document.getElementById('report-images-section');
        let imgContainer;

        if (!existingImgSection) {
            const panelScroll = document.getElementById('analytics-panel').querySelector('.panel-scroll');
            const sec = document.createElement('div');
            sec.id = 'report-images-section';
            sec.className = 'section-box'; // Use standard section-box for consistency
            sec.innerHTML = '<label><i class="fas fa-image"></i> Extracted Figures</label><div class="gallery-grid" id="report-images-grid"></div>';

            // Insert before the last boxes (Insights/Sources)
            panelScroll.insertBefore(sec, document.getElementById('insights-list').closest('.section-box'));
            imgContainer = sec.querySelector('#report-images-grid');
        } else {
            existingImgSection.classList.remove('hidden');
            imgContainer = document.getElementById('report-images-grid');
        }

        imgContainer.innerHTML = '';
        data.images.forEach(img => {
            const card = document.createElement('div');
            card.className = 'report-img-card';
            card.innerHTML = `
                <div class="img-wrapper" onclick="window.open('${img.image_url}', '_blank')">
                    <img src="${img.image_url}" alt="Figure from Page ${img.page}">
                </div>
                <p><strong>Page ${img.page}</strong>: ${img.description || 'Figure extracted from document'}</p>
            `;
            imgContainer.appendChild(card);
        });
    } else {
        const existingImgSection = document.getElementById('report-images-section');
        if (existingImgSection) existingImgSection.classList.add('hidden');
    }

    const sourcesList = document.getElementById('sources-list');
    sourcesList.innerHTML = (data.sources || []).filter(s => s.image_url).map(s => `
        <div class="mini-img-card">
            <img src="${s.image_url}" onclick="window.open('${s.image_url}', '_blank')">
            <span>Pg. ${s.page}</span>
        </div>
    `).join('');

    if (sourcesList.innerHTML === '') {
        sourcesList.parentElement.style.display = 'none';
    } else {
        sourcesList.parentElement.style.display = 'block';
    }
}

function updateSuggested(questions) {
    const list = document.getElementById('suggested-list');
    const section = document.getElementById('suggested-section');
    list.innerHTML = (questions || []).map(q => `<span class="suggested-chip" onclick="submitSuggested('${q}')">${q}</span>`).join('');
    section.style.display = (questions && questions.length > 0) ? 'block' : 'none';
}

function submitSuggested(q) {
    questionInput.value = q;
    askForm.dispatchEvent(new Event('submit'));
}

// --- EXPORT TO CSV LOGIC ---
function exportTableToCSV(tableIndex) {
    const tables = document.querySelectorAll('#tables-section table');
    if (!tables[tableIndex]) return;

    let csv = [];
    const rows = tables[tableIndex].querySelectorAll("tr");
    for (const row of rows) {
        let cols = row.querySelectorAll("td, th");
        let rowData = Array.from(cols).map(c => `"${c.innerText.replace(/"/g, '""')}"`).join(",");
        csv.push(rowData);
    }

    const csvContent = "data:text/csv;charset=utf-8,\uFEFF" + csv.join("\n");
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `analyst_export_table_${tableIndex + 1}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}

document.getElementById('export-action-btn').onclick = () => {
    const tables = document.querySelectorAll('#tables-section table');
    if (tables.length === 0) {
        showToast("No quantitative tables available for export in this report.", "info");
        return;
    }
    tables.forEach((_, i) => exportTableToCSV(i));
    showToast("CSV Export initiated...", "success");
};

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    loadLibrary();
    loadChatDocumentOptions();
});
