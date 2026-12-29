/* Folder Locker PyWebView client */
(function () {
  "use strict";

  const state = {
    boot: null,
    folders: [],
    encryptedFiles: [],
    selectedFolderId: null,
    activeTab: "dashboard",
    folderFilter: "All",
    toastTimer: null,
    jobRunning: false,
    interruptedOperation: null,
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  function escapeHTML(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#039;");
  }

  const modalStack = [];
  let lastFocus = null;
  // Inert targets: everything interactive in the shell EXCEPT the caption
  // controls, which must stay usable while the vault is locked. The header's
  // content wrappers carry data-shell-part; #caption-controls deliberately
  // does not, and drag/resize chrome lives outside .flex-1 entirely.
  const shellParts = () => [
    document.querySelector("#app-window > .navy-sidebar"),
    document.querySelector("#app-window > .flex-1 > main"),
    ...Array.from(document.querySelectorAll("#app-window > .flex-1 > header [data-shell-part]")),
  ].filter(Boolean);
  function updateShellLock() {
    const authVisible = ["#vault-lock-overlay", "#setup-overlay", "#integrity-overlay"].some((s) => { const el = $(s); return el && !el.classList.contains("hidden"); });
    const addVisible = (() => { const el = $("#add-folder-modal"); return el && !el.classList.contains("hidden"); })();
    const locked = authVisible || addVisible || modalStack.length > 0;
    shellParts().forEach((el) => { if (locked) el.setAttribute("inert", ""); else el.removeAttribute("inert"); });
    if (!locked && lastFocus) { const f = lastFocus; lastFocus = null; try { f.focus && f.focus(); } catch (e) {} }
  }
  function registerModal(overlay, opts = {}) {
    if (!lastFocus) lastFocus = document.activeElement;
    overlay.tabIndex = -1;
    modalStack.push({ overlay, closable: opts.closable !== false, informational: opts.informational !== false });
    updateShellLock();
    overlay.addEventListener("click", (event) => { if (event.target === overlay && opts.informational !== false) closeModal(overlay); });
  }
  function closeModal(overlay) {
    const index = modalStack.findIndex((m) => m.overlay === overlay);
    if (index >= 0) modalStack.splice(index, 1);
    overlay.dispatchEvent(new CustomEvent("fl:modal-closed"));
    overlay.remove();
    updateShellLock();
    if (modalStack.length) { const top = modalStack[modalStack.length - 1].overlay; const f = top.querySelector("input,button"); try { (f || top).focus && (f || top).focus(); } catch (e) {} }
  }

  function showToast(message) {
    const toast = $("#toast-banner");
    $("#toast-text").textContent = message;
    toast.classList.remove("hidden");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => toast.classList.add("hidden"), 2800);
  }

  async function call(name, ...args) {
    try {
      return await window.FL.call(name, ...args);
    } catch (error) {
      showToast(error.message || "Operation failed.");
      throw error;
    }
  }

  function statusLabel(status) {
    return (state.boot && state.boot.status_labels && state.boot.status_labels[status]) || status;
  }

  function statusPill(folder) {
    const label = folder.status_label || statusLabel(folder.status);
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    let cls;
    if (folder.status === "LOCKED") {
      cls = isDark ? "bg-[#151D2B] text-[#FCA412]" : "bg-[#14223D] text-[#FCA412]";
    } else if (folder.status === "HIDDEN") {
      cls = isDark ? "bg-[#202B3B] text-[#B7C1CF]" : "bg-[#E5E5E5] text-[#14223D]";
    } else {
      cls = isDark ? "bg-[#151D2B] border border-[#2B3748] text-[#F5F7FA]" : "bg-[#FFFFFF] border border-[#E5E5E5] text-[#000000]";
    }
    return `<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full ${cls} text-[11.5px] font-semibold">${escapeHTML(label)}</span>`;
  }

  function folderCard(folder, view) {
    const selected = folder.id === state.selectedFolderId;
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const actions = [];
    actions.push(`<button type="button" class="btn-secondary px-2.5 py-1.5 text-[11.5px]" data-action="open-folder" data-id="${escapeHTML(folder.id)}">Open</button>`);
    if (folder.status === "LOCKED") {
      actions.push(`<button type="button" class="btn-secondary px-2.5 py-1.5 text-[11.5px]" id="fl-${view}-unlock-${escapeHTML(folder.id)}" data-action="unlock-folder" data-id="${escapeHTML(folder.id)}">Unlock</button>`);
    } else if (folder.status === "HIDDEN") {
      actions.push(`<button type="button" class="btn-secondary px-2.5 py-1.5 text-[11.5px]" data-action="unhide-folder" data-id="${escapeHTML(folder.id)}">Restore</button>`);
    } else {
      actions.push(`<button type="button" class="btn-secondary px-2.5 py-1.5 text-[11.5px]" id="fl-${view}-lock-${escapeHTML(folder.id)}" data-action="lock-folder" data-id="${escapeHTML(folder.id)}">Lock</button>`);
      actions.push(`<button type="button" class="btn-secondary px-2.5 py-1.5 text-[11.5px]" data-action="hide-folder" data-id="${escapeHTML(folder.id)}">Hide</button>`);
    }
    const removeBtnClass = isDark
      ? "bg-[#202B3B]/60 hover:bg-[#FCA412] text-[#B7C1CF] hover:text-[#000000]"
      : "bg-[#E5E5E5]/60 hover:bg-[#FCA412] text-[#14223D] hover:text-[#000000]";
    actions.push(`<button type="button" class="w-8 h-8 rounded-[10px] ${removeBtnClass} flex items-center justify-center" data-action="remove-folder" data-id="${escapeHTML(folder.id)}" title="Remove Folder" aria-label="Remove ${escapeHTML(folder.name)}"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg></button>`);

    const cardBg = isDark ? "bg-[#151D2B]/90" : "bg-[#FFFFFF]/90";
    const cardBorder = selected ? "border-[#FCA412] shadow-md" : (isDark ? "border-[#2B3748]" : "border-[#E5E5E5]");
    const cardHover = isDark ? "hover:bg-[#1B2636]" : "hover:bg-[#FFFFFF]";
    const iconBg = selected ? (isDark ? "bg-[#0C1628] text-[#FCA412]" : "bg-[#14223D] text-[#FCA412]") : (isDark ? "bg-[#202B3B]/70 text-[#B7C1CF]" : "bg-[#E5E5E5]/70 text-[#14223D]");
    const nameColor = isDark ? "text-[#F5F7FA]" : "text-[#000000]";
    const pathColor = isDark ? "text-[#8793A5]" : "text-[#14223D]";

    return `
      <div class="p-3.5 rounded-[14px] ${cardBg} border ${cardBorder} flex flex-col sm:flex-row sm:items-center justify-between gap-3 cursor-pointer transition-all ${cardHover}" data-folder-card="${escapeHTML(folder.id)}" id="fl-${view}-row-${escapeHTML(folder.id)}" role="group" aria-label="Folder row: ${escapeHTML(folder.name)}">
        <div class="flex items-center gap-3 min-w-0">
          <div class="w-10 h-10 rounded-[12px] ${iconBg} flex items-center justify-center shrink-0">
            <svg class="w-5 h-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4.2l2 2H19a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/></svg>
          </div>
          <div class="min-w-0">
            <div class="text-[13.5px] font-bold ${nameColor} truncate">${escapeHTML(folder.name)}</div>
            <div class="text-[11.5px] ${pathColor} opacity-75 truncate">${escapeHTML(folder.path)}</div>
          </div>
        </div>
        <div class="flex items-center gap-2 shrink-0" data-folder-actions>
          <span id="fl-${view}-status-${escapeHTML(folder.id)}" role="group" aria-label="Folder status">${statusPill(folder)}</span>
          ${actions.join("")}
        </div>
      </div>`;
  }

  function renderAll() {
    if (!state.boot) return;
    const folders = state.folders;
    const total = folders.length;
    const locked = folders.filter((f) => f.status === "LOCKED").length;
    const hidden = folders.filter((f) => f.status === "HIDDEN").length;
    const encryptedCount = state.encryptedFiles.filter((f) => f.encrypted).length;
    const setText = (id, value) => { const el = $(id); if (el) el.textContent = value; };
    setText("#metric-total", total);
    setText("#metric-locked", locked);
    setText("#metric-hidden", hidden);
    setText("#sidebar-folder-badge", total);
    setText("#sidebar-encrypted-badge", encryptedCount);
    setText("#status-encrypted-count", encryptedCount === 1 ? "1 file" : `${encryptedCount} files`);
    setText("#dashboard-folder-pill", total === 1 ? "1 folder" : `${total} folders`);
    setText("#backup-summary-text", `${total} folders • ${encryptedCount} encrypted files ready`);
    setText("#encryption-count-pill", state.encryptedFiles.length === 1 ? "1 file" : `${state.encryptedFiles.length} files`);

    const active = folders.find((f) => f.id === state.selectedFolderId);
    const target = $("#quick-target-label");
    if (target) target.textContent = active ? `Selected target: ${active.name} (${active.status_label || statusLabel(active.status)})` : "Select a folder below or add a directory to run folder operations.";

    const empty = $("#dashboard-empty-state");
    const list = $("#dashboard-folder-list");
    const seeAll = $("#dashboard-see-all-btn");
    if (empty && list) {
      empty.classList.toggle("hidden", total > 0);
      list.classList.toggle("hidden", total === 0);
      list.innerHTML = folders.slice(0, 4).map((f) => folderCard(f, "dash")).join("");
      if (seeAll) seeAll.classList.toggle("hidden", total <= 4);
    }

    const query = (($("#folder-search-input") || {}).value || "").toLowerCase();
    const filtered = folders.filter((f) => {
      const label = f.status_label || statusLabel(f.status);
      const matchesStatus = state.folderFilter === "All" || label === state.folderFilter || f.status === state.folderFilter;
      const matchesText = f.name.toLowerCase().includes(query) || f.path.toLowerCase().includes(query);
      return matchesStatus && matchesText;
    });
    const workspace = $("#folders-full-workspace");
    if (workspace) {
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      const titleColor = isDark ? "text-[#F5F7FA]" : "text-[#000000]";
      const descColor = isDark ? "text-[#B7C1CF]" : "text-[#14223D]";
      workspace.innerHTML = filtered.length ? `<div class="space-y-2.5">${filtered.map((f) => folderCard(f, "page")).join("")}</div>` : `<div class="neumorphic-inset h-[480px] flex flex-col items-center justify-center text-center p-6"><h4 class="text-[16px] font-bold ${titleColor}">${total === 0 ? "No folders added yet" : "No matching folders"}</h4><p class="text-[13px] ${descColor} opacity-80 mt-1 mb-5">${total === 0 ? "Add a folder to get started." : "Adjust your search or status filter to view directories."}</p><button type="button" class="btn-primary px-5 py-2.5 text-[13px]" data-action="open-add-modal">Add Folder</button></div>`;
    }
    renderEncryptedFiles();
  }

  function renderEncryptedFiles() {
    const container = $("#encrypted-files-container");
    if (!container) return;
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    if (!state.encryptedFiles.length) {
      const titleColor = isDark ? "text-[#F5F7FA]" : "text-[#000000]";
      const descColor = isDark ? "text-[#B7C1CF]" : "text-[#14223D]";
      container.innerHTML = `<div class="neumorphic-inset flex-1 min-h-[260px] flex flex-col items-center justify-center text-center p-6"><h4 class="text-[15px] font-bold ${titleColor}">No encrypted files yet</h4><p class="text-[12.5px] ${descColor} opacity-80 mt-1">Enter a file path on the left to encrypt a file locally.</p></div>`;
      return;
    }
    const cardBg = isDark ? "bg-[#151D2B]/90" : "bg-[#FFFFFF]/90";
    const cardBorder = isDark ? "border-[#2B3748]" : "border-[#E5E5E5]";
    const nameColor = isDark ? "text-[#F5F7FA]" : "text-[#000000]";
    const pathColor = isDark ? "text-[#8793A5]" : "text-[#14223D]";
    const statusEncrypted = isDark ? "bg-[#151D2B] text-[#FCA412]" : "bg-[#14223D] text-[#FCA412]";
    const statusDecrypted = isDark ? "bg-[#202B3B] text-[#B7C1CF]" : "bg-[#E5E5E5] text-[#14223D]";
    const removeBtnClass = isDark
      ? "bg-[#202B3B]/60 hover:bg-[#FCA412] text-[#B7C1CF] hover:text-[#000000]"
      : "bg-[#E5E5E5]/60 hover:bg-[#FCA412] text-[#14223D] hover:text-[#000000]";

    container.innerHTML = `<div class="space-y-2.5">${state.encryptedFiles.map((file) => `
      <div class="p-3.5 rounded-[14px] ${cardBg} border ${cardBorder} flex items-center justify-between gap-3">
        <div class="min-w-0"><div class="text-[13.5px] font-bold ${nameColor} truncate">${escapeHTML(file.name)}</div><div class="text-[11.5px] ${pathColor} opacity-75 truncate">${escapeHTML(file.path)}</div></div>
        <div class="flex items-center gap-2 shrink-0">
          <span class="px-2.5 py-1 rounded-full text-[11px] font-semibold ${file.encrypted ? statusEncrypted : statusDecrypted}">${file.encrypted ? "Encrypted" : "Decrypted"}</span>
          <button type="button" class="btn-secondary px-3 py-1.5 text-[11.5px]" data-action="${file.encrypted ? "decrypt-file" : "encrypt-file"}" data-id="${escapeHTML(file.id)}">${file.encrypted ? "Decrypt File" : "Encrypt File"}</button>
          <button type="button" class="w-8 h-8 rounded-[10px] ${removeBtnClass} flex items-center justify-center" data-action="remove-file" data-id="${escapeHTML(file.id)}"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg></button>
        </div>
      </div>`).join("")}</div>`;
  }

  function clearVaultData() {
    state.folders = [];
    state.encryptedFiles = [];
    state.selectedFolderId = null;
    const search = $("#folder-search-input");
    if (search) search.value = "";
    renderAll();
  }

  async function refreshData() {
    const [foldersResult, filesResult, statsResult] = await Promise.all([
      call("list_folders"), call("list_encrypted_files"), call("get_dashboard_stats"),
    ]);
    state.folders = foldersResult.folders || [];
    state.encryptedFiles = filesResult.files || [];
    if (!state.selectedFolderId && state.folders.length) state.selectedFolderId = state.folders[0].id;
    renderAll();
    refreshDatabaseBackups();
  }

  function switchTab(tabKey) {
    state.activeTab = tabKey;
    $$("[data-tab]").forEach((btn) => {
      const active = btn.getAttribute("data-tab") === tabKey;
      btn.classList.toggle("nav-pill-active", active);
      if (active) btn.setAttribute("aria-current", "page"); else btn.removeAttribute("aria-current");
      const icon = btn.querySelector("svg");
      const dot = btn.querySelector(".nav-dot");
      if (icon) { icon.classList.toggle("text-[#FCA412]", active); icon.classList.toggle("text-[rgba(255,255,255,0.75)]", !active); }
      if (dot) dot.classList.toggle("hidden", !active);
    });
    ["dashboard", "folders", "encryption", "backup", "auth"].forEach((key) => {
      const section = $("#tab-" + key);
      if (section) section.classList.toggle("hidden", key !== tabKey);
    });
    const titles = {
      dashboard: ["Dashboard", "Manage folder access, directory visibility, file encryption, and local vault backups."],
      folders: ["Managed Folders", "Add, remove, lock, unlock, hide, and restore local Windows directories."],
      encryption: ["File Encryption", "Encrypt sensitive files or decrypt existing protected files locally."],
      backup: ["Backup & Restore", "Export offline vault backups or restore protected directories."],
      auth: ["Authentication", "Configure master password protection for Folder Locker access."],
    };
    $("#page-title").textContent = titles[tabKey][0];
    $("#page-subtitle").textContent = titles[tabKey][1];
    renderAll();
  }

  function openAddFolderModal() {
    if (!lastFocus) lastFocus = document.activeElement;
    $("#new-folder-path").value = "";
    $("#add-folder-modal").classList.remove("hidden");
    updateShellLock();
    setTimeout(() => $("#new-folder-path").focus(), 40);
  }
  function closeAddFolderModal() { const m = $("#add-folder-modal"); if (m && !m.classList.contains("hidden")) { m.classList.add("hidden"); updateShellLock(); } }

  function passwordModal(title, fields, onSubmit) {
    const overlay = document.createElement("div");
    overlay.className = "fl-modal-overlay absolute inset-0 z-40 bg-[#14223D]/35 backdrop-blur-md flex items-center justify-center p-4";
    overlay.innerHTML = `<div class="fl-modal-card w-full max-w-[420px] glass-card-elevated p-6 flex flex-col min-h-0"><div class="fl-modal-header flex items-center justify-between pb-3 border-b border-[#E5E5E5]"><h3 class="text-[17px] font-bold text-[#000000]"></h3><button type="button" class="w-8 h-8 rounded-[10px] bg-[#E5E5E5]/70" data-fl-close aria-label="Close">×</button></div><div class="fl-modal-body mt-3"><form class="space-y-3"></form><p class="hidden text-[12px] font-semibold text-[#B42318] mt-2"></p></div><div class="fl-modal-footer mt-4 flex justify-end gap-2"><button type="button" class="btn-secondary px-4 py-2 text-[13px]" data-fl-close>Cancel</button><button type="submit" form="${title.replace(/\W+/g, "-")}-form" class="btn-primary px-5 py-2 text-[13px]">Confirm</button></div></div>`;
    overlay.querySelector("h3").textContent = title;
    const form = overlay.querySelector("form");
    form.id = title.replace(/\W+/g, "-") + "-form";
    fields.forEach((field) => {
      const input = document.createElement("input");
      input.type = "password";
      input.required = true;
      input.placeholder = field;
      input.className = "w-full px-3.5 py-2.5 rounded-[12px] bg-[#FFFFFF] border border-[#E5E5E5] text-[13.5px]";
      form.appendChild(input);
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const values = Array.from(form.querySelectorAll("input")).map((input) => input.value);
      form.querySelectorAll("input").forEach((input) => { input.value = ""; });
      try { await onSubmit(values); closeModal(overlay); } catch (error) { overlay.querySelector("p").textContent = error.message; overlay.querySelector("p").classList.remove("hidden"); }
    });
    overlay.querySelectorAll("[data-fl-close]").forEach((button) => button.addEventListener("click", () => closeModal(overlay)));
    document.body.appendChild(overlay);
    registerModal(overlay, { informational: false });
    form.querySelector("input")?.focus();
  }

  function confirmModal(message, confirmLabel = "Confirm") {
    return new Promise((resolve) => {
      const overlay = document.createElement("div");
      overlay.className = "fl-modal-overlay absolute inset-0 z-40 bg-[#14223D]/35 backdrop-blur-md flex items-center justify-center p-4";
      overlay.innerHTML = `<div class="fl-modal-card w-full max-w-[420px] glass-card-elevated p-6 flex flex-col min-h-0"><div class="fl-modal-header flex items-center justify-between pb-3 border-b border-[#E5E5E5]"><h3 class="text-[17px] font-bold text-[#000000]">Please Confirm</h3><button type="button" class="w-8 h-8 rounded-[10px] bg-[#E5E5E5]/70" data-fl-close aria-label="Close">×</button></div><div class="fl-modal-body mt-4"><p class="text-[13px] text-[#14223D] opacity-85 whitespace-pre-wrap"></p></div><div class="fl-modal-footer mt-4 flex justify-end gap-2"><button type="button" class="btn-secondary px-4 py-2 text-[13px]" data-fl-close>Cancel</button><button type="button" class="btn-primary px-5 py-2 text-[13px]" data-fl-ok>${escapeHTML(confirmLabel)}</button></div></div>`;
      overlay.querySelector(".fl-modal-body p").textContent = message;
      let settled = false;
      const finish = (value) => { if (settled) return; settled = true; closeModal(overlay); resolve(value); };
      overlay.querySelectorAll("[data-fl-close]").forEach((button) => button.addEventListener("click", () => finish(false)));
      overlay.querySelector("[data-fl-ok]").addEventListener("click", () => finish(true));
      overlay.addEventListener("fl:modal-closed", () => { if (!settled) { settled = true; resolve(false); } });
      document.body.appendChild(overlay);
      registerModal(overlay, { informational: false });
    });
  }

  async function handleFolderAction(action, id) {
    const folder = state.folders.find((f) => String(f.id) === String(id));
    if (!folder) return;
    try {
      if (action === "open-folder") await call("open_folder", folder.id);
      else if (action === "hide-folder") await call("hide_folder", folder.id);
      else if (action === "remove-folder") {
        if (!(await confirmModal(`Remove "${folder.name}" from Folder Locker? The folder and its contents will not be deleted.`, "Remove"))) return;
        await call("remove_folder", folder.id);
      } else if (action === "lock-folder" || action === "unlock-folder") {
        if (state.jobRunning) { showToast("Another operation is already running."); return; }
        passwordModal(action === "lock-folder" ? "Lock Folder" : "Unlock Folder", ["Master password", "Folder PIN"], async ([masterPassword, folderPin]) => {
          const result = await call(action === "lock-folder" ? "lock_folder" : "unlock_folder", folder.id, masterPassword, folderPin);
          if (result.job_id) await waitForJob(result.job_id, action === "lock-folder" ? "Folder locked." : "Folder unlocked.");
        });
        return;
      } else if (action === "unhide-folder") {
        passwordModal("Restore Hidden Folder", ["Master password"], async ([password]) => {
          await call("unhide_folder", password, folder.id);
          await refreshData();
          showToast("Folder restored.");
        });
        return;
      }
      await refreshData();
      showToast("Folder updated.");
    } catch (error) { /* toast already shown */ }
  }

  function showJobProgress(title) {
    const overlay = document.createElement("div");
    overlay.className = "fl-modal-overlay absolute inset-0 z-40 bg-[#14223D]/35 backdrop-blur-md flex items-center justify-center p-4";
    overlay.innerHTML = `<div class="fl-modal-card w-full max-w-[420px] glass-card-elevated p-6 flex flex-col min-h-0"><div class="fl-modal-header"><h3 class="text-[17px] font-bold text-[#000000]"></h3></div><div class="fl-modal-body mt-4"><div class="h-2.5 rounded-full bg-[#E5E5E5] overflow-hidden"><div class="job-progress-fill h-full bg-[#FCA412] transition-all" style="width:0%"></div></div><p class="job-progress-text text-[12.5px] text-[#14223D] opacity-80 mt-3">Preparing…</p></div></div>`;
    overlay.querySelector("h3").textContent = title;
    document.body.appendChild(overlay);
    registerModal(overlay, { informational: false, closable: false });
    return {
      update(job) {
        const progress = job.progress || {};
        const total = progress.total || 0;
        const done = progress.done || 0;
        const percent = total ? Math.round((done / total) * 100) : 0;
        overlay.querySelector(".job-progress-fill").style.width = percent + "%";
        const current = progress.current ? ` — ${progress.current}` : "";
        overlay.querySelector(".job-progress-text").textContent = total ? `${done} of ${total}${current}` : "Working…";
      },
      close() { closeModal(overlay); },
    };
  }

  function showJobResult(title, result) {
    const lines = [];
    if (result && result.message) lines.push(result.message);
    if (result && Array.isArray(result.failures) && result.failures.length) {
      lines.push("Failed files:");
      result.failures.slice(0, 20).forEach((failure) => lines.push(`• ${failure.path}: ${failure.error}`));
    }
    if (result && Array.isArray(result.warnings) && result.warnings.length) {
      lines.push("Integrity warnings:");
      result.warnings.slice(0, 20).forEach((warning) => lines.push(`• ${warning.type}: ${warning.path}`));
    }
    if (!lines.length) lines.push("Operation completed.");
    showModal(title, `<pre class="text-[12px] whitespace-pre-wrap">${escapeHTML(lines.join("\n"))}</pre>`);
  }

  async function waitForJob(jobId, doneMessage) {
    state.jobRunning = true;
    const progressUi = showJobProgress(doneMessage || "Working…");
    try {
      for (let i = 0; i < 2400; i++) {
        const data = await call("get_job", jobId);
        const job = data.job;
        if (job) progressUi.update(job);
        if (job && job.status === "done") {
          const result = job.result || {};
          if (result.requires_login) {
            try { state.boot = await call("get_boot_state"); } catch (error) { /* keep previous boot state */ }
            state.boot.authenticated = false;
            clearVaultData();
            $("#integrity-overlay").classList.toggle("hidden", !(state.boot && state.boot.integrity_failed));
            $("#vault-lock-overlay").classList.remove("hidden");
            updateShellLock();
            showToast("Database restored. Sign in again.");
            return result;
          }
          if (result.success === false || (result.warnings && result.warnings.length)) showJobResult(doneMessage || "Operation finished", result);
          else showToast(doneMessage);
          return result;
        }
        if (job && job.status === "failed") throw new Error("Operation failed.");
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
      throw new Error("Operation timed out.");
    } finally {
      progressUi.close();
      state.jobRunning = false;
      refreshData().catch(() => {});
    }
  }

  async function maybePromptInterruptedOperation() {
    const operation = state.boot && state.boot.interrupted_operation;
    if (!operation) return;
    const key = `${operation.operation || "unknown"}:${operation.folder_id || ""}`;
    if (state.interruptedOperation === key) return;
    state.interruptedOperation = key;
    const canResume = operation.operation === "lock_folder" || operation.operation === "unlock_folder";
    const overlay = await showModal(
      "Interrupted Operation",
      `<p class="text-[13px] text-[#14223D] opacity-85">Folder Locker found an interrupted ${escapeHTML(operation.operation || "operation")} for ${escapeHTML(operation.folder_name || "a folder")}. You can resume it or dismiss the journal entry.</p><div class="mt-5 flex justify-end gap-2"><button type="button" class="btn-secondary px-4 py-2 text-[13px]" data-dismiss-interrupted>Dismiss</button>${canResume ? `<button type="button" class="btn-primary px-5 py-2 text-[13px]" data-resume-interrupted>Resume</button>` : ""}</div>`,
      { informational: false }
    );
    const dismiss = overlay.querySelector("[data-dismiss-interrupted]");
    if (dismiss) dismiss.addEventListener("click", async () => {
      try { await call("dismiss_interrupted_operation"); } catch (error) { /* toast shown */ }
      state.interruptedOperation = null;
      closeModal(overlay);
      state.boot.interrupted_operation = null;
    });
    const resume = overlay.querySelector("[data-resume-interrupted]");
    if (resume) resume.addEventListener("click", () => {
      closeModal(overlay);
      passwordModal("Resume Interrupted Operation", ["Master password", "Folder PIN"], async ([masterPassword, folderPin]) => {
        const result = await call("resume_interrupted_operation", masterPassword, folderPin);
        if (result.job_id) await waitForJob(result.job_id, "Interrupted operation completed.");
        state.interruptedOperation = null;
        state.boot.interrupted_operation = null;
      });
    });
  }

  function refreshDatabaseBackups() {
    const list = $("#database-backup-list");
    if (!list) return;
    call("list_database_backups").then((result) => {
      const items = result.items || [];
      if (!items.length) {
        list.innerHTML = `<div class="text-[12px] text-[#14223D] opacity-75">No backups yet.</div>`;
        return;
      }
      list.innerHTML = items.map((item) => `
        <div class="flex items-center justify-between gap-3 py-1.5 border-b border-[#E5E5E5]/70 last:border-0">
          <span class="truncate">${escapeHTML(item.name)}</span>
          <button type="button" class="btn-secondary px-2.5 py-1 text-[11px] shrink-0" data-action="restore-db-backup" data-id="${escapeHTML(item.path)}">Restore</button>
        </div>`).join("");
    }).catch(() => {});
  }

  async function handleRestoreDatabase(backupPath) {
    if (state.jobRunning) { showToast("Another operation is already running."); return; }
    let path = backupPath;
    if (!path) {
      const picked = await call("pick_database_backup");
      if (picked.cancelled || !picked.path) return;
      path = picked.path;
    }
    const recovery = Boolean(state.boot && state.boot.integrity_failed);
    passwordModal(recovery ? "Restore Database (Recovery)" : "Restore Database Backup", ["Master password", "Type RESTORE to confirm"], async ([password, confirmation]) => {
      if ((confirmation || "").trim().toUpperCase() !== "RESTORE") throw new Error("Type RESTORE to confirm database restore.");
      const result = await call(recovery ? "restore_database_recovery" : "restore_database", password, path, true);
      if (result.job_id) await waitForJob(result.job_id, "Database restored.");
    });
  }

  async function handleIntegrityRebuild() {
    passwordModal("Rebuild Database Signature", ["Master password", "Type REBUILD to confirm"], async ([password, confirmation]) => {
      if ((confirmation || "").trim().toUpperCase() !== "REBUILD") throw new Error("Type REBUILD to confirm signature rebuild.");
      await call("rebuild_database_signature", password, true);
      state.boot = await call("get_boot_state");
      $("#integrity-overlay").classList.add("hidden");
      $("#vault-lock-overlay").classList.remove("hidden");
      updateShellLock();
      showToast("Database signature rebuilt. Sign in to continue.");
    });
  }

  async function handleFileAction(action, id) {
    try {
      if (action === "pick-file") {
        const data = await call("pick_file");
        if (!data.cancelled && data.path) $("#encrypt-file-path").value = data.path;
      } else if (action === "pick-folder") {
        const data = await call("pick_folder");
        if (!data.cancelled && data.path) $("#new-folder-path").value = data.path;
      } else if (action === "encrypt-file-path") {
        const input = $("#encrypt-file-path");
        const path = input.value.trim();
        if (!path) return;
        const data = await call("encrypt_file", path);
        if (data.job_id) await waitForJob(data.job_id, "File encrypted successfully.");
        else if (data.result) showToast("File encrypted successfully.");
        input.value = "";
      } else if (action === "decrypt-file") {
        const data = await call("decrypt_file", id);
        if (data.job_id) await waitForJob(data.job_id, "File decrypted successfully.");
      } else if (action === "encrypt-file") {
        const file = state.encryptedFiles.find((f) => String(f.id) === String(id));
        if (!file) return;
        const data = await call("encrypt_file", file.path);
        if (data.job_id) await waitForJob(data.job_id, "File encrypted successfully.");
      } else if (action === "remove-file") {
        if (!(await confirmModal("Remove this file from the registry? The file itself will not be deleted.", "Remove"))) return;
        await call("remove_registry_entry", id);
      }
      await refreshData();
    } catch (error) { /* toast already shown */ }
  }

  async function loadAndApplyTheme() {
    try {
      const data = await call("get_settings");
      const settings = data.settings || {};
      const theme = settings.theme || "Light";
      // Normalize to known values, default to Light if unknown
      const normalized = (theme === "Dark" || theme === "dark") ? "dark" : "light";
      document.documentElement.setAttribute("data-theme", normalized);
      // Update radio buttons to reflect current theme
      const radioInputs = document.querySelectorAll('input[name="app-theme"]');
      radioInputs.forEach(input => {
        input.checked = (input.value === theme);
      });
    } catch (e) {
      // On error, default to light
      document.documentElement.setAttribute("data-theme", "light");
    }
  }

  async function switchTheme(newTheme) {
    try {
      await call("save_settings", { theme: newTheme });
      const normalized = (newTheme === "Dark" || newTheme === "dark") ? "dark" : "light";
      document.documentElement.setAttribute("data-theme", normalized);
      renderAll(); // Re-render to update dynamic colors
    } catch (e) {
      showToast("Failed to save theme preference.");
    }
  }

  async function boot() {
    state.boot = await call("get_boot_state");
    if (state.boot.integrity_failed || state.boot.db_signature_ok === false) {
      $("#integrity-overlay").classList.remove("hidden");
      updateShellLock();
      return;
    }
    if (state.boot.needs_setup) {
      $("#setup-overlay").classList.remove("hidden");
      updateShellLock();
      return;
    }
    if (state.boot.authenticated) {
      updateShellLock();
      await refreshData();
      await maybePromptInterruptedOperation();
      return;
    }
    $("#vault-lock-overlay").classList.remove("hidden");
    updateShellLock();
    setTimeout(() => $("#unlock-password-input")?.focus(), 40);
  }

  function bindEvents() {
    // Theme radio button change handler
    document.addEventListener("change", async (event) => {
      if (event.target.name === "app-theme") {
        await switchTheme(event.target.value);
      }
    });

    document.addEventListener("click", async (event) => {
      const tab = event.target.closest("[data-tab]");
      if (tab) { switchTab(tab.getAttribute("data-tab")); return; }
      const folderCard = event.target.closest("[data-folder-card]");
      if (folderCard && !event.target.closest("[data-folder-actions] button, button")) {
        state.selectedFolderId = Number(folderCard.getAttribute("data-folder-card"));
        renderAll();
        return;
      }
      const actionEl = event.target.closest("[data-action]");
      let action = actionEl ? actionEl.getAttribute("data-action") : null;
      let id = actionEl ? actionEl.getAttribute("data-id") : null;
      if (!action) {
        const button = event.target.closest("button");
        const label = button ? (button.textContent || "").replace(/\s+/g, " ").trim() : "";
        const selected = state.folders.find((folder) => folder.id === state.selectedFolderId);
        if (label.includes("Add Folder") && !(button && button.closest("#add-folder-modal"))) action = "open-add-modal";
        else if (label === "Lock Folder") action = "lock-folder";
        else if (label === "Unlock Folder") action = "unlock-folder";
        else if (label === "Hide Folder") action = "hide-folder";
        else if (label === "Restore Hidden") action = "restore-hidden-selected";
        else if (label === "Remove Folder") action = "remove-folder";
        else if (label === "Restore All Hidden" || label === "Restore All Directories") action = "restore-all-hidden";
        else if (label === "Export Local Backup") action = "export-vault-json";
        else if (label === "Restore All Directories") action = "restore-all-hidden";
        else if (label === "Test Lock Screen" || label === "Lock Vault Immediately" || label === "Lock Vault Now") action = "lock-vault";
        else if (label === "Exit Application") action = "exit-app";
        else if (label === "Manage all folders →" || label === "Manage all folders &rarr;") action = "switch-folders";
        else if (label === "Open File Encryption Workspace") action = "switch-encryption";
        else if (label === "Open" && button && button.closest("#tab-dashboard")) action = "switch-backup";
        else if (label === "Browse...") action = "pick-file";
        if (action && !id && selected) id = selected.id;
      }
      if (action) {
        if (action === "open-add-modal") openAddFolderModal();
        else if (["open-folder", "hide-folder", "remove-folder", "lock-folder", "unlock-folder", "unhide-folder", "restore-hidden-selected"].includes(action)) handleFolderAction(action === "restore-hidden-selected" ? "unhide-folder" : action, id);
        else if (["encrypt-file-path", "decrypt-file", "encrypt-file", "remove-file", "pick-file", "pick-folder"].includes(action)) handleFileAction(action, id);
        else if (action === "export-vault-json") call("export_vault_json").then((r) => showToast(r.cancelled ? "Export cancelled." : "Vault backup exported.")).catch(() => {});
        else if (action === "import-vault-json") call("import_vault_json").then((r) => { if (!r.cancelled) { showToast(`Imported ${r.imported} folder(s), skipped ${r.skipped}.`); refreshData(); } }).catch(() => {});
        else if (action === "create-db-backup") call("create_database_backup").then((r) => { showToast(`Backup created: ${r.name}`); refreshDatabaseBackups(); }).catch(() => {});
        else if (action === "restore-all-hidden") passwordModal("Restore All Hidden Folders", ["Master password"], async ([password]) => { const r = await call("restore_all_hidden", password); showToast(`Restored ${r.restored} folder(s).`); refreshData(); });
        else if (action === "restore-db-backup") handleRestoreDatabase(id);
        else if (action === "pick-db-backup") handleRestoreDatabase();
        else if (action === "lock-vault") passwordModal("Lock Vault", ["Master password"], async ([password]) => { await call("lock_vault", password); if (state.boot) state.boot.authenticated = false; clearVaultData(); $("#vault-lock-overlay").classList.remove("hidden"); updateShellLock(); });
        else if (action === "exit-app") call("close_window").catch(() => window.close && window.close());
        else if (action === "switch-folders") switchTab("folders");
        else if (action === "switch-encryption") switchTab("encryption");
        else if (action === "switch-backup") switchTab("backup");
        else if (action === "export-activity-log") call("export_activity_log").then((r) => showToast(r.cancelled ? "Export cancelled." : "Activity log exported.")).catch(() => {});
        else if (action === "view-activity-log") openActivityLogModal();
        else if (action === "open-settings") showSettingsModal();
        else if (action === "open-about") showModal("About Folder Locker", `<div class="text-[13px] space-y-1"><div id="about-name"></div><div id="about-version"></div><div id="about-author"></div><div id="about-description"></div><ul id="about-features" class="list-disc pl-5"></ul></div>`).then(() => call("get_app_info")).then((info) => { $("#about-name").textContent = info.name; $("#about-version").textContent = `Version ${info.version}`; $("#about-author").textContent = `Author: ${info.author}`; $("#about-description").textContent = info.description; $("#about-features").innerHTML = info.features.map((f) => `<li>${escapeHTML(f)}</li>`).join(""); }).catch(() => {});
        return;
      }
      if (event.target.id === "add-folder-modal") { closeAddFolderModal(); return; }
      if (event.target.closest("#add-folder-modal [aria-label='Close modal'], #add-folder-modal .btn-secondary")) closeAddFolderModal();
      if (event.target.id === "integrity-close") call("close_window").catch(() => showToast("Close the application window."));
      if (event.target.id === "integrity-restore") handleRestoreDatabase();
      if (event.target.id === "integrity-rebuild") handleIntegrityRebuild();
    });

    document.addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = event.target;
      if (form.id === "setup-form") {
        const password = $("#setup-password").value;
        const confirm = $("#setup-confirm").value;
        try {
          await call("setup_master_password", password, confirm);
          $("#setup-password").value = ""; $("#setup-confirm").value = "";
          $("#setup-overlay").classList.add("hidden");
          updateShellLock();
          boot();
        } catch (error) { $("#setup-error").textContent = error.message; $("#setup-error").classList.remove("hidden"); }
      } else if (form.closest("#vault-lock-overlay")) {
        const password = $("#unlock-password-input").value;
        try {
          await call("login", password);
          $("#unlock-password-input").value = "";
          $("#unlock-error-msg").classList.add("hidden");
          $("#vault-lock-overlay").classList.add("hidden");
          updateShellLock();
          state.boot = await call("get_boot_state");
          await refreshData();
          await maybePromptInterruptedOperation();
          showToast("Vault authenticated and unlocked.");
        } catch (error) {
          $("#unlock-error-msg").textContent = error.message;
          $("#unlock-error-msg").classList.remove("hidden");
          $("#unlock-password-input").value = "";
        }
      } else if (form.closest("#add-folder-modal")) {
        const path = $("#new-folder-path").value.trim();
        const modeInput = form.querySelector("input[name='folderMode']:checked");
        const mode = modeInput ? modeInput.value : "Unlocked";
        const backendMode = mode === "Hidden" ? "HIDDEN" : mode === "Locked" ? "LOCKED" : "REGISTERED";
        const submitAdd = async (masterPassword, folderPin) => {
          const result = await call("add_folder", path, "", backendMode, masterPassword, folderPin);
          closeAddFolderModal();
          if (result.job_id) await waitForJob(result.job_id, "Folder locked.");
          else if (result.lock_error) showToast(`Folder registered, but lock failed: ${result.lock_error}`);
          else await refreshData();
          if (!result.job_id) showToast(`Added folder (${mode}).`);
        };
        if (backendMode === "LOCKED") {
          passwordModal("Add Locked Folder", ["Master password", "Folder PIN"], async ([masterPassword, folderPin]) => submitAdd(masterPassword, folderPin));
        } else {
          await submitAdd(undefined, undefined);
        }
      } else if (form.closest("#tab-encryption")) {
        handleFileAction("encrypt-file-path");
      } else if (form.closest("#tab-auth")) {
        const current = $("#current-master-pass").value;
        const next = $("#new-master-pass").value;
        const confirm = $("#confirm-master-pass").value;
        try {
          await call("change_master_password", current, next, confirm);
          $("#current-master-pass").value = ""; $("#new-master-pass").value = ""; $("#confirm-master-pass").value = "";
          showToast("Master password updated.");
        } catch (error) { showToast(error.message); }
      }
    });

    document.addEventListener("input", (event) => {
      if (event.target.id === "folder-search-input") renderAll();
    });
    document.addEventListener("change", (event) => {
      if (event.target.id === "import-vault-file") {
        call("import_vault_json").then((r) => { if (!r.cancelled) { showToast(`Imported ${r.imported} folder(s), skipped ${r.skipped}.`); refreshData(); } }).catch(() => {});
        event.target.value = "";
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") { const closable = modalStack.map((entry, index) => ({ entry, index })).filter((item) => item.entry.closable).pop(); if (closable) closeModal(closable.entry.overlay); else if (!modalStack.length) closeAddFolderModal(); return; }
      if (event.key !== "Tab") return;
      const overlay = modalStack.length ? modalStack[modalStack.length - 1].overlay : (["#vault-lock-overlay", "#setup-overlay", "#integrity-overlay", "#add-folder-modal"].map((s) => $(s)).find((el) => el && !el.classList.contains("hidden")) || null);
      if (!overlay) return;
      const focusables = Array.from(overlay.querySelectorAll("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])")).filter((el) => !el.disabled && el.getClientRects().length);
      if (!focusables.length) { event.preventDefault(); if (!overlay.hasAttribute("tabindex")) overlay.setAttribute("tabindex", "-1"); overlay.focus(); return; }
      const first = focusables[0], last = focusables[focusables.length - 1], active = document.activeElement;
      if (event.shiftKey) { if (active === first || active === overlay || !overlay.contains(active)) { event.preventDefault(); last.focus(); } }
      else if (active === last || active === overlay || !overlay.contains(active)) { event.preventDefault(); first.focus(); }
    });
    window.addEventListener("fl:bridge-ready", boot);
    window.addEventListener("DOMContentLoaded", () => { injectToolButtons(); injectBackupCard(); bindStaticLabels(); if (window.pywebview && window.pywebview.api) boot(); });
  }

  function bridgeQuiet(name, ...args) {
    if (!(window.pywebview && window.pywebview.api)) return Promise.resolve(null);
    return window.FL.call(name, ...args).catch(() => null);
  }

  function initWindowChrome() {
    const appWindow = $("#app-window");
    const maxButton = $("#win-max");
    if (!appWindow) return;

    function applyWindowState(payload) {
      const maximized = !!(payload && payload.maximized);
      appWindow.classList.toggle("is-maximized", maximized);
      if (maxButton) maxButton.setAttribute("aria-label", maximized ? "Restore window" : "Maximize window");
    }

    function refreshWindowState() {
      return bridgeQuiet("get_window_state").then((state) => { if (state) applyWindowState(state); });
    }

    function startWindowDrag() {
      bridgeQuiet("start_window_drag");
    }

    function isInteractiveTarget(target) {
      return !!target.closest("button, input, select, textarea, a, label, [contenteditable='true'], #caption-controls");
    }

    $("#win-min")?.addEventListener("click", () => { bridgeQuiet("minimize_window"); });
    maxButton?.addEventListener("click", () => { bridgeQuiet("toggle_maximize_window").then(refreshWindowState); });
    $("#win-close")?.addEventListener("click", () => {
      call("close_window").catch(() => window.close && window.close());
    });

    document.addEventListener("mousedown", (event) => {
      if (event.button !== 0) return;
      const grip = event.target.closest("[data-window-resize]");
      if (grip) {
        bridgeQuiet("start_window_resize", grip.getAttribute("data-window-resize"));
        return;
      }
      if (event.target.closest("[data-window-drag]")) {
        startWindowDrag();
        return;
      }
      const header = event.target.closest("header");
      if (header && !isInteractiveTarget(event.target)) startWindowDrag();
    });

    document.addEventListener("dblclick", (event) => {
      const dragRegion = event.target.closest("[data-window-drag]");
      const header = event.target.closest("header");
      if (!dragRegion && !header) return;
      if (isInteractiveTarget(event.target)) return;
      bridgeQuiet("toggle_maximize_window").then(refreshWindowState);
    });

    window.FL.on("window-state", applyWindowState);
    window.addEventListener("fl:bridge-ready", refreshWindowState);
    refreshWindowState();
  }

  function bindStaticLabels() {
    $$(".filter-pill").forEach((btn) => btn.addEventListener("click", () => {
      state.folderFilter = btn.getAttribute("data-filter") || "All";
      $$(".filter-pill").forEach((item) => {
        const active = item === btn;
        item.classList.toggle("bg-[#FFFFFF]", active); item.classList.toggle("text-[#000000]", active); item.classList.toggle("font-semibold", active); item.classList.toggle("shadow-sm", active);
        item.classList.toggle("text-[#14223D]", !active); item.classList.toggle("font-medium", !active);
      });
      renderAll();
    }));
  }

  function showModal(title, html, options = {}) {
    return new Promise((resolve) => {
      const overlay = document.createElement("div");
      overlay.className = "fl-modal-overlay absolute inset-0 z-40 bg-[#14223D]/35 backdrop-blur-md flex items-center justify-center p-4";
      const footerHtml = options.footer || `<button type="button" class="btn-secondary px-4 py-2 text-[13px]" data-fl-close>Close</button>`;
      overlay.innerHTML = `<div class="fl-modal-card w-full max-w-[560px] glass-card-elevated p-6 flex flex-col min-h-0"><div class="fl-modal-header flex items-center justify-between pb-3 border-b border-[#E5E5E5]"><h3 class="text-[17px] font-bold text-[#000000]"></h3><button type="button" class="w-8 h-8 rounded-[10px] bg-[#E5E5E5]/70" data-fl-close aria-label="Close">×</button></div><div class="fl-modal-body mt-4">${html}</div><div class="fl-modal-footer mt-4 flex justify-end gap-2">${footerHtml}</div></div>`;
      overlay.querySelector("h3").textContent = title;
      overlay.querySelectorAll("[data-fl-close]").forEach((button) => button.addEventListener("click", () => closeModal(overlay)));
      document.body.appendChild(overlay);
      registerModal(overlay, { informational: options.informational !== false, closable: options.closable !== false });
      resolve(overlay);
    });
  }

  function openActivityLogModal() {
    if (modalStack.some((entry) => entry.overlay.querySelector("[data-activity-log]"))) return;
    showModal("Activity Log", `<div data-activity-log class="flex items-center gap-2 mb-3"><button type="button" class="btn-secondary px-3 py-1.5 text-[12px]" data-log-refresh>Refresh</button><button type="button" class="btn-secondary px-3 py-1.5 text-[12px]" data-log-export>Export</button><span id="activity-log-status" class="text-[12px] text-[#14223D] opacity-70"></span></div><pre id="activity-log-content" class="fl-log text-[12px]"></pre><button type="button" class="hidden btn-secondary px-3 py-1.5 text-[12px] mt-3" data-log-older>Load older</button>`).then((overlay) => {
      const pre = overlay.querySelector("#activity-log-content");
      const status = overlay.querySelector("#activity-log-status");
      const older = overlay.querySelector("[data-log-older]");
      let offset = 0, limit = 200, total = 0, loading = false;
      const render = () => { pre.textContent = pre.textContent || "No activity yet."; };
      const load = async (reset) => {
        if (loading) return; loading = true; status.textContent = "Loading…";
        overlay.querySelectorAll("[data-log-retry]").forEach((button) => button.remove());
        try {
          const r = await call("get_activity_log", reset ? 0 : offset, limit);
          const lines = r.lines || [];
          total = r.total || 0;
          if (reset) { offset = 0; pre.textContent = ""; }
          if (lines.length) { pre.textContent = (pre.textContent ? pre.textContent + "\n" : "") + lines.join("\n"); offset += lines.length; }
          if (!pre.textContent) pre.textContent = "No activity yet.";
          older.classList.toggle("hidden", offset >= total);
          status.textContent = total ? `${offset} of ${total}` : "";
        } catch (error) {
          pre.textContent = "Could not load activity log.";
          status.textContent = "Could not load activity log.";
          const retry = document.createElement("button"); retry.type = "button"; retry.className = "btn-secondary px-3 py-1.5 text-[12px] mt-2"; retry.textContent = "Retry"; retry.setAttribute("data-log-retry", ""); retry.addEventListener("click", () => load(true)); pre.after(retry);
        } finally { loading = false; render(); }
      };
      overlay.querySelector("[data-log-refresh]").addEventListener("click", () => load(true));
      overlay.querySelector("[data-log-export]").addEventListener("click", async () => { try { const r = await call("export_activity_log"); showToast(r.cancelled ? "Export cancelled." : "Activity log exported."); } catch (e) {} });
      older.addEventListener("click", () => load(false));
      load(true);
    });
  }

  async function showSettingsModal() {
    const data = await call("get_settings");
    const settings = data.settings || {};

    // Human-readable labels and section groupings
    const labelMap = {
      "open_maximized_on_startup": "Open maximized on startup",
      "remember_window_size": "Remember window size",
      "confirm_before_lock_folder": "Confirm before locking a folder",
      "confirm_before_unlock_folder": "Confirm before unlocking a folder",
      "confirm_before_remove_folder": "Confirm before removing a folder",
      "theme": "Theme",
    };

    const sections = [
      {
        title: "Startup and window",
        keys: ["open_maximized_on_startup", "remember_window_size"],
      },
      {
        title: "Confirmations",
        keys: ["confirm_before_lock_folder", "confirm_before_unlock_folder", "confirm_before_remove_folder"],
      },
      {
        title: "Appearance",
        keys: ["theme"],
      },
    ];

    // Theme options - both selectable
    // const DARK_THEME_COMING_SOON = true; // RESTORE THIS LINE and the noteHtml below when dark palette is added
    const themeOptions = [
      { value: "Light", label: "Light" },
      { value: "Dark", label: "Dark" },
    ];

    function renderSetting(key, value) {
      if (key === "theme") {
        // Normalize theme value to known options, default to Light if unknown
        const normalizedValue = (value === "Dark" || value === "dark") ? "Dark" : "Light";
        // const noteHtml = DARK_THEME_COMING_SOON ? `<p class="text-[11px] text-[#14223D] opacity-70 mt-1.5">Dark theme colours are coming soon.</p>` : '';
        return `<div class="fl-dropdown" data-setting="theme" data-value="${escapeHTML(normalizedValue)}">
          <button type="button" class="fl-dropdown-trigger" aria-haspopup="listbox" aria-expanded="false">
            <span class="fl-dropdown-label">${escapeHTML(normalizedValue)}</span>
            <svg style="width: 14px; height: 14px;" class="text-[#14223D] opacity-60" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="6 9 12 15 18 9"/>
            </svg>
          </button>
        </div>`;
      } else if (typeof value === "boolean") {
        return `<label class="flex items-center justify-between gap-3 cursor-pointer">
          <span>${escapeHTML(labelMap[key] || key)}</span>
          <label class="fl-toggle">
            <input type="checkbox" data-setting="${escapeHTML(key)}" ${value ? "checked" : ""}>
            <span class="fl-toggle-slider"></span>
          </label>
        </label>`;
      }
      return "";
    }

    let html = `<div class="space-y-4 text-[13px]">`;
    sections.forEach((section) => {
      html += `<div class="space-y-3">
        <h3 class="text-[12px] font-semibold text-[#14223D] uppercase tracking-wide">${escapeHTML(section.title)}</h3>`;
      section.keys.forEach((key) => {
        if (key === "window_geometry") return; // Skip window_geometry - internal state
        html += renderSetting(key, settings[key]);
      });
      html += `</div>`;
    });
    html += `</div>`;

    showModal("Settings", html, {
      informational: false,
      footer: `<button type="button" class="btn-secondary px-4 py-2 text-[13px]" data-fl-close>Close</button><button type="button" class="btn-primary px-4 py-2 text-[13px]" data-save-settings>Save</button>`,
    }).then((overlay) => {
      // Initialize theme dropdown using reusable component
      const themeDropdown = overlay.querySelector(".fl-dropdown[data-setting='theme']");
      if (themeDropdown) {
        const trigger = themeDropdown.querySelector(".fl-dropdown-trigger");
        const label = themeDropdown.querySelector(".fl-dropdown-label");
        const currentValue = themeDropdown.getAttribute("data-value") || "Light";

        const dropdown = createDropdown({
          triggerElement: trigger,
          containerElement: overlay, // Menu appended to modal overlay
          options: themeOptions,
          value: currentValue,
          onChange: (newValue) => {
            label.textContent = newValue;
            themeDropdown.setAttribute("data-value", newValue);
          },
        });

        // Clean up on modal close
        overlay.addEventListener("fl:modal-closed", () => {
          dropdown.destroy();
        }, { once: true });
      }

      // Save button in footer
      overlay.querySelector("[data-save-settings]").addEventListener("click", async () => {
        const partial = {};
        // Get toggle values
        overlay.querySelectorAll("input[type='checkbox'][data-setting]").forEach((input) => {
          partial[input.getAttribute("data-setting")] = input.checked;
        });
        // Get dropdown values from data-value attribute
        overlay.querySelectorAll(".fl-dropdown[data-setting]").forEach((dropdown) => {
          const key = dropdown.getAttribute("data-setting");
          const value = dropdown.getAttribute("data-value");
          partial[key] = value;
        });
        // Preserve window_geometry if it exists in current settings (internal state)
        if (settings.hasOwnProperty("window_geometry")) {
          partial.window_geometry = settings.window_geometry;
        }
        await call("save_settings", partial);
        closeModal(overlay);
        showToast("Settings saved.");
        // Apply theme immediately
        if (partial.theme) {
          document.documentElement.setAttribute("data-theme", partial.theme.toLowerCase());
        }
      });
    });
  }

  function injectToolButtons() {
    const sidebar = $(".navy-sidebar");
    if (!sidebar || $("#fl-tools")) return;
    const tools = document.createElement("div");
    tools.id = "fl-tools";
    tools.className = "space-y-1.5 mt-3";
    tools.innerHTML = `
      <div class="text-[10px] font-bold text-white/50 px-2">TOOLS</div>
      <button type="button" class="w-full text-left px-3 py-2 rounded-[12px] bg-white/5 text-white/85 text-[12.5px]" data-action="view-activity-log">Activity Log</button>
      <button type="button" class="w-full text-left px-3 py-2 rounded-[12px] bg-white/5 text-white/85 text-[12.5px]" data-action="open-settings">Settings</button>
      <button type="button" class="w-full text-left px-3 py-2 rounded-[12px] bg-white/5 text-white/85 text-[12.5px]" data-action="open-about">About</button>`;
    const vault = sidebar.querySelector(".space-y-2\\.5:last-child") || sidebar.lastElementChild;
    sidebar.insertBefore(tools, vault);
  }

  function injectBackupCard() {
    const grid = $("#tab-backup .grid");
    if (!grid || $("#database-backup-card")) return;
    const card = document.createElement("div");
    card.id = "database-backup-card";
    card.className = "glass-card-elevated p-6 md:col-span-2";
    card.innerHTML = `<div class="flex flex-col md:flex-row md:items-center md:justify-between gap-4"><div><h2 class="text-[18px] font-bold text-[#000000]">Database Backup</h2><p class="text-[13px] text-[#14223D] opacity-80 mt-1">Create a signed SQLite backup of the Folder Locker database, then restore it with rollback protection.</p><div id="database-backup-list" class="mt-3 text-[12px] text-[#14223D] opacity-75"></div></div><div class="flex flex-col sm:flex-row gap-2 self-start"><button type="button" class="btn-secondary px-4 py-2.5 text-[13px]" data-action="pick-db-backup">Restore backup</button><button type="button" class="btn-primary px-5 py-2.5 text-[13px]" data-action="create-db-backup">Create backup</button></div></div>`;
    grid.appendChild(card);
    refreshDatabaseBackups();
  }

  bindEvents();
  initWindowChrome();
  // Load theme as early as possible when bridge is ready
  window.addEventListener("fl:bridge-ready", () => {
    loadAndApplyTheme().catch(() => {});
  });
})();
