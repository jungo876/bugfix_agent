const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const diffLines = (text) => text.split("\n").map((l) =>
  /^\+(?!\+\+)/.test(l) ? `<span class="add">${esc(l)}</span>` : /^-(?!--)/.test(l) ? `<span class="del">${esc(l)}</span>` : esc(l)).join("\n");

let runs = [], current = 0, timer = null;

function toolHtml(t) {
  const i = t.input;
  let head = `<span class="name">${esc(t.name)}</span> `, body = "", cls = t.is_error ? "err" : "";
  if (t.name === "bash") {
    head += `<code>${esc(i.command)}</code>`;
    if (!/^\[exit code 0\]/.test(t.output)) cls = "err";
    body = `<pre>${esc(t.output)}</pre>`;
  } else if (t.name === "edit_file") {
    head += `<code>${esc(i.path)}</code>`;
    const before = i.old_str.split("\n"), after = i.new_str.split("\n");
    let a = 0; while (a < before.length && a < after.length && before[a] === after[a]) a++;
    const line = (c) => (l) => `${c}${l}`;
    body = `<pre>${diffLines([...before.slice(0, a).map(line(" ")), ...before.slice(a).map(line("-")), ...after.slice(a).map(line("+"))].join("\n"))}</pre>`;
  } else if (t.name === "finish") {
    head = `<span class="name">finish</span> <code>${esc(i.summary)}</code>`;
    cls = t.is_error ? "err" : "ok";
    body = `<pre>${esc(t.output)}</pre>`;
  } else {
    head += `<code>${esc(i.path || i.pattern || ".")}</code>`;
    body = `<details><summary>Show output</summary><pre>${esc(t.output)}</pre></details>`;
  }
  return `<div class="tool ${cls}">${head}${body}</div>`;
}

function show(index) {
  clearInterval(timer); timer = null; current = index;
  document.querySelectorAll("#tabs button").forEach((b, i) => { b.setAttribute("aria-selected", i === index); b.tabIndex = i === index ? 0 : -1; });
  const r = runs[index];
  $("#run").innerHTML = `
    <h2>${esc(r.title)}</h2><p class="note">${esc(r.point)} Benchmark task ${esc(r.task)}.</p>
    <details ${r.id === "hostile-issue" ? "open" : ""}><summary>The bug report the agent was given</summary><pre>${esc(r.issue)}</pre></details>
    <div class="controls"><button class="primary" id="play">Replay step by step</button><button id="all" hidden>Show all steps</button></div>
    <div id="steps">${r.steps.map((s, n) => `<div class="step" data-part><div class="n">${n + 1}</div><div><div>${esc(s.text)}</div>${s.tools.map(toolHtml).join("")}</div></div>`).join("")}
      <div data-part class="done"><p><b>Verified by the harness, then graded on hidden tests the agent never saw.</b></p><pre>${esc(r.hidden)}</pre></div>
      <div data-part><h3>The patch it produced</h3><pre>${diffLines(r.diff.trimEnd())}</pre></div></div>`;
  $("#play").onclick = play; $("#all").onclick = showAll;
}

const parts = () => [...document.querySelectorAll("[data-part]")];
function showAll() { clearInterval(timer); timer = null; parts().forEach((p) => (p.hidden = false)); $("#all").hidden = true; $("#play").disabled = false; }
function play() {
  const list = parts(); let i = 0;
  list.forEach((p) => (p.hidden = true)); $("#all").hidden = false; $("#play").disabled = true;
  const next = () => { if (i >= list.length) return showAll(); list[i++].hidden = false; };
  next(); clearInterval(timer); timer = setInterval(next, 2600);
}

fetch("/runs.json").then((r) => r.json()).then((data) => {
  runs = data;
  $("#tabs").innerHTML = runs.map((r) => `<button role="tab"><b>${esc(r.label)}</b><span>${esc(r.title)}</span></button>`).join("");
  document.querySelectorAll("#tabs button").forEach((b, i) => {
    b.onclick = () => { history.replaceState(null, "", "#" + runs[i].id); show(i); };
    b.onkeydown = (e) => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { const n = (i + d + runs.length) % runs.length; $(`#tabs button:nth-child(${n + 1})`).click(); $(`#tabs button:nth-child(${n + 1})`).focus(); } };
  });
  show(Math.max(0, runs.findIndex((r) => "#" + r.id === location.hash)));
}).catch(() => { $("#run").textContent = "The recordings could not be loaded. Please refresh the page."; });
