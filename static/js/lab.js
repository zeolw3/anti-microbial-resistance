// Laboratory dashboard behaviour. The server validates and authorises everything.
(() => {
  "use strict";
  const STORE_KEY = "amr-lab-message";
  const statusBox = document.getElementById("lab-status");
  const mainForm = document.getElementById("lab-report-form");
  if (!mainForm) return;

  let busy = false;
  const field = (form, name) => form.querySelector(`[name="${name}"]`);
  const value = (form, name) => field(form, name).value.trim();

  function show(lines, kind) {
    statusBox.replaceChildren(...lines.map((text) => {
      const p = document.createElement("p");
      p.textContent = text;
      return p;
    }));
    statusBox.className = `lab-status flash flash--${kind}`;
    statusBox.hidden = false;
    statusBox.focus();
  }

  // ---------- add / remove antibiotic rows ----------

  function updateRemoveButtons(form) {
    const rows = form.querySelectorAll("[data-row]");
    rows.forEach((row) => { row.querySelector("[data-remove]").hidden = rows.length === 1; });
  }

  function addRow(form) {
    const rows = form.querySelector("[data-rows]");
    const copy = rows.querySelector("[data-row]").cloneNode(true);
    copy.querySelectorAll("input, select").forEach((el) => { el.value = ""; });
    rows.appendChild(copy);
    updateRemoveButtons(form);
    return copy;
  }

  function resetRows(form) {
    form.querySelectorAll("[data-row]").forEach((row, index) => {
      if (index) row.remove();
      else row.querySelectorAll("input, select").forEach((el) => { el.value = ""; });
    });
    updateRemoveButtons(form);
  }

  // Returns filled rows. Fully blank rows mean "nothing tested" and are skipped.
  function readRows(form) {
    const results = [];
    const seen = new Set();
    for (const row of form.querySelectorAll("[data-row]")) {
      const name = row.querySelector('[name="antibiotic_name"]').value.trim();
      const code = row.querySelector('[name="interpretation"]').value;
      const commentInput = row.querySelector('[name="comment"]');
      const comment = commentInput ? commentInput.value.trim() : "";
      if (!name && !code && !comment) continue;
      if (!name || !["S", "I", "R"].includes(code)) {
        throw new Error("Each antibiotic row needs both a name and an S, I or R result.");
      }
      if (seen.has(name.toLowerCase())) throw new Error(`"${name}" is entered twice.`);
      seen.add(name.toLowerCase());
      results.push({ name, code, comment });
    }
    return results;
  }

  // ---------- talking to the backend ----------

  // The routes redirect to the dashboard; the flash message says what happened.
  async function post(url, body) {
    let response;
    try {
      response = await fetch(url, { method: "POST", body, credentials: "same-origin" });
    } catch (error) {
      return { ok: false, unknown: true,
               message: "Connection lost. Reload and check the case before trying again." };
    }
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    // A parsed page treats <noscript> as ordinary markup, so remove it first.
    page.querySelectorAll("noscript").forEach((el) => el.remove());
    // Server flash messages are direct children of <main> (see base.html).
    const error = page.querySelector("main > .flash--error");
    const success = page.querySelector("main > .flash--success");
    if (response.ok && success && !error) return { ok: true, page };
    const fallback = page.querySelector("main .card p");
    return { ok: false, page,
             message: (error || fallback)?.textContent.trim() || "The server did not confirm the save." };
  }

  // Saves results one request at a time (the endpoint accepts one each).
  async function saveResults(url, token, organism, results) {
    const saved = [];
    const failed = [];
    for (const result of results) {
      const body = new FormData();
      body.set("csrf_token", token);
      body.set("organism", organism);
      body.set("antibiotic_name", result.name);
      body.set("interpretation", result.code);
      const outcome = await post(url, body);
      if (outcome.ok) saved.push(`${result.name} ${result.code}`);
      else failed.push(`${result.name} ${result.code}: ${outcome.message}`);
      if (outcome.unknown) break;
    }
    const skipped = results.length - saved.length - failed.length;
    return { saved, failed, skipped };
  }

  function finish(message) {
    try { sessionStorage.setItem(STORE_KEY, message); } catch (error) { /* optional */ }
    window.location.assign(window.location.pathname);
  }

  function partialFailure(caseId, outcome) {
    const lines = [`Case ${caseId} was only partly saved.`];
    if (outcome.saved.length) lines.push(`Saved: ${outcome.saved.join(", ")}.`);
    lines.push(`Not saved: ${outcome.failed.join(" | ")}`);
    if (outcome.skipped) lines.push(`${outcome.skipped} further result(s) were not sent.`);
    lines.push("Reload this page, check the report, then add only the missing results.");
    show(lines, "error");
  }

  function setBusy(form, state) {
    busy = state;
    form.querySelector('[type="submit"]').disabled = state;
  }

  // ---------- main report form ----------

  function composeNotes(form, results) {
    const lines = [];
    const standard = value(form, "testing_standard");
    const version = value(form, "standard_version");
    if (standard) lines.push(`Testing standard: ${standard}`, `Standard version: ${version}`);
    const comments = results.filter((r) => r.comment);
    if (comments.length) {
      lines.push("Antibiotic comments:", ...comments.map((r) => `- ${r.name}: ${r.comment}`));
    }
    const notes = value(form, "lab_notes");
    if (notes) lines.push(notes);
    return lines.join("\n");
  }

  async function submitReport(form) {
    const results = readRows(form);
    const organism = value(form, "organism");
    const standard = value(form, "testing_standard");
    const version = value(form, "standard_version");
    const collected = value(form, "collected_on");
    const reported = value(form, "reported_on");

    if (results.length && !(organism && standard && version && reported)) {
      throw new Error("With results, enter the organism, testing standard, version and reporting date.");
    }
    if (organism && !results.length) {
      throw new Error("The organism is saved with antibiotic results. Add a tested result, or clear the organism and describe the finding in notes.");
    }
    if (Boolean(standard) !== Boolean(version)) {
      throw new Error("Enter both the testing standard and its version.");
    }
    if (reported && reported < collected) {
      throw new Error("Reporting date cannot be before the collection date.");
    }
    const notes = composeNotes(form, results);
    // The server counts each line break as two characters.
    if (notes.replace(/\n/g, "\r\n").length > 2000) {
      throw new Error("Notes, standard and comments exceed 2000 characters. Please shorten them.");
    }

    const caseId = value(form, "sample_id").toUpperCase();
    const summary = reported || results.length
      ? `Submit case ${caseId} with ${results.length} result(s)? Submitted results cannot be edited.`
      : `Save case ${caseId} as awaiting findings? For an existing open case this replaces its specimen, date and notes.`;
    if (!window.confirm(summary)) return;

    const body = new FormData();
    ["csrf_token", "patient_id", "sample_id", "specimen_type", "collected_on", "reported_on"]
      .forEach((name) => body.set(name, value(form, name)));
    body.set("lab_notes", notes);

    setBusy(form, true);
    const report = await post(form.getAttribute("action"), body);
    if (!report.ok) {
      setBusy(form, false);
      show([`Report not saved. ${report.message}`], "error");
      return;
    }
    if (!results.length) {
      finish(`Case ${caseId} saved.`);
      return;
    }
    const row = [...report.page.querySelectorAll("[data-sample]")]
      .find((el) => el.dataset.sample === caseId);
    if (!row) {
      show([`Case ${caseId} was saved, but its results were not sent. Reload and add them under Previous reports.`], "error");
      return;
    }
    const outcome = await saveResults(row.dataset.resultUrl, value(form, "csrf_token"), organism, results);
    if (outcome.failed.length) partialFailure(caseId, outcome);   // stays disabled until reload
    else finish(`Case ${caseId} saved with ${outcome.saved.length} result(s).`);
  }

  // ---------- adding to an already submitted report ----------

  async function submitAppend(form) {
    const results = readRows(form);
    const organism = value(form, "organism");
    if (!organism || !results.length) throw new Error("Enter the organism and at least one result.");
    const caseId = form.dataset.case;
    const list = results.map((r) => `${r.name} ${r.code}`).join(", ");
    if (!window.confirm(`Add to case ${caseId} (${organism}): ${list}? This cannot be edited later.`)) return;
    setBusy(form, true);
    const outcome = await saveResults(form.getAttribute("action"), value(form, "csrf_token"), organism, results);
    if (outcome.failed.length) partialFailure(caseId, outcome);
    else finish(`Added ${outcome.saved.length} result(s) to case ${caseId}.`);
  }

  // ---------- wiring ----------

  mainForm.querySelectorAll("[data-js-only]").forEach((set) => {
    set.disabled = false;
    set.hidden = false;
  });
  document.querySelectorAll("[data-add-row], [data-complete]").forEach((b) => { b.hidden = false; });

  document.addEventListener("click", (event) => {
    const add = event.target.closest("[data-add-row]");
    if (add) addRow(add.closest("form")).querySelector("input").focus();

    const remove = event.target.closest("[data-remove]");
    if (remove) {
      const form = remove.closest("form");
      remove.closest("[data-row]").remove();
      updateRemoveButtons(form);
    }

    const complete = event.target.closest("[data-complete]");
    if (complete && !busy) {
      mainForm.reset();
      resetRows(mainForm);
      const data = complete.dataset;
      field(mainForm, "patient_id").value = data.patient;
      field(mainForm, "sample_id").value = data.case;
      field(mainForm, "specimen_type").value = data.specimen;
      field(mainForm, "collected_on").value = data.collected;
      // Split a previously saved standard back into its own fields.
      const lines = data.notes.split(/\r?\n/);
      if (lines[0].startsWith("Testing standard: ") && (lines[1] || "").startsWith("Standard version: ")) {
        field(mainForm, "testing_standard").value = lines[0].slice(18);
        field(mainForm, "standard_version").value = lines[1].slice(18);
        lines.splice(0, 2);
      }
      field(mainForm, "lab_notes").value = lines.join("\n");
      mainForm.scrollIntoView({ block: "start" });
      field(mainForm, "reported_on").focus({ preventScroll: true });
    }
  });

  document.addEventListener("submit", async (event) => {
    const form = event.target;
    const handler = form === mainForm ? submitReport
      : form.matches("[data-append]") ? submitAppend : null;
    if (!handler) return;
    event.preventDefault();
    if (busy) return;
    statusBox.hidden = true;
    try {
      await handler(form);
    } catch (error) {
      setBusy(form, false);
      show([error.message], "error");
    }
  });

  try {
    const saved = sessionStorage.getItem(STORE_KEY);
    if (saved) {
      sessionStorage.removeItem(STORE_KEY);
      show([saved], "success");
    }
  } catch (error) { /* storage can be unavailable */ }
})();
