"""Human coding of the error-analysis sample: the coding page, and the comparison of two codings.

``sheet`` builds one offline page per coder from the drawn sample (``build_error_sample.py draw``):
the cases as the coder's files show them (image, ground truth, answer, renderer message or
structural diff), the guide for the coder (error_coding_guide.md, also put beside the page as
GUIDE.md), the coding instructions, and the controls for the codes. The page reads nothing but the
case files, the guide and the instructions, so it names no model and shows nobody else's codes. Each
coder sees the cases in a seeded order of their own. The page saves one file in the form the
instructions give (``<coder>.json``).

``compare`` reads two codings of the sample and reports how far they agree on the primary code:
raw agreement with a Wilson 95% interval, Cohen's kappa, the same per failure class, the table of
one coding's codes against the other's, and the cases that differ with both reasons. A coding is a
coder's file, a folder of such files, or a list of case records with a ``primary`` field.

    python -m analysis.error_coding sheet   --coder H1
    python -m analysis.error_coding compare --a <coding> --b <coding> --out <report path, no suffix>

Default sample folder: analysis/out_paper/error_sample/. The coding pages are copies of the case
files for the coders and go to error_sheets/, which is not tracked.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import html
import json
import random
import re
import shutil
from pathlib import Path

from analysis.failure_sampler import SEED
from analysis.rater_check import kappa, wilson

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "analysis" / "out_paper" / "error_sample"
GUIDE = Path(__file__).with_name("error_coding_guide.md")
SHEETS = ROOT / "error_sheets"
OPEN_CODE = "M?"                                  # a measurement artifact the author must decide
CLASSES = ("compile_fail", "compiled_low_structural")
OUTCOMES = {"compile fail": "compile_fail", "compiled low-structural": "compiled_low_structural"}

_CASE = re.compile(r"# Case (\S+)$")
_HEAD = re.compile(r"Diagram type: (\w+) · tier (\d+) · outcome: (compile fail|compiled low-structural)$")
_ANSWER = re.compile(r"## Answer \((\d+) display-only lines removed; they are in `(\S+)\.stripped\.txt`\)$")
_DIFF = re.compile(r"- (nodes|edges) (matched|missed|spurious) \((\d+)\): (.*)$")
_ITEM = re.compile(r"`(.*?)`( ×\d+)?(?:, (?=`)|$)")
_SOURCE = re.compile(r"(.*answer block: )`(.*)`$")
_TAILS = ("## Renderer", "## Structural diff")


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# the instructions
# --------------------------------------------------------------------------- #
def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split(" | ")]


def codebook_codes(text: str) -> list[dict]:
    """The rows of the instructions' code table: code, name, when to use, secondary only."""
    rows = [_cells(l) for l in text.split("\n") if l.startswith("|")]
    codes = []
    for code, name, use in rows[2:]:
        only = name == "(secondary only)"
        codes.append({"code": code, "name": "" if only else name, "use": use, "secondary_only": only})
    return codes


def _inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)


def markdown_html(text: str) -> str:
    """The instructions as HTML: headings, paragraphs, bullet lists, one-line-row tables and
    fenced blocks, which is all the instructions use."""
    out, para, items, table, code = [], [], [], [], None

    def flush():
        if para:
            out.append("<p>" + _inline(" ".join(para)) + "</p>")
        if items:
            out.append("<ul>" + "".join(f"<li>{_inline(i)}</li>" for i in items) + "</ul>")
        if table:
            head, body = table[0], table[2:]
            out.append("<table><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>"
                                 for r in body) + "</table>")
        para.clear(), items.clear(), table.clear()

    for line in text.split("\n"):
        if code is not None:
            if line.startswith("```"):
                out.append("<pre>" + html.escape("\n".join(code), quote=False) + "</pre>")
                code = None
            else:
                code.append(line)
        elif line.startswith("```"):
            flush()
            code = []
        elif not line.strip():
            flush()
        elif line.startswith("#"):
            flush()
            level = len(line) - len(line.lstrip("#"))
            out.append(f"<h{level + 1}>{_inline(line[level:].strip())}</h{level + 1}>")
        elif line.startswith("|"):
            table.append(_cells(line))
        elif line.startswith("- "):
            items.append(line[2:])
        elif items and line.startswith("  "):
            items[-1] += " " + line.strip()
        else:
            para.append(line.strip())
    flush()
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# the cases
# --------------------------------------------------------------------------- #
def _block(lines: list[str]) -> str:
    """The text of the fenced block in a section: first opening fence to the last closing one."""
    start = lines.index("```plantuml")
    end = max(i for i, l in enumerate(lines) if l == "```")
    return "\n".join(lines[start + 1:end])


def parse_case(text: str) -> dict:
    """One case file of the sample, as its parts."""
    lines = text.split("\n")
    cid = _CASE.match(lines[0]).group(1)
    head = _HEAD.match(lines[2])
    gt_at = lines.index("## Ground truth")
    ans_at = next(i for i, l in enumerate(lines)
                  if i > gt_at and (m := _ANSWER.match(l)) and m.group(2) == cid)
    tail_at = max(i for i, l in enumerate(lines) if l in _TAILS)
    return {"case": cid, "type": head.group(1), "tier": int(head.group(2)),
            "class": OUTCOMES[head.group(3)], "outcome": head.group(3),
            "gt": _block(lines[gt_at:ans_at]), "answer": _block(lines[ans_at:tail_at]),
            "n_stripped": int(_ANSWER.match(lines[ans_at]).group(1)),
            "evidence_title": lines[tail_at][3:],
            "evidence": [l for l in lines[tail_at + 1:] if l.strip()]}


def _code(s: str) -> str:
    return "<code>" + html.escape(s, quote=False) + "</code>"


def _items(rest: str) -> str:
    """The keys of one diff line, each as code. A key may hold a backquote itself."""
    found = _ITEM.findall(rest)
    if ", ".join(f"`{k}`{times}" for k, times in found) != rest:
        return _inline(rest)
    return ", ".join(_code(k) + times for k, times in found)


def evidence_html(lines: list[str]) -> str:
    """The renderer message or the structural diff, escaped, with the scorer's keys and the
    answer's failing line as code."""
    out = []
    for line in lines:
        diff, source = _DIFF.match(line), _SOURCE.match(line)
        if diff:
            part, kind, n, rest = diff.groups()
            out.append(f'<p class="{kind}"><b>{part} {kind} ({n}):</b> {_items(rest)}</p>')
        elif source:
            out.append(f"<p>{_inline(source.group(1))}{_code(source.group(2))}</p>")
        else:
            out.append(f"<p>{_inline(line)}</p>")
    return "".join(out)


def load_cases(sample: Path, ids: list[str]) -> dict:
    cases = {}
    for cid in ids:
        c = parse_case((sample / "cases" / f"{cid}.md").read_text(encoding="utf-8"))
        if c["case"] != cid:
            raise ValueError(f"{cid}.md describes case {c['case']}")
        stripped = (sample / "cases" / f"{cid}.stripped.txt").read_text(encoding="utf-8")
        cases[cid] = {"type": c["type"], "tier": c["tier"], "outcome": c["outcome"],
                      "gt": c["gt"], "answer": c["answer"], "n_stripped": c["n_stripped"],
                      "stripped": stripped.strip("\n"), "evidence_title": c["evidence_title"],
                      "evidence_html": evidence_html(c["evidence"])}
    return cases


def coder_order(ids: list[str], coder: str, seed: int = SEED) -> list[str]:
    order = sorted(ids)
    random.Random(f"{seed}|error-coding|{coder}").shuffle(order)
    return order


# --------------------------------------------------------------------------- #
# the coding page
# --------------------------------------------------------------------------- #
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Coding of failure cases</title>
<style>
:root { --bg:#fff; --fg:#1d1d1f; --muted:#666; --line:#d0d0d0; --accent:#1f5fbf; --sel:#e6eefc;
  --soft:#f6f6f7; --bad:#a4262c; --warn:#8a5a00; }
@media (prefers-color-scheme: dark) { :root { --bg:#1b1b1d; --fg:#ececec; --muted:#a0a0a0;
  --line:#3a3a3d; --accent:#7aa7ff; --sel:#25324a; --soft:#242427; --bad:#ff8a8a; --warn:#e0b060; } }
body { margin:0; background:var(--bg); color:var(--fg); font:15px/1.45 system-ui, sans-serif; }
header, main, #panel, details { max-width:1500px; margin:0 auto; padding:8px 16px; box-sizing:border-box; }
h1 { font-size:18px; margin:4px 0; } h2 { font-size:15px; margin:0 0 4px; }
.muted { color:var(--muted); }
#panel { position:sticky; top:0; z-index:2; background:var(--bg); border-bottom:1px solid var(--line); }
@media (max-height:800px) { #panel { position:static; } }
.row { display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin:4px 0; }
.lab { width:84px; font-weight:600; }
button { font:inherit; padding:5px 10px; border:1px solid var(--line); border-radius:6px;
  background:var(--bg); color:var(--fg); cursor:pointer; }
button.on { background:var(--sel); border-color:var(--accent); font-weight:600; }
button:disabled { opacity:.4; cursor:default; }
textarea { width:100%; box-sizing:border-box; min-height:44px; font:inherit; background:var(--bg);
  color:var(--fg); border:1px solid var(--line); border-radius:6px; padding:6px; }
#hint { min-height:1.45em; } #hint.warn { color:var(--warn); }
#evid { border:1px solid var(--line); border-radius:6px; padding:8px; margin-bottom:10px;
  max-height:32vh; overflow:auto; background:var(--soft); }
#evid p { margin:2px 0; } .missed b, .spurious b { color:var(--bad); }
code { font:13px/1.4 ui-monospace, Consolas, monospace; background:var(--sel); border-radius:3px; padding:0 3px; }
.cols { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:10px; align-items:start; }
body.stacked .cols { grid-template-columns:1fr; }
@media (max-width:900px) { .cols { grid-template-columns:1fr; } }
figure { margin:0; border:1px solid var(--line); border-radius:6px; padding:6px; min-width:0; }
figcaption { font-weight:600; margin-bottom:4px; }
figure.pic { background:#fff; } figure.pic figcaption { color:#333; }
figure img { display:block; max-width:100%; margin:0 auto; cursor:zoom-in; }
pre { margin:0; font:13px/1.4 ui-monospace, Consolas, monospace; white-space:pre-wrap;
  overflow-wrap:anywhere; max-height:70vh; overflow:auto; }
body.stacked pre { max-height:none; }
#stripped { margin-top:6px; border-top:1px solid var(--line); padding-top:6px; }
details summary { cursor:pointer; font-weight:600; }
.book { border:1px solid var(--line); border-radius:6px; padding:4px 14px; margin-top:6px; }
.book h2 { font-size:17px; margin:12px 0 4px; } .book h3 { font-size:15px; margin:12px 0 4px; }
.book table { border-collapse:collapse; } .book th, .book td { border:1px solid var(--line);
  padding:4px 8px; text-align:left; vertical-align:top; }
.book pre { background:var(--soft); padding:8px; border-radius:6px; max-height:none; }
</style></head><body>
<header>
<h1>Coding of failure cases, coder __CODER__</h1>
<p class="muted">New to the task? Read the guide for the coder first, then the coding
instructions. For each case give one primary code, any secondary codes, and one sentence of
evidence. Click the image to open it in full size. The arrow keys move between cases. Your answers
are kept in this browser while you work; at the end press <b>Save answers</b> and send the file to
the author.</p>
</header>
<details id="guide"><summary>Guide for the coder</summary><div class="book">
__GUIDE__
</div></details>
<details id="book"><summary>Coding instructions</summary><div class="book">
__CODEBOOK__
</div></details>
<div id="panel">
<div class="row"><b id="pos"></b><span id="meta"></span><span class="muted" id="done"></span></div>
<div class="row"><span class="lab">Primary</span><span class="row" id="prim"></span></div>
<div class="row"><span class="lab">Secondary</span><span class="row" id="sec"></span></div>
<div id="hint" class="muted"></div>
<textarea id="reason" placeholder="Reason: one sentence of evidence from the case (the line, edge or name that shows the defect)"></textarea>
<div class="row"><label><input type="checkbox" id="ask"> Ask the author</label>
<button id="prev">Back</button><button id="next">Next</button><button id="todo">Next uncoded</button>
<button id="save">Save answers</button><button id="load">Load a saved file</button>
<button id="layout"></button><input type="file" id="file" accept=".json" hidden>
<span class="muted" id="msg"></span></div>
</div>
<main>
<section id="evid"><h2 id="evh"></h2><div id="evb"></div></section>
<div class="cols">
<figure class="pic"><figcaption>Image shown to the model</figcaption><img id="img" alt="input image"></figure>
<figure><figcaption>Ground truth</figcaption><pre id="gt"></pre></figure>
<figure><figcaption id="anscap"></figcaption><pre id="ans"></pre>
<div class="row"><button id="strip"></button></div><pre id="stripped" hidden></pre></figure>
</div>
</main>
<script>
const CODER = "__CODER__";
const IDS = __IDS__;
const CODES = __CODES__;
const OPEN = "__OPEN__";
const CASES = __CASES__;
const STORE = "error-coding-" + CODER;
const $ = id => document.getElementById(id);
let ans = {}; try { ans = JSON.parse(localStorage.getItem(STORE) || "{}"); } catch (e) { ans = {}; }
let i = 0; try { i = Math.max(0, IDS.indexOf(localStorage.getItem(STORE + "-at"))); } catch (e) { i = 0; }
const byCode = {}; CODES.forEach(c => byCode[c.code] = c);
function keep() { try { localStorage.setItem(STORE, JSON.stringify(ans));
  localStorage.setItem(STORE + "-at", IDS[i]); } catch (e) {} }
function cur() { const id = IDS[i]; if (!ans[id]) ans[id] = {}; return ans[id]; }
function button(label, title, on) { const b = document.createElement("button");
  b.textContent = label; b.title = title; b.onclick = on; return b; }
CODES.filter(c => !c.secondary_only).forEach(c =>
  $("prim").appendChild(button(c.code + " " + c.name, c.use, () => pick(c.code))).dataset.c = c.code);
$("prim").appendChild(button(OPEN, "Anything else you would call a measurement artifact: the author decides",
  () => pick(OPEN))).dataset.c = OPEN;
CODES.forEach(c => $("sec").appendChild(button(c.code, (c.name ? c.name + ": " : "") + c.use,
  () => toggle(c.code))).dataset.c = c.code);
function hint(c, a) {
  const h = $("hint"); h.className = "muted";
  if (!a.primary) { h.textContent = "No primary code yet. Hover a code to read when to use it."; return; }
  if (c.outcome === "compile fail" && !["C1", "C2", "C3"].includes(a.primary)) { h.className = "warn";
    h.textContent = "The instructions give a compile fail C1, C2 or C3 as primary."; return; }
  h.textContent = a.primary === OPEN ? OPEN + ": a measurement artifact outside the two stated causes; the author decides."
    : a.primary + " " + byCode[a.primary].name + ": " + byCode[a.primary].use;
}
function show() {
  const id = IDS[i], c = CASES[id], a = ans[id] || {};
  $("pos").textContent = "Case " + (i + 1) + " of " + IDS.length + " (" + id + ")";
  $("meta").textContent = c.type + " diagram · tier " + c.tier + " · " + c.outcome;
  $("done").textContent = "coded: " + IDS.filter(x => ans[x] && ans[x].primary).length;
  $("img").src = "img/" + id + ".png"; $("img").onclick = () => window.open($("img").src, "_blank");
  $("gt").textContent = c.gt; $("ans").textContent = c.answer;
  $("anscap").textContent = "Answer (" + c.n_stripped + " display-only lines removed)";
  $("evh").textContent = c.evidence_title; $("evb").innerHTML = c.evidence_html;
  $("stripped").textContent = c.stripped || "(no lines were removed)";
  $("stripped").hidden = !a.opened_stripped;
  $("strip").textContent = a.opened_stripped ? "Removed lines are shown (recorded as opened)" : "Show the removed lines";
  $("strip").disabled = !!a.opened_stripped;
  document.querySelectorAll("#prim button").forEach(b => b.classList.toggle("on", b.dataset.c === a.primary));
  document.querySelectorAll("#sec button").forEach(b => { b.disabled = b.dataset.c === a.primary;
    b.classList.toggle("on", (a.secondary || []).includes(b.dataset.c)); });
  $("reason").value = a.reason || ""; $("ask").checked = !!a.ask_author;
  hint(c, a);
}
function pick(code) { const a = cur(); a.primary = code;
  a.secondary = (a.secondary || []).filter(x => x !== code);
  if (code === OPEN) a.ask_author = true; keep(); show(); }
function toggle(code) { const a = cur(), s = a.secondary || [];
  a.secondary = s.includes(code) ? s.filter(x => x !== code) : s.concat([code]); keep(); show(); }
function move(d) { i = Math.max(0, Math.min(IDS.length - 1, i + d)); keep(); show(); window.scrollTo(0, 0); }
$("reason").oninput = e => { cur().reason = e.target.value; keep(); };
$("ask").onchange = e => { cur().ask_author = e.target.checked; keep(); };
$("strip").onclick = () => { cur().opened_stripped = true; keep(); show(); };
$("prev").onclick = () => move(-1); $("next").onclick = () => move(1);
$("todo").onclick = () => { const n = IDS.length;
  for (let k = 1; k <= n; k++) { const j = (i + k) % n;
    if (!(ans[IDS[j]] && ans[IDS[j]].primary)) { move(j - i); return; } }
  $("msg").textContent = "Every case has a primary code."; };
function layout(stacked) { document.body.classList.toggle("stacked", stacked);
  $("layout").textContent = stacked ? "Columns side by side" : "Columns one under another";
  try { localStorage.setItem(STORE + "-stacked", stacked ? "1" : ""); } catch (e) {} }
let stacked = false; try { stacked = !!localStorage.getItem(STORE + "-stacked"); } catch (e) {}
layout(stacked);
$("layout").onclick = () => layout(!document.body.classList.contains("stacked"));
document.addEventListener("keydown", e => {
  if (["TEXTAREA", "INPUT"].includes(e.target.tagName) || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === "ArrowRight") move(1); else if (e.key === "ArrowLeft") move(-1); });
function result() { const out = {};
  for (const id of IDS.slice().sort()) { const a = ans[id]; if (!a || !a.primary) continue;
    out[id] = {primary: a.primary, secondary: a.secondary || [], reason: (a.reason || "").trim(),
      opened_stripped: !!a.opened_stripped, ask_author: !!a.ask_author}; }
  return out; }
$("save").onclick = () => {
  const out = result(), n = Object.keys(out).length;
  const noReason = Object.keys(out).filter(x => !out[x].reason).length;
  const url = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1) + "\\n"], {type: "application/json"}));
  const link = document.createElement("a"); link.href = url; link.download = CODER + ".json"; link.click();
  $("msg").textContent = "Saved " + n + " of " + IDS.length + " cases" +
    (n < IDS.length ? "; without a primary code: " + (IDS.length - n) : "") +
    (noReason ? "; without a reason: " + noReason : "") + "."; };
$("load").onclick = () => $("file").click();
$("file").onchange = e => { const f = e.target.files[0]; if (!f) return;
  f.text().then(t => { const got = JSON.parse(t); let n = 0;
    for (const id of IDS) if (got[id] && got[id].primary) { ans[id] = got[id]; n++; }
    keep(); show(); $("msg").textContent = "Loaded " + n + " cases from " + f.name + "."; })
   .catch(() => { $("msg").textContent = "This file could not be read."; });
  e.target.value = ""; };
show();
</script></body></html>
"""


def _js(obj) -> str:
    """JSON for a script element: no character that could end the element or a line."""
    return (json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def sheet_html(coder: str, order: list[str], cases: dict, codebook: str, guide: str) -> str:
    page = (PAGE.replace("__CODER__", coder).replace("__OPEN__", OPEN_CODE)
            .replace("__GUIDE__", markdown_html(guide))
            .replace("__CODEBOOK__", markdown_html(codebook))
            .replace("__CODES__", _js(codebook_codes(codebook)))
            .replace("__IDS__", _js(order)))
    return page.replace("__CASES__", _js({cid: cases[cid] for cid in order}))


def build_sheet(sample: Path, coder: str, sheet_dir: Path, guide: Path = GUIDE) -> None:
    """One coder's folder: index.html, GUIDE.md and img/<case>.png, from the case files, the guide
    and the instructions only. Nothing in it names a model, a run or a test key."""
    keys = json.loads((sample / "keys.json").read_text(encoding="utf-8"))
    if sha256(sample / "error_codebook.md") != keys["codebook_sha256"]:
        raise SystemExit("the codebook differs from the one the sample was drawn with")
    ids = [c["case"] for c in keys["cases"]]
    img = sheet_dir / "img"
    img.mkdir(parents=True, exist_ok=True)
    for cid in ids:
        shutil.copyfile(sample / "cases" / f"{cid}.png", img / f"{cid}.png")
    codebook = (sample / "error_codebook.md").read_text(encoding="utf-8")
    shutil.copyfile(guide, sheet_dir / "GUIDE.md")
    (sheet_dir / "index.html").write_text(
        sheet_html(coder, coder_order(ids, coder, keys["seed"]), load_cases(sample, ids), codebook,
                   guide.read_text(encoding="utf-8")),
        encoding="utf-8")


def cmd_sheet(args) -> None:
    sample, sheets = Path(args.sample), Path(args.sheets)
    for coder in args.coder:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", coder):
            raise SystemExit(f"coder id {coder!r}: use letters, digits, '-' and '_' only")
        d = sheets / coder
        if d.exists():
            shutil.rmtree(d)
        build_sheet(sample, coder, d)
        shutil.make_archive(str(sheets / f"coding_{coder}"), "zip", root_dir=sheets, base_dir=coder)
        print(f"sheet {coder}: {d / 'index.html'} and {sheets / f'coding_{coder}.zip'}")


# --------------------------------------------------------------------------- #
# the comparison
# --------------------------------------------------------------------------- #
def read_coding(path, ids: list[str], codes: list[str]) -> dict:
    """{case: {"primary", "reason"}} for every case of the sample. ``path`` is a coder's file, a
    folder of such files, or a list of case records."""
    path = Path(path)
    got = {}
    for f in (sorted(path.glob("*.json")) if path.is_dir() else [path]):
        data = json.loads(f.read_text(encoding="utf-8"))
        got.update({r["case"]: r for r in data} if isinstance(data, list) else data)
    unknown = sorted(set(got) - set(ids))
    if unknown:
        raise ValueError(f"{path}: unknown cases, e.g. {unknown[:5]}")
    missing = [cid for cid in ids if cid not in got]
    if missing:
        raise ValueError(f"{path}: {len(missing)} cases have no code, e.g. {missing[:5]}")
    out = {}
    for cid in ids:
        primary = got[cid].get("primary")
        if primary not in codes and primary != OPEN_CODE:
            raise ValueError(f"{path}: case {cid} has the primary code {primary!r}")
        out[cid] = {"primary": primary, "reason": got[cid].get("reason", "")}
    return out


def _agreement(a: list, b: list) -> dict:
    k = kappa(a, b)
    k["ci95"] = wilson(k["agree"], k["n"])
    return k


def compare(cases: list[dict], a: dict, b: dict, codes: list[str]) -> dict:
    """Agreement of two codings on the primary code. ``cases`` are the key's case records."""
    ids = [c["case"] for c in cases]
    used = [c for c in codes + [OPEN_CODE] if any(c in (a[i]["primary"], b[i]["primary"]) for i in ids)]
    table = collections.Counter((a[i]["primary"], b[i]["primary"]) for i in ids)
    rep = {"n_cases": len(ids),
           "all": _agreement([a[i]["primary"] for i in ids], [b[i]["primary"] for i in ids]),
           "by_class": {}, "codes": used,
           "table": [[table[(x, y)] for y in used] for x in used],
           "differ": [{"case": c["case"], "type": c["primary_type"], "tier": c["tier"],
                       "class": c["class"], "a": a[c["case"]], "b": b[c["case"]]}
                      for c in cases if a[c["case"]]["primary"] != b[c["case"]]["primary"]]}
    for cls in CLASSES:
        sub = [c["case"] for c in cases if c["class"] == cls]
        rep["by_class"][cls] = _agreement([a[i]["primary"] for i in sub], [b[i]["primary"] for i in sub])
    return rep


def _line(k: dict) -> str:
    if not k["n"]:
        return "no cases"
    kap = "–" if k["kappa"] is None else f"{k['kappa']:.3f}"
    lo, hi = k["ci95"]
    return (f"{k['agree']} of {k['n']} ({k['raw']:.3f}, 95% interval {lo:.3f} to {hi:.3f}); "
            f"Cohen's kappa {kap}")


def _cell(s: str) -> str:
    return " ".join(str(s).split()).replace("|", "\\|")


def compare_markdown(rep: dict, la: str, lb: str) -> str:
    L = [f"# Error-analysis sample: {la} against {lb}", "",
         f"{rep['n_cases']} cases, each with one primary code from each coding.", "",
         "## Agreement on the primary code", "",
         "| Cases | Same primary code |", "|---|---|",
         f"| All | {_line(rep['all'])} |"]
    L += [f"| {cls} | {_line(k)} |" for cls, k in rep["by_class"].items()]
    L += ["", f"## Primary codes: {la} in rows, {lb} in columns", "",
          f"| {la} \\ {lb} | " + " | ".join(rep["codes"]) + " | total |",
          "|---|" + "---|" * (len(rep["codes"]) + 1)]
    for code, row in zip(rep["codes"], rep["table"]):
        L.append(f"| {code} | " + " | ".join(str(n) for n in row) + f" | {sum(row)} |")
    L.append("| total | " + " | ".join(str(sum(col)) for col in zip(*rep["table"]))
             + f" | {rep['n_cases']} |")
    L += ["", f"## Cases that differ ({len(rep['differ'])})", "",
          f"| Case | Type | Tier | Class | {la} | {lb} |", "|---|---|---|---|---|---|"]
    for d in rep["differ"]:
        L.append(f"| {d['case']} | {d['type']} | {d['tier']} | {d['class']} | "
                 f"{d['a']['primary']}: {_cell(d['a']['reason'])} | "
                 f"{d['b']['primary']}: {_cell(d['b']['reason'])} |")
    return "\n".join(L) + "\n"


def cmd_compare(args) -> None:
    sample = Path(args.sample)
    keys = json.loads((sample / "keys.json").read_text(encoding="utf-8"))
    book = codebook_codes((sample / "error_codebook.md").read_text(encoding="utf-8"))
    codes = [c["code"] for c in book if not c["secondary_only"]]
    ids = [c["case"] for c in keys["cases"]]
    la, lb = args.label_a or Path(args.a).stem, args.label_b or Path(args.b).stem
    rep = compare(keys["cases"], read_coding(args.a, ids, codes), read_coding(args.b, ids, codes), codes)
    rep = {"a": la, "b": lb, **rep}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n",
                                        encoding="utf-8")
    out.with_suffix(".md").write_text(compare_markdown(rep, la, lb), encoding="utf-8")
    print(f"{la} against {lb}: same primary code in {_line(rep['all'])}")
    print(out.with_suffix(".md"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("--sample", type=Path, default=SAMPLE)
    s.add_argument("--coder", action="append", required=True, help="coder id; repeat for more coders")
    s.add_argument("--sheets", type=Path, default=SHEETS)
    s.set_defaults(func=cmd_sheet)
    c = sub.add_parser("compare")
    c.add_argument("--sample", type=Path, default=SAMPLE)
    c.add_argument("--a", type=Path, required=True)
    c.add_argument("--b", type=Path, required=True)
    c.add_argument("--label-a")
    c.add_argument("--label-b")
    c.add_argument("--out", type=Path, required=True, help="report path without a suffix")
    c.set_defaults(func=cmd_compare)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
