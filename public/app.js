"use strict";

const CATEGORIES = {
  Images: [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff", ".svg", ".heic", ".ico"],
  Documents: [".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".md"],
  Spreadsheets: [".xls", ".xlsx", ".csv", ".ods"],
  Presentations: [".ppt", ".pptx", ".odp"],
  Videos: [".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"],
  Audio: [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"],
  Archives: [".zip", ".rar", ".7z", ".tar", ".gz", ".bz2"],
  Programs: [".exe", ".msi", ".bat", ".cmd"],
  Code: [".py", ".js", ".html", ".css", ".java", ".cpp", ".c", ".cs", ".json", ".xml", ".sql", ".ts"],
};
const OUTPUT_FOLDERS = new Set([...Object.keys(CATEGORIES), "Others"]);
const DB_NAME = "tidyfolder-browser";
const DB_VERSION = 1;

let rootHandle = null;
let activeProfile = null;
let plannedFiles = [];
let displayedFiles = [];
let selectedRunId = null;
let isBusy = false;

const $ = (selector) => document.querySelector(selector);
const elements = {
  folderName: $("#folder-name"), chooseFolder: $("#choose-folder"),
  includeSubfolders: $("#include-subfolders"), byDate: $("#sort-by-date"),
  preview: $("#preview"), sortNow: $("#sort-now"), undoLast: $("#undo-last"),
  search: $("#search"), category: $("#category-filter"), results: $("#results-body"),
  summary: $("#result-summary"), status: $("#status"), notice: $("#browser-notice"),
  historyRuns: $("#history-runs-body"), historyFiles: $("#history-files-body"),
  undoHistory: $("#undo-history"),
};

function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => request.result.createObjectStore("profiles", { keyPath: "id" });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function profileRequest(mode, action) {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction("profiles", mode);
    const store = transaction.objectStore("profiles");
    const request = action(store);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
    transaction.oncomplete = () => db.close();
    transaction.onerror = () => { db.close(); reject(transaction.error); };
  });
}

function saveProfile() {
  if (!activeProfile) return Promise.resolve();
  return profileRequest("readwrite", (store) => store.put(activeProfile));
}

async function findOrCreateProfile(handle) {
  const profiles = await profileRequest("readonly", (store) => store.getAll());
  for (const profile of profiles || []) {
    try {
      if (await profile.rootHandle.isSameEntry(handle)) return profile;
    } catch { /* An unavailable old handle should not block a new profile. */ }
  }
  const profile = { id: crypto.randomUUID(), folderName: handle.name, rootHandle: handle, history: [] };
  await profileRequest("readwrite", (store) => store.put(profile));
  return profile;
}

function setStatus(message, type = "") {
  elements.status.textContent = message;
  elements.status.dataset.type = type;
}

function extensionOf(name) {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot).toLowerCase() : "";
}

function categoryOf(name) {
  const extension = extensionOf(name);
  for (const [category, extensions] of Object.entries(CATEGORIES)) {
    if (extensions.includes(extension)) return category;
  }
  return "Others";
}

function formatSize(size) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  if (size < 1024 * 1024 * 1024) return `${(size / (1024 * 1024)).toFixed(1)} MB`;
  return `${(size / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function displayPath(parts) {
  return parts.join("/");
}

function isIgnoredFile(name) {
  const lower = name.toLowerCase();
  return name.startsWith(".") || name.startsWith("~$") ||
    [".tmp", ".temp", ".part", ".crdownload", ".lnk"].some((suffix) => lower.endsWith(suffix)) ||
    ["desktop.ini", "thumbs.db"].includes(lower);
}

async function scanDirectory(directory, prefix, recursive, files) {
  for await (const [name, entry] of directory.entries()) {
    if (name.startsWith(".")) continue;
    if (entry.kind === "directory") {
      if (OUTPUT_FOLDERS.has(name)) continue;
      if (recursive) await scanDirectory(entry, [...prefix, name], true, files);
    } else if (!isIgnoredFile(name)) {
      const file = await entry.getFile();
      const category = categoryOf(name);
      const targetParts = [category];
      if (elements.byDate.checked) {
        const modified = new Date(file.lastModified);
        const month = modified.toLocaleString("en-US", { month: "long" });
        targetParts.push(`${modified.getFullYear()} - ${month}`);
      }
      targetParts.push(name);
      files.push({
        id: crypto.randomUUID(), name, sourceParts: [...prefix, name], targetParts,
        category, extension: extensionOf(name) || "(no extension)", size: file.size,
        modified: file.lastModified,
      });
    }
    if (files.length >= 5000) return;
  }
}

async function previewFiles() {
  if (!rootHandle || isBusy) return;
  setBusy(true, "Scanning folder…");
  try {
    plannedFiles = [];
    await scanDirectory(rootHandle, [], elements.includeSubfolders.checked, plannedFiles);
    plannedFiles.sort((a, b) => a.category.localeCompare(b.category) || a.name.localeCompare(b.name));
    renderResults();
    elements.search.disabled = false;
    elements.category.disabled = false;
    elements.sortNow.disabled = plannedFiles.length === 0;
    const message = plannedFiles.length >= 5000 ? "Preview capped at 5,000 files." : `${plannedFiles.length} file(s) ready to review.`;
    elements.summary.textContent = message;
    setStatus(message, "success");
  } catch (error) {
    setStatus(`Could not scan this folder: ${error.message}`, "error");
  } finally {
    setBusy(false);
  }
}

function filteredFiles() {
  const query = elements.search.value.trim().toLowerCase();
  const category = elements.category.value;
  return plannedFiles.filter((file) => (!category || file.category === category) &&
    (!query || file.name.toLowerCase().includes(query) || displayPath(file.sourceParts).toLowerCase().includes(query)));
}

function renderResults() {
  displayedFiles = filteredFiles();
  elements.results.replaceChildren();
  if (!displayedFiles.length) {
    const row = document.createElement("tr");
    row.className = "empty-row";
    const cell = document.createElement("td");
    cell.colSpan = 6;
    cell.textContent = plannedFiles.length ? "No files match this filter." : "Your preview will appear here.";
    row.append(cell);
    elements.results.append(row);
  } else {
    const fragment = document.createDocumentFragment();
    for (const file of displayedFiles) {
      const row = document.createElement("tr");
      for (const value of [file.category, file.name, displayPath(file.targetParts), file.extension,
        formatSize(file.size), "Ready"]) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      fragment.append(row);
    }
    elements.results.append(fragment);
  }
  const categories = [...new Set(plannedFiles.map((file) => file.category))].sort();
  const previous = elements.category.value;
  elements.category.replaceChildren(new Option("All categories", ""));
  for (const category of categories) elements.category.add(new Option(category, category));
  elements.category.value = categories.includes(previous) ? previous : "";
}

async function getDirectoryAt(parts, create = false, trackCreated = null) {
  let current = rootHandle;
  const traversed = [];
  for (const part of parts) {
    let next;
    try {
      next = await current.getDirectoryHandle(part);
    } catch (error) {
      if (!create || error.name !== "NotFoundError") throw error;
      next = await current.getDirectoryHandle(part, { create: true });
      if (trackCreated) trackCreated.push([...traversed, part]);
    }
    traversed.push(part);
    current = next;
  }
  return current;
}

async function uniqueName(directory, originalName) {
  const dot = originalName.lastIndexOf(".");
  const stem = dot > 0 ? originalName.slice(0, dot) : originalName;
  const suffix = dot > 0 ? originalName.slice(dot) : "";
  let candidate = originalName;
  let index = 1;
  while (true) {
    try {
      await directory.getFileHandle(candidate);
      candidate = `${stem} (${index++})${suffix}`;
    } catch (error) {
      if (error.name === "NotFoundError") return candidate;
      throw error;
    }
  }
}

async function ensureWritePermission() {
  let permission = await rootHandle.queryPermission({ mode: "readwrite" });
  if (permission !== "granted") permission = await rootHandle.requestPermission({ mode: "readwrite" });
  if (permission !== "granted") throw new Error("Write access was not granted. Choose the folder again and allow changes.");
}

async function movePlanItem(item, run) {
  const sourceParent = await getDirectoryAt(item.sourceParts.slice(0, -1));
  const sourceName = item.sourceParts.at(-1);
  const sourceHandle = await sourceParent.getFileHandle(sourceName);
  const sourceFile = await sourceHandle.getFile();
  const destinationParts = item.targetParts.slice(0, -1);
  const destinationParent = await getDirectoryAt(destinationParts, true, run.createdDirectories);
  const destinationName = await uniqueName(destinationParent, sourceName);
  let destinationCreated = false;
  try {
    const destinationHandle = await destinationParent.getFileHandle(destinationName, { create: true });
    destinationCreated = true;
    const writable = await destinationHandle.createWritable({ keepExistingData: false });
    await writable.write(sourceFile);
    await writable.close();
    const written = await destinationHandle.getFile();
    if (written.size !== sourceFile.size) throw new Error("The copied file size did not match the original.");
    await sourceParent.removeEntry(sourceName);
    destinationCreated = false;
    const move = {
      id: item.id, name: sourceName, category: item.category,
      sourceParts: [...item.sourceParts], destinationParts: [...destinationParts, destinationName],
      restoredTo: null,
    };
    run.moves.push(move);
    await saveProfile();
    return move;
  } catch (error) {
    if (destinationCreated) {
      try { await destinationParent.removeEntry(destinationName); } catch { /* Keep a copy if cleanup is denied. */ }
    }
    throw error;
  }
}

async function sortFiles() {
  if (!plannedFiles.length || !rootHandle || isBusy) return;
  if (!window.confirm(`Move ${plannedFiles.length} file(s) into category folders? Review the preview before continuing.`)) return;
  setBusy(true, "Checking folder permission…");
  const run = {
    id: crypto.randomUUID(), createdAt: new Date().toISOString(),
    moves: [], createdDirectories: [], errors: [],
  };
  try {
    await ensureWritePermission();
    activeProfile.history.unshift(run);
    selectedRunId = run.id;
    await saveProfile();
    let completed = 0;
    for (const item of plannedFiles) {
      setStatus(`Moving ${completed + 1} of ${plannedFiles.length}: ${item.name}`);
      try {
        await movePlanItem(item, run);
        completed += 1;
      } catch (error) {
        run.errors.push({ name: item.name, message: error.message });
      }
      await saveProfile();
    }
    plannedFiles = [];
    renderResults();
    elements.summary.textContent = `${completed} file(s) moved; ${run.errors.length} skipped.`;
    setStatus(`Sort complete: ${completed} moved, ${run.errors.length} skipped.`, run.errors.length ? "warning" : "success");
    renderHistory();
  } catch (error) {
    if (!run.moves.length) activeProfile.history = activeProfile.history.filter((entry) => entry.id !== run.id);
    await saveProfile();
    setStatus(`Sorting stopped: ${error.message}`, "error");
  } finally {
    setBusy(false);
  }
}

async function removeCreatedDirectories(run) {
  const dirs = [...(run.createdDirectories || [])].sort((a, b) => b.length - a.length);
  for (const parts of dirs) {
    if (!parts.length) continue;
    try {
      const parent = await getDirectoryAt(parts.slice(0, -1));
      await parent.removeEntry(parts.at(-1));
    } catch { /* Non-empty or preexisting folders remain intact. */ }
  }
}

async function undoRun(run, selectedIds = null) {
  await ensureWritePermission();
  const pending = run.moves.filter((move) => !move.restoredTo && (!selectedIds || selectedIds.has(move.id)));
  if (!pending.length) throw new Error("The selected history item has no files left to undo.");
  let restored = 0;
  for (const move of [...pending].reverse()) {
    const destinationParent = await getDirectoryAt(move.destinationParts.slice(0, -1));
    const destinationName = move.destinationParts.at(-1);
    const destinationFile = await (await destinationParent.getFileHandle(destinationName)).getFile();
    const originalParent = await getDirectoryAt(move.sourceParts.slice(0, -1), true, run.createdDirectories);
    const originalName = move.sourceParts.at(-1);
    const restoreName = await uniqueName(originalParent, originalName);
    const restoredHandle = await originalParent.getFileHandle(restoreName, { create: true });
    const writable = await restoredHandle.createWritable({ keepExistingData: false });
    await writable.write(destinationFile);
    await writable.close();
    const restoredFile = await restoredHandle.getFile();
    if (restoredFile.size !== destinationFile.size) {
      await originalParent.removeEntry(restoreName);
      throw new Error(`Could not verify restored file: ${originalName}`);
    }
    await destinationParent.removeEntry(destinationName);
    move.restoredTo = [...move.sourceParts.slice(0, -1), restoreName];
    restored += 1;
    await saveProfile();
  }
  await removeCreatedDirectories(run);
  await saveProfile();
  return restored;
}

function runStatus(run) {
  const restored = run.moves.filter((move) => move.restoredTo).length;
  if (run.moves.length && restored === run.moves.length) return "Undone";
  if (restored) return "Partially undone";
  if (run.errors.length && !run.moves.length) return "No files moved";
  return "Available to undo";
}

function renderHistory() {
  elements.historyRuns.replaceChildren();
  elements.historyFiles.replaceChildren();
  elements.undoHistory.disabled = true;
  if (!activeProfile?.history?.length) {
    elements.historyRuns.innerHTML = '<tr><td colspan="3" class="muted">No sort history for this folder.</td></tr>';
    elements.historyFiles.innerHTML = '<tr><td colspan="4" class="muted">Sort files to create a history entry.</td></tr>';
    return;
  }
  for (const run of activeProfile.history) {
    const row = document.createElement("tr");
    row.className = `history-run${run.id === selectedRunId ? " selected" : ""}`;
    row.tabIndex = 0;
    row.dataset.runId = run.id;
    const date = new Date(run.createdAt).toLocaleString();
    for (const text of [date, String(run.moves.length), runStatus(run)]) {
      const cell = document.createElement("td");
      cell.textContent = text;
      row.append(cell);
    }
    row.addEventListener("click", () => selectRun(run.id));
    row.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); selectRun(run.id); }
    });
    elements.historyRuns.append(row);
  }
  if (selectedRunId && activeProfile.history.some((run) => run.id === selectedRunId)) selectRun(selectedRunId, false);
  else selectRun(activeProfile.history[0].id, false);
}

function selectRun(id, rerender = true) {
  selectedRunId = id;
  const run = activeProfile?.history.find((entry) => entry.id === id);
  if (!run) return;
  if (rerender) {
    for (const row of elements.historyRuns.querySelectorAll("tr")) row.classList.toggle("selected", row.dataset.runId === id);
  }
  elements.historyFiles.replaceChildren();
  for (const move of run.moves) {
    const row = document.createElement("tr");
    const selectCell = document.createElement("td");
    if (!move.restoredTo) {
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.className = "history-file-check";
      checkbox.value = move.id;
      checkbox.setAttribute("aria-label", `Select ${move.name} to undo`);
      checkbox.addEventListener("change", updateHistoryUndoButton);
      selectCell.append(checkbox);
    } else {
      selectCell.textContent = "—";
    }
    row.append(selectCell);
    for (const text of [displayPath(move.sourceParts), displayPath(move.destinationParts), move.restoredTo ? "Restored" : "Sorted"]) {
      const cell = document.createElement("td");
      cell.textContent = text;
      row.append(cell);
    }
    elements.historyFiles.append(row);
  }
  if (!run.moves.length) elements.historyFiles.innerHTML = '<tr><td colspan="4" class="muted">This run did not move any files.</td></tr>';
  updateHistoryUndoButton();
}

function updateHistoryUndoButton() {
  const run = activeProfile?.history.find((entry) => entry.id === selectedRunId);
  if (!run) { elements.undoHistory.disabled = true; return; }
  const selected = elements.historyFiles.querySelectorAll("input[type=checkbox]:checked");
  const count = selected.length || run.moves.filter((move) => !move.restoredTo).length;
  elements.undoHistory.textContent = selected.length ? `Undo selected (${selected.length})` : "Undo selected run";
  elements.undoHistory.disabled = count === 0 || isBusy;
}

async function undoSelectedHistory() {
  const run = activeProfile?.history.find((entry) => entry.id === selectedRunId);
  if (!run || isBusy) return;
  const selected = new Set([...elements.historyFiles.querySelectorAll("input[type=checkbox]:checked")].map((box) => box.value));
  const count = selected.size || run.moves.filter((move) => !move.restoredTo).length;
  if (!count) return;
  const question = selected.size
    ? `Restore ${count} selected file(s) from this sort?`
    : `Restore all ${count} remaining file(s) from this sort?`;
  if (!window.confirm(question)) return;
  setBusy(true, "Restoring selected history files…");
  try {
    const restored = await undoRun(run, selected.size ? selected : null);
    setStatus(`Undo complete: ${restored} file(s) restored.`, "success");
    renderHistory();
  } catch (error) {
    setStatus(`Undo stopped: ${error.message}`, "error");
  } finally {
    setBusy(false);
    updateHistoryUndoButton();
  }
}

async function undoLastSort() {
  if (!activeProfile || isBusy) return;
  const run = activeProfile.history.find((entry) => entry.moves.some((move) => !move.restoredTo));
  if (!run) { setStatus("There are no files left to undo."); return; }
  const count = run.moves.filter((move) => !move.restoredTo).length;
  if (!window.confirm(`Undo the latest available sort and restore ${count} file(s)?`)) return;
  setBusy(true, "Restoring the latest sort…");
  try {
    const restored = await undoRun(run);
    setStatus(`Undo complete: ${restored} file(s) restored.`, "success");
    renderHistory();
  } catch (error) {
    setStatus(`Undo stopped: ${error.message}`, "error");
  } finally {
    setBusy(false);
    updateHistoryUndoButton();
  }
}

function setBusy(busy, message = "") {
  isBusy = busy;
  elements.chooseFolder.disabled = busy;
  elements.preview.disabled = busy || !rootHandle;
  elements.sortNow.disabled = busy || !plannedFiles.length;
  elements.undoLast.disabled = busy || !activeProfile?.history?.some((run) => run.moves.some((move) => !move.restoredTo));
  if (message) setStatus(message);
  updateHistoryUndoButton();
}

async function chooseFolder() {
  if (!window.showDirectoryPicker) {
    elements.notice.hidden = false;
    elements.notice.textContent = "Folder access requires the latest Chrome or Edge on a secure connection (HTTPS).";
    return;
  }
  try {
    // Start in a regular user folder rather than a drive root or protected OS path.
    rootHandle = await window.showDirectoryPicker({ mode: "readwrite", startIn: "downloads" });
    activeProfile = await findOrCreateProfile(rootHandle);
    elements.folderName.textContent = rootHandle.name;
    elements.notice.hidden = true;
    elements.preview.disabled = false;
    plannedFiles = [];
    elements.results.innerHTML = '<tr class="empty-row"><td colspan="6">Click Preview to review the files in this folder.</td></tr>';
    elements.summary.textContent = "Folder selected. Preview before sorting.";
    elements.search.disabled = false;
    elements.category.disabled = false;
    renderHistory();
    setBusy(false, `Connected to “${rootHandle.name}”. Files are handled locally in your browser.`);
  } catch (error) {
    if (error.name !== "AbortError") {
      const message = error.name === "SecurityError" || error.name === "NotAllowedError"
        ? "Your browser blocked that protected folder. Choose a regular folder such as Downloads, Documents, or Pictures."
        : `Could not open that folder: ${error.message}`;
      elements.notice.hidden = false;
      elements.notice.textContent = message;
      setStatus(message, "error");
    }
  }
}

function setView(view) {
  for (const name of ["home", "history", "about"]) $(`#${name}-view`).hidden = name !== view;
  for (const button of document.querySelectorAll(".nav-item")) button.classList.toggle("active", button.dataset.view === view);
  if (view === "history") renderHistory();
}

function initialize() {
  if (!window.isSecureContext) {
    elements.notice.hidden = false;
    elements.notice.textContent = "For folder access, open this app over HTTPS (or localhost) in Chrome or Edge.";
  } else if (!window.showDirectoryPicker) {
    elements.notice.hidden = false;
    elements.notice.textContent = "This browser does not support local folder access. Use the latest Chrome or Edge.";
  }
  elements.chooseFolder.addEventListener("click", chooseFolder);
  elements.preview.addEventListener("click", previewFiles);
  elements.sortNow.addEventListener("click", sortFiles);
  elements.undoLast.addEventListener("click", undoLastSort);
  elements.undoHistory.addEventListener("click", undoSelectedHistory);
  elements.search.addEventListener("input", renderResults);
  elements.category.addEventListener("change", renderResults);
  document.querySelectorAll(".nav-item").forEach((button) => button.addEventListener("click", () => setView(button.dataset.view)));
}

initialize();
