const INDEX = [{"slug":"overview","group":"Start","title":"What AXIOM-0 is","lede":"A small language whose client is a language model: contracts first, a verifier second, effects only through named capabilities."},{"slug":"status","group":"Start","title":"Status","lede":"Research preview v0.9.0-alpha. Phases close only when an external auditor re-runs the attack matrix."},{"slug":"quickstart","group":"Start","title":"Quickstart","lede":"Install the toolchain, check one capsule, and run the test suite that the phase gates actually use."},{"slug":"capsule","group":"Language","title":"Anatomy of a capsule","lede":"One header, one node, a contract, a flat body, a single return. That is the whole surface you need before opcodes."},{"slug":"contracts","group":"Language","title":"Contracts","lede":"PRE, POST, INV, and TEST are the specification. The body is an implementation someone else — or you, later — must not silently weaken."},{"slug":"proof","group":"Proof","title":"What PROVED means","lede":"After phase 19, PROVED is a bit-vector fact about Int64, not a fact about mathematical integers."},{"slug":"taint","group":"Trust","title":"Taint","lede":"Origin rides with the value. A helper return, a channel, a record field, and a type alias do not wash it off."},{"slug":"effects","group":"Trust","title":"Capabilities","lede":"An effect is a name on a policy the operator signed. The capsule does not grant itself that policy."},{"slug":"abstention","group":"Trust","title":"Abstention","lede":"If the model does not know, the type should say so. A scalar OUT cannot smuggle an Escalated result."},{"slug":"backends","group":"Machine","title":"Backends","lede":"One reference runtime. Everything else is labeled by how much of it has actually executed."},{"slug":"agents","group":"Machine","title":"Agents","lede":"Check and run are usable today. A network of models exchanging proofs is phase 24, closed in the 0.9.0-alpha cycle (authenticated axucan2 dispatch)."},{"slug":"governance","group":"Project","title":"How a phase closes","lede":"The person who writes the patch does not grade it. That rule is the only reason the status table is worth reading."},{"slug":"limits","group":"Project","title":"Limits of 0.9.x","lede":"Read this before you design a system on top of the language."}];
const q = document.querySelector("[data-search]");
const hits = document.querySelector("[data-hits]");
const here = location.pathname.includes("/study/") ? "" : "study/";
if (q && hits) {
  q.addEventListener("input", () => {
    const s = q.value.trim().toLowerCase();
    hits.innerHTML = "";
    if (!s) { hits.hidden = true; return; }
    const found = INDEX.filter((p) => (p.title + " " + p.group + " " + p.lede).toLowerCase().includes(s)).slice(0, 8);
    hits.hidden = false;
    if (!found.length) {
      hits.innerHTML = "<li><a>No page matches.</a></li>";
      return;
    }
    hits.innerHTML = found.map((p) => '<li><a href="' + here + p.slug + '.html"><small>' + p.group + '</small>' + p.title + '</a></li>').join("");
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { q.value = ""; hits.hidden = true; } });
}
const openBtn = document.querySelector("[data-open]");
const drawer = document.querySelector("[data-drawer]");
if (openBtn && drawer) {
  openBtn.addEventListener("click", () => drawer.classList.add("open"));
  drawer.addEventListener("click", (e) => {
    if (e.target === drawer || e.target.closest("a") || e.target.closest("[data-close]")) drawer.classList.remove("open");
  });
}
const area = document.querySelector("[data-src]");
const go = document.querySelector("[data-check]");
const verdict = document.querySelector("[data-verdict]");
function check(t) {
  const problems = [];
  if (!/^!AXIOM v0\.1 @\w+/m.test(t)) problems.push("missing !AXIOM v0.1 header");
  if (!/@node #\w+/.test(t)) problems.push("missing @node capsule");
  if (!/PRE:/.test(t)) problems.push("missing PRE");
  if (!/POST:/.test(t)) problems.push("missing POST — a proof of nothing");
  if (!/BODY:/.test(t)) problems.push("missing BODY");
  if (!/RET /.test(t)) problems.push("missing RET");
  const pre = (t.match(/PRE:\s*(.+)/) || [])[1] || "";
  // Generic interval emptiness per variable over simple numeric comparisons
  // (x > 5 AND x < 3, 0 >= x AND x > 2, ...), not just the x>0/x<0 shape.
  const bounds = {};
  const applyBound = (name, op, v) => {
    const b = (bounds[name] ||= { lo: -Infinity, loStrict: false, hi: Infinity, hiStrict: false });
    if (op === ">=") { if (v > b.lo) { b.lo = v; b.loStrict = false; } }
    else if (op === ">") { if (v >= b.lo) { b.lo = v; b.loStrict = true; } }
    else if (op === "<=") { if (v < b.hi) { b.hi = v; b.hiStrict = false; } }
    else if (op === "<") { if (v <= b.hi) { b.hi = v; b.hiStrict = true; } }
    else if (op === "==") {
      if (v > b.lo) { b.lo = v; b.loStrict = false; }
      if (v < b.hi) { b.hi = v; b.hiStrict = false; }
    }
  };
  for (const m of pre.matchAll(/([A-Za-z_][A-Za-z0-9_]*)\s*(>=|<=|>|<|==)\s*(-?\d+(?:\.\d+)?)/g)) applyBound(m[1], m[2], parseFloat(m[3]));
  const flipOp = { "<": ">", ">": "<", "<=": ">=", ">=": "<=", "==": "==" };
  for (const m of pre.matchAll(/(?<![\d.])(-?\d+(?:\.\d+)?)\s*(>=|<=|>|<|==)\s*([A-Za-z_][A-Za-z0-9_]*)/g)) applyBound(m[3], flipOp[m[2]], parseFloat(m[1]));
  for (const b of Object.values(bounds)) {
    if (b.lo > b.hi || (b.lo === b.hi && (b.loStrict || b.hiStrict))) { problems.push("contradictory PRE — the toolchain rejects this as vacuous"); break; }
  }
  if (problems.length) return { ok: false, text: problems.join(" · ") };
  return { ok: true, text: "Shape is complete. This page does not prove it. Proof runs in axiom check, with Z3." };
}
if (area && go && verdict) {
  go.addEventListener("click", () => {
    const r = check(area.value);
    verdict.textContent = r.text;
    verdict.className = "verdict " + (r.ok ? "ok" : "bad");
  });
}
