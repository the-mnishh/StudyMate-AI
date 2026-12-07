/**
 * StudyMate AI — Client-side interactivity
 * Handles mobile sidebar toggle, AI Studio AJAX generation,
 * safe Markdown rendering, clipboard copy, download, and bookmarks.
 */

document.addEventListener("DOMContentLoaded", () => {
    // 1. Mobile Sidebar Toggle
    const menuBtn = document.getElementById("mobileMenuBtn");
    const sidebar = document.getElementById("appSidebar");
    if (menuBtn && sidebar) {
        menuBtn.addEventListener("click", () => {
            sidebar.classList.toggle("open");
        });
    }

    // 2. AI Studio Mode Switching & AJAX Submission
    const studioForm = document.getElementById("studioForm");
    if (studioForm) {
        initAiStudio(studioForm);
    }

    // 2b. Research Integrity Checker
    const researchForm = document.getElementById("researchForm");
    if (researchForm) {
        initResearchChecker(researchForm);
    }

    // 3. Render any pre-existing Markdown blocks (e.g., on History page)
    document.querySelectorAll(".js-markdown-render").forEach((el) => {
        const raw = el.getAttribute("data-raw") || el.textContent;
        el.innerHTML = renderSafeMarkdown(raw);
    });
});

/**
 * Convert simple Markdown text into safe HTML without external libraries.
 */
function renderSafeMarkdown(text) {
    if (!text) return "";
    // Escape HTML first to prevent XSS
    let escaped = text
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");

    const lines = escaped.split(/\r?\n/);
    let html = "";
    let inList = false;

    for (const line of lines) {
        const trimmed = line.trim();

        if (!trimmed) {
            if (inList) {
                html += "</ul>";
                inList = false;
            }
            continue;
        }

        if (trimmed.startsWith("#### ")) {
            if (inList) { html += "</ul>"; inList = false; }
            html += `<h4>${formatInline(trimmed.slice(5))}</h4>`;
        } else if (trimmed.startsWith("### ")) {
            if (inList) { html += "</ul>"; inList = false; }
            html += `<h3>${formatInline(trimmed.slice(4))}</h3>`;
        } else if (trimmed.startsWith("## ")) {
            if (inList) { html += "</ul>"; inList = false; }
            html += `<h3>${formatInline(trimmed.slice(3))}</h3>`;
        } else if (trimmed.startsWith("# ")) {
            if (inList) { html += "</ul>"; inList = false; }
            html += `<h2>${formatInline(trimmed.slice(2))}</h2>`;
        } else if (trimmed.startsWith("&gt; ")) {
            if (inList) { html += "</ul>"; inList = false; }
            html += `<blockquote>${formatInline(trimmed.slice(5))}</blockquote>`;
        } else if (/^[-*]\s+/.test(trimmed)) {
            if (!inList) {
                html += "<ul>";
                inList = true;
            }
            html += `<li>${formatInline(trimmed.replace(/^[-*]\s+/, ""))}</li>`;
        } else if (/^\d+\.\s+/.test(trimmed)) {
            if (!inList) {
                html += "<ul>";
                inList = true;
            }
            html += `<li><strong>${trimmed.match(/^\d+\./)[0]}</strong> ${formatInline(trimmed.replace(/^\d+\.\s+/, ""))}</li>`;
        } else {
            if (inList) { html += "</ul>"; inList = false; }
            html += `<p>${formatInline(trimmed)}</p>`;
        }
    }

    if (inList) html += "</ul>";
    return html;
}

function formatInline(str) {
    return str
        .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
        .replace(/`([^`]+)`/g, "<code>$1</code>");
}

function initAiStudio(form) {
    const modeInput = document.getElementById("featureTypeInput");
    const modeTabs = document.querySelectorAll(".mode-tab");
    const modeDesc = document.getElementById("modeDescription");
    const contentInput = document.getElementById("contentInput");
    const scheduleFields = document.getElementById("scheduleExtraFields");
    const generateBtn = document.getElementById("generateBtn");
    const generateBtnText = document.getElementById("generateBtnText");
    const generateSpinner = document.getElementById("generateSpinner");

    const outputBox = document.getElementById("aiOutputBox");
    const rawOutputHolder = document.getElementById("rawOutputHolder");
    const studioAlert = document.getElementById("studioAlert");
    const copyBtn = document.getElementById("copyOutputBtn");
    const clearBtn = document.getElementById("clearStudioBtn");
    const downloadBtn = document.getElementById("downloadOutputBtn");
    const bookmarkBtn = document.getElementById("bookmarkOutputBtn");

    let currentRecordId = bookmarkBtn ? bookmarkBtn.getAttribute("data-record-id") : "";

    function updateModeUI(mode) {
        modeInput.value = mode;
        modeTabs.forEach((tab) => {
            const isActive = tab.getAttribute("data-mode") === mode;
            tab.classList.toggle("active", isActive);
            if (isActive) {
                if (modeDesc) modeDesc.textContent = tab.getAttribute("data-desc") || "";
                if (contentInput) contentInput.placeholder = tab.getAttribute("data-placeholder") || "";
            }
        });
        if (scheduleFields) {
            scheduleFields.classList.toggle("hidden", mode !== "schedule");
        }
    }

    modeTabs.forEach((tab) => {
        tab.addEventListener("click", () => {
            updateModeUI(tab.getAttribute("data-mode"));
        });
    });

    // Initialize UI on load
    updateModeUI(modeInput.value || "notes");

    const attachmentInput = document.getElementById("attachmentInput");
    const clearAttachment = bindFileAttachment(
        "attachmentInput",
        "attachmentMeta",
        "attachmentName",
        "removeAttachmentBtn"
    );

    // AJAX Submit with Loading Indicator (supports optional file attachment via FormData)
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (studioAlert) studioAlert.classList.add("hidden");

        const typedContent = contentInput.value.trim();
        const hasFile = attachmentInput && attachmentInput.files && attachmentInput.files.length > 0;

        if (typedContent.length < 5 && !hasFile) {
            showStudioAlert("Please enter at least 5 characters of study material or attach a file.", "danger");
            return;
        }

        const formData = new FormData();
        formData.append("feature_type", modeInput.value);
        formData.append("subject", document.getElementById("subjectInput").value.trim() || "General");
        formData.append("difficulty_level", document.getElementById("difficultyInput").value);
        formData.append("content", typedContent);
        formData.append("days_available", document.getElementById("daysInput")?.value || "7");
        formData.append("hours_per_day", document.getElementById("hoursInput")?.value || "3");
        if (hasFile) {
            formData.append("attachment", attachmentInput.files[0]);
        }

        // Show loading state
        generateBtn.disabled = true;
        generateSpinner.classList.remove("hidden");
        generateBtnText.textContent = "Generating with Gemini AI...";

        try {
            const response = await fetch("/api/generate", {
                method: "POST",
                body: formData,
            });
            const data = await response.json();

            if (!response.ok || !data.success) {
                showStudioAlert(data.error || "Failed to generate AI response.", "danger");
                return;
            }

            rawOutputHolder.value = data.output;
            outputBox.innerHTML = renderSafeMarkdown(data.output);
            currentRecordId = data.record_id;

            if (bookmarkBtn) {
                bookmarkBtn.disabled = false;
                bookmarkBtn.setAttribute("data-record-id", String(currentRecordId));
                bookmarkBtn.textContent = "Save / Bookmark";
            }

            const modeNotice = data.is_demo
                ? "Generated in Demo Mode and logged to History."
                : `Generated using ${data.model} and saved to History!`;
            showStudioAlert(modeNotice, data.is_demo ? "warning" : "success");
        } catch (err) {
            showStudioAlert("Network error while contacting the server. Please try again.", "danger");
        } finally {
            generateBtn.disabled = false;
            generateSpinner.classList.add("hidden");
            generateBtnText.textContent = "Generate with Gemini AI";
        }
    });

    function showStudioAlert(message, type) {
        if (!studioAlert) return;
        studioAlert.className = `alert alert-${type}`;
        studioAlert.textContent = message;
        studioAlert.classList.remove("hidden");
    }

    if (copyBtn) {
        copyBtn.addEventListener("click", async () => {
            const text = rawOutputHolder.value;
            if (!text) return;
            try {
                await navigator.clipboard.writeText(text);
                const old = copyBtn.textContent;
                copyBtn.textContent = "Copied!";
                setTimeout(() => (copyBtn.textContent = old), 1600);
            } catch {
                showStudioAlert("Could not copy automatically. Please select and copy manually.", "warning");
            }
        });
    }

    if (downloadBtn) {
        downloadBtn.addEventListener("click", () => {
            const text = rawOutputHolder.value;
            if (!text) return;
            const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `studymate_${modeInput.value || "notes"}.txt`;
            a.click();
            URL.revokeObjectURL(url);
        });
    }

    if (clearBtn) {
        clearBtn.addEventListener("click", () => {
            contentInput.value = "";
            rawOutputHolder.value = "";
            clearAttachment();
            outputBox.innerHTML = '<p style="color: #64748b;">Your AI-generated study material will appear here.</p>';
            if (studioAlert) studioAlert.classList.add("hidden");
        });
    }

    if (bookmarkBtn) {
        bookmarkBtn.addEventListener("click", async () => {
            if (!currentRecordId) return;
            const res = await fetch(`/api/record/${currentRecordId}/bookmark`, { method: "POST" });
            const data = await res.json();
            if (data.success) {
                bookmarkBtn.textContent = data.is_bookmarked ? "Bookmarked ★" : "Save / Bookmark";
            }
        });
    }
}

/**
 * Shared helper to show/clear selected file name for attachment inputs.
 */
function bindFileAttachment(inputId, metaId, nameId, removeBtnId) {
    const input = document.getElementById(inputId);
    const meta = document.getElementById(metaId);
    const nameEl = document.getElementById(nameId);
    const removeBtn = document.getElementById(removeBtnId);

    function reset() {
        if (input) input.value = "";
        if (meta) meta.classList.add("hidden");
        if (nameEl) nameEl.textContent = "";
    }

    if (input) {
        input.addEventListener("change", () => {
            if (input.files && input.files.length > 0) {
                const f = input.files[0];
                const sizeKb = Math.max(1, Math.round(f.size / 1024));
                if (nameEl) nameEl.textContent = `${f.name} (${sizeKb} KB)`;
                if (meta) meta.classList.remove("hidden");
            } else {
                reset();
            }
        });
    }

    if (removeBtn) {
        removeBtn.addEventListener("click", reset);
    }

    return reset;
}

function initResearchChecker(form) {
    const btn = document.getElementById("researchBtn");
    const btnText = document.getElementById("researchBtnText");
    const spinner = document.getElementById("researchSpinner");
    const alertBox = document.getElementById("researchAlert");
    const outputBox = document.getElementById("researchOutputBox");
    const rawHolder = document.getElementById("rawResearchHolder");
    const clearBtn = document.getElementById("clearResearchBtn");
    const copyBtn = document.getElementById("copyResearchBtn");
    const bookmarkBtn = document.getElementById("bookmarkResearchBtn");

    const metricHumanized = document.getElementById("metricHumanized");
    const metricAi = document.getElementById("metricAi");
    const metricOverlap = document.getElementById("metricOverlap");
    const barHumanized = document.getElementById("barHumanized");
    const barAi = document.getElementById("barAi");
    const barOverlap = document.getElementById("barOverlap");

    const researchFileInput = document.getElementById("researchAttachmentInput");
    const clearResearchFile = bindFileAttachment(
        "researchAttachmentInput",
        "researchAttachmentMeta",
        "researchAttachmentName",
        "removeResearchAttachmentBtn"
    );

    let currentRecordId = "";

    function showAlert(msg, type) {
        alertBox.className = `alert alert-${type}`;
        alertBox.textContent = msg;
        alertBox.classList.remove("hidden");
    }

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        alertBox.classList.add("hidden");

        const draftText = document.getElementById("researchDraft").value.trim();
        const hasFile = researchFileInput && researchFileInput.files && researchFileInput.files.length > 0;

        if (draftText.length < 30 && !hasFile) {
            showAlert("Please enter at least 30 characters of research text or attach a file.", "danger");
            return;
        }

        const formData = new FormData();
        formData.append("subject", document.getElementById("researchSubject").value.trim() || "Academic Research");
        formData.append("draft_text", draftText);
        formData.append("reference_text", document.getElementById("researchReference").value.trim());
        if (hasFile) {
            formData.append("attachment", researchFileInput.files[0]);
        }

        btn.disabled = true;
        spinner.classList.remove("hidden");
        btnText.textContent = "Analyzing Research Draft...";

        try {
            const res = await fetch("/api/research-check", {
                method: "POST",
                body: formData,
            });
            const data = await res.json();

            if (!res.ok || !data.success) {
                showAlert(data.error || "Failed to analyze research draft.", "danger");
                return;
            }

            metricHumanized.textContent = `${data.humanized_pct}%`;
            barHumanized.style.width = `${data.humanized_pct}%`;

            metricAi.textContent = `${data.ai_pct}%`;
            barAi.style.width = `${data.ai_pct}%`;

            if (data.overlap_pct !== null && data.overlap_pct !== undefined) {
                metricOverlap.textContent = `${data.overlap_pct}%`;
                barOverlap.style.width = `${Math.min(100, data.overlap_pct)}%`;
            } else {
                metricOverlap.textContent = "N/A";
                barOverlap.style.width = "0%";
            }

            rawHolder.value = data.output;
            outputBox.innerHTML = renderSafeMarkdown(data.output);
            currentRecordId = data.record_id;

            bookmarkBtn.disabled = false;
            bookmarkBtn.textContent = "Save / Bookmark";

            showAlert(
                data.is_demo
                    ? "Local stylometric & overlap check complete (Demo Mode preview)."
                    : `Research integrity report generated with ${data.model} and saved to History!`,
                data.is_demo ? "warning" : "success"
            );
        } catch {
            showAlert("Network error while contacting the server.", "danger");
        } finally {
            btn.disabled = false;
            spinner.classList.add("hidden");
            btnText.textContent = "Run Research Integrity Check";
        }
    });

    if (copyBtn) {
        copyBtn.addEventListener("click", async () => {
            if (!rawHolder.value) return;
            await navigator.clipboard.writeText(rawHolder.value);
            const old = copyBtn.textContent;
            copyBtn.textContent = "Copied!";
            setTimeout(() => (copyBtn.textContent = old), 1500);
        });
    }

    if (clearBtn) {
        clearBtn.addEventListener("click", () => {
            document.getElementById("researchDraft").value = "";
            document.getElementById("researchReference").value = "";
            rawHolder.value = "";
            clearResearchFile();
            metricHumanized.textContent = "--%";
            metricAi.textContent = "--%";
            metricOverlap.textContent = "--";
            barHumanized.style.width = "0%";
            barAi.style.width = "0%";
            barOverlap.style.width = "0%";
            outputBox.innerHTML = '<p style="color: var(--text-muted);">Paste your research draft on the left and click <strong>Run Research Integrity Check</strong>.</p>';
            alertBox.classList.add("hidden");
        });
    }

    if (bookmarkBtn) {
        bookmarkBtn.addEventListener("click", async () => {
            if (!currentRecordId) return;
            const res = await fetch(`/api/record/${currentRecordId}/bookmark`, { method: "POST" });
            const data = await res.json();
            if (data.success) {
                bookmarkBtn.textContent = data.is_bookmarked ? "Bookmarked ★" : "Save / Bookmark";
            }
        });
    }
}

/**
 * Shared helper to show/clear selected file name for attachment inputs.
 */
function bindFileAttachment(inputId, metaId, nameId, removeBtnId) {
    const input = document.getElementById(inputId);
    const meta = document.getElementById(metaId);
    const nameEl = document.getElementById(nameId);
    const removeBtn = document.getElementById(removeBtnId);

    function reset() {
        if (input) input.value = "";
        if (meta) meta.classList.add("hidden");
        if (nameEl) nameEl.textContent = "";
    }

    if (input) {
        input.addEventListener("change", () => {
            if (input.files && input.files.length > 0) {
                const f = input.files[0];
                const sizeKb = Math.max(1, Math.round(f.size / 1024));
                if (nameEl) nameEl.textContent = `${f.name} (${sizeKb} KB)`;
                if (meta) meta.classList.remove("hidden");
            } else {
                reset();
            }
        });
    }

    if (removeBtn) {
        removeBtn.addEventListener("click", reset);
    }

    return reset;
}
