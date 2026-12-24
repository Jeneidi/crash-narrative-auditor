(() => {
  const $ = (selector) => document.querySelector(selector);
  const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[char]));
  const percent = (value) => `${(value * 100).toFixed(1)}%`;
  const runSelect = $("#run-select");
  const runResult = $("#run-result");
  const copyExample = $("#copy-example");
  const highlight = (narrative, evidence) => {
    const spans = [...new Set(evidence.filter(Boolean))].sort((a, b) => b.length - a.length);
    if (!spans.length) return escapeHtml(narrative);
    const pattern = new RegExp(`(${spans.map((span) => escapeHtml(span).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "g");
    return escapeHtml(narrative).replace(pattern, "<mark>$1</mark>");
  };
  const renderRun = (run) => {
    const evidence = run.fields.map((field) => field.evidence);
    runResult.innerHTML = `<div class="run-story"><p class="label">${escapeHtml(run.reporting_entity)} / ${escapeHtml(run.report_id)} / ${escapeHtml(run.submission_date)}</p><p class="source-text">${highlight(run.narrative, evidence)}</p></div><div class="run-answers">${run.fields.map((field) => `<div class="answer"><div class="answer-head"><b>${escapeHtml(field.label)}</b><span class="stamp ${field.agree ? "open" : ""}">${field.predicted === "not stated" ? "Skipped" : field.agree ? "Matches filing" : "Differs from filing"}</span></div><p class="${field.evidence ? "ticked" : "unticked"}">${escapeHtml(field.predicted)}</p><p>Company filed: ${escapeHtml(field.filed)}</p><p>${field.evidence ? `<mark class="source-text">“${escapeHtml(field.evidence)}”</mark>` : "No accepted answer"}</p></div>`).join("")}</div>`;
    copyExample.dataset.copy = run.narrative;
  };
  const renderMetrics = (metrics) => {
    $("#headline-stats").innerHTML = `<div class="stat"><b>${metrics.answered_slot_count.toLocaleString()}</b><span>Accepted answers</span></div><div class="stat"><b>${percent(metrics.answered_slot_accuracy.model)}</b><span>AI matched the filing</span></div><div class="stat"><b>${percent(metrics.answered_slot_accuracy.majority)}</b><span>Most common earlier answer matched</span></div><div class="stat"><b>${percent(metrics.evidence_exact_rate)}</b><span>AI answers that quoted the story exactly</span></div>`;
    $("#metric-rows").innerHTML = Object.entries(metrics.fields).map(([key, value]) => `<tr><td>${escapeHtml(value.majority_value === undefined ? key : ({crash_partner: "What the car hit", roadway_type: "Road type", other_party_movement: "How the other party moved", injury_severity: "Injury severity"}[key]))}</td><td>${percent(value.coverage.model)}</td><td>${percent(value.answered_slot_accuracy.model)}</td><td>${percent(value.answered_slot_accuracy.majority)}</td><td>${percent(value.answered_slot_accuracy.keyword)}</td><td>${percent(value.all_rows_accuracy.model)}</td><td>${percent(value.all_rows_accuracy.majority)}</td><td>${percent(value.all_rows_accuracy.keyword)}</td></tr>`).join("");
    $("#recording-note").textContent = `${metrics.model_rows} report entries. We used this AI to read the reports (${metrics.recorded_with}). The simple guess uses the most common answer in earlier filings.`;
  };
  const renderReview = (disagreements) => {
    $("#review-list").innerHTML = disagreements.top_pairs.map((pair) => `<article class="review-item"><h3>${escapeHtml(pair.label)}</h3><div><div class="review-pair"><p class="ticked"><small>Company filed</small>${escapeHtml(pair.filed)}</p><p class="ticked"><small>AI answer</small>${escapeHtml(pair.model)}</p></div><details><summary>Example report ${escapeHtml(pair.example.report_id)}</summary><p class="source-text">“${escapeHtml(pair.example.narrative)}”</p></details>${pair.example.evidence ? `<p>Quoted text: <mark class="source-text">“${escapeHtml(pair.example.evidence)}”</mark></p>` : ""}</div><span class="stamp">${pair.count} flagged</span></article>`).join("");
    $("#review-note").textContent = `The AI and the companies disagreed ${disagreements.disagreement_slots} times. We found ${disagreements.pair_count} ways their answers differed across the four questions. The review list includes the first ${disagreements.count_listed} affected entries. Each group shown here includes a real example.`;
  };
  const load = async () => {
    const [demo, metrics, disagreements] = await Promise.all([fetch("data/demo.json").then((response) => response.json()), fetch("data/metrics.json").then((response) => response.json()), fetch("data/disagreements.json").then((response) => response.json())]);
    demo.runs.forEach((run, index) => runSelect.add(new Option(`${run.report_id} / ${run.reporting_entity}`, String(index))));
    renderRun(demo.runs[0]); renderMetrics(metrics); renderReview(disagreements);
    runSelect.addEventListener("change", () => renderRun(demo.runs[Number(runSelect.value)]));
  };
  const prompt = (narrative) => `Extract crash_partner, roadway_type, other_party_movement, and injury_severity from this crash narrative. Return strict JSON with each answer plus an evidence span. Use not stated when silent. Narrative: ${narrative}`;
  $("#save-key").addEventListener("click", () => { const key = $("#api-key").value.trim(); if (!key) { $("#live-status").textContent = "Paste a key before saving."; return; } sessionStorage.setItem(`cna-${$("#provider").value}-key`, key); $("#api-key").value = ""; $("#live-status").textContent = "Key saved for this browser tab only."; });
  $("#run-live").addEventListener("click", async () => { const provider = $("#provider").value; const key = sessionStorage.getItem(`cna-${provider}-key`); const narrative = $("#live-input").value.trim(); if (!key || !narrative) { $("#live-status").textContent = "Save a key and paste a crash story first."; return; } $("#live-status").textContent = "Reading the story..."; try { const url = provider === "anthropic" ? "https://api.anthropic.com/v1/messages" : "https://api.openai.com/v1/chat/completions"; const headers = provider === "anthropic" ? {"content-type":"application/json","x-api-key":key,"anthropic-version":"2023-06-01","anthropic-dangerous-direct-browser-access":"true"} : {"content-type":"application/json","authorization":`Bearer ${key}`}; const body = provider === "anthropic" ? {model:"claude-3-5-haiku-latest",max_tokens:800,messages:[{role:"user",content:prompt(narrative)}]} : {model:"gpt-4o-mini",temperature:0,messages:[{role:"user",content:prompt(narrative)}],response_format:{type:"json_object"}}; const response = await fetch(url, {method:"POST", headers, body:JSON.stringify(body)}); if (!response.ok) throw new Error(`the AI service returned error ${response.status}`); const payload = await response.json(); const text = provider === "anthropic" ? payload.content?.[0]?.text : payload.choices?.[0]?.message?.content; $("#live-status").textContent = text || "The AI service sent back no text."; } catch (error) { $("#live-status").textContent = `It did not work: ${error.message}`; } });
  load().catch((error) => { runResult.textContent = `The saved examples did not load: ${error.message}`; });
})();
