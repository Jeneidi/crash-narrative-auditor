(() => {
  const $ = (selector) => document.querySelector(selector);
  const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[char]));
  const percent = (value) => `${(value * 100).toFixed(1)}%`;
  const FIELDS = [["crash_partner", "What the car hit"], ["roadway_type", "Road type"], ["other_party_movement", "How the other party moved"], ["injury_severity", "Injury severity"], ["all", "All four"]];
  const METHODS = ["full method", "words only", "reader alone", "first version", "most common answer"];
  const FIRST = 10;

  const highlight = (story, quotes) => {
    const spans = [...new Set(quotes.filter(Boolean))].sort((a, b) => b.length - a.length);
    if (!spans.length) return escapeHtml(story);
    const pattern = new RegExp(`(${spans.map((span) => escapeHtml(span).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "g");
    return escapeHtml(story).replace(pattern, "<mark>$1</mark>");
  };
  const renderMetrics = ({methods}) => {
    const stat = (name, text) => `<div class="stat"><b>${percent(methods[name].all)}</b><span>${text}</span></div>`;
    $("#headline-stats").innerHTML = stat("full method", "This tool") + stat("words only", "Simple text model") + stat("first version", "First version of this tool") + stat("most common answer", "Always guessing the most common answer");
    $("#metric-rows").innerHTML = FIELDS.map(([key, label]) => `<tr><td>${label}</td>${METHODS.map((name) => `<td>${percent(methods[name][key])}</td>`).join("")}</tr>`).join("");
  };
  const flagHtml = (flag, index) => `<article class="review-item"><h3>${index + 1}. ${escapeHtml(flag.question)}</h3><div><div class="review-pair"><p class="ticked"><small>Company filed</small>${escapeHtml(flag.filed)}</p><p class="ticked"><small>Story says</small>${escapeHtml(flag.should_be)}</p></div><p class="flag-why">${escapeHtml(flag.why)}</p><p>Quote: <mark class="source-text">“${escapeHtml(flag.quote)}”</mark></p><details><summary>${escapeHtml(flag.company)}, report ${escapeHtml(flag.report_id)}</summary><p class="source-text">${highlight(flag.story, [flag.quote])}</p>${flag.defence.toLowerCase() === "none" ? "" : `<p>Best defence of the filed answer: ${escapeHtml(flag.defence)}</p>`}</details></div><span class="stamp ${flag.second_reading === "ruled_out" ? "" : "open"}">${flag.second_reading === "ruled_out" ? "Held up" : "Can be defended"}</span></article>`;
  const renderFlags = (flags) => {
    $("#review-list").innerHTML = flags.slice(0, FIRST).map(flagHtml).join("");
    $("#show-all").addEventListener("click", () => {
      $("#review-list").insertAdjacentHTML("beforeend", flags.slice(FIRST).map((flag, i) => flagHtml(flag, i + FIRST)).join(""));
      $("#show-all").hidden = true;
      $("#review-list").children[FIRST].querySelector("summary").focus({preventScroll: true});
    });
  };
  const renderReport = (report) => {
    $("#run-result").innerHTML = `<div class="run-story"><p class="label">${escapeHtml(report.company)} / ${escapeHtml(report.report_id)} / ${escapeHtml(report.submitted)}</p><p class="source-text">${highlight(report.story, report.fields.map((field) => field.quote))}</p></div><div class="run-answers">${report.fields.map((field) => `<div class="answer"><div class="answer-head"><b>${escapeHtml(field.question)}</b><span class="stamp ${field.expected === field.filed ? "open" : ""}">${field.expected === field.filed ? "As expected" : "Not as expected"}</span></div><p class="ticked">${escapeHtml(field.filed)}</p><p>Tool expected: ${escapeHtml(field.expected)} (${Math.round(field.sure * 100)}% sure)</p><p>${field.quote ? `AI read: ${escapeHtml(field.read)}, <mark class="source-text">“${escapeHtml(field.quote)}”</mark>` : "The story does not say."}</p></div>`).join("")}</div>`;
  };
  const load = async () => {
    const response = await fetch("data/site.json");
    if (!response.ok) throw new Error(`error ${response.status}`);
    const {metrics, flags, examples} = await response.json();
    renderMetrics(metrics.filing_match);
    renderFlags(flags);
    const select = $("#run-select");
    examples.forEach((report, index) => select.add(new Option(`${report.report_id} / ${report.company}`, String(index))));
    select.addEventListener("change", () => renderReport(examples[Number(select.value)]));
    renderReport(examples[0]);
  };
  load().catch((error) => { $("#run-result").textContent = `The saved results did not load: ${error.message}`; });
})();
