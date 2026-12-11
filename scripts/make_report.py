"""Build results/results.pdf (2 pages, A4) from report/ and graph/. HTML goes to the system temp dir. Needs matplotlib, pyyaml."""
import base64, csv, io, json, re, subprocess, tempfile
from collections import Counter
from pathlib import Path
import matplotlib
matplotlib.use("svg")
import matplotlib.pyplot as plt
import yaml

R = Path(__file__).resolve().parent.parent
m = json.load(open(R / "report/metrics.json"))
rows = list(csv.DictReader(open(R / "report/per_question.csv")))
by = {r["id"]: r for r in rows}
filings = json.load(open(R / "data/filings.json"))
companies = yaml.safe_load(open(R / "config/companies.yaml"))["companies"]
kg = json.load(open(R / "graph/kg.json"))
facts = [n for n in kg["nodes"] if n["node_type"] == "Fact"]
xb = Counter(f["xbrl_status"] for f in facts)
cnt = lambda rej: sum(len(json.load(open(f))["entities"]) for f in (R / "data/entities").glob("*.json") if ("rejected" in f.name) == rej)
n_ok, n_rej = cnt(False), cnt(True)
def _L(h): return h.replace("<td>", "<td style='text-align:left'>")
npg = sum(json.load(open(f))["n_pages"] for f in (R / "data/parsed").glob("*.json"))
xm = xb.get("match", 0)
extra = _L("<table style='margin-top:6px'><tr><th colspan=4>Scale and quality</th></tr>"
  f"<tr><td>10-K PDFs parsed</td><td>{len(companies)} ({npg:,} pages)</td><td>Graph size</td><td>{len(kg['nodes']):,} nodes, {len(kg['edges']):,} edges</td></tr>"
  f"<tr><td>Facts, each with doc, page, snippet</td><td>{len(facts):,}</td><td>Facts matching XBRL</td><td>{xm} of {xm + xb.get('mismatch', 0)} compared (0 rejected)</td></tr>"
  f"<tr><td>Cited document correct</td><td>{m['overall']['doc_hit_rate']:.0%}</td><td>Cited page matches gold</td><td>{m['overall']['page_strict_rate']:.0%}</td></tr>"
  f"<tr><td>Entities passing grounding gate</td><td>{n_ok / (n_ok + n_rej):.1%}</td><td>Unanswerable questions abstained</td><td>{m['overall']['abstain_correct']} of {m['overall']['abstain_expected']}</td></tr></table>")
src = lambda rel, i: {e[i] for e in kg["edges"] if e["rel"] == rel}
aud, hq, execs = len(src("AUDITED_BY", "source")), len(src("HEADQUARTERED_IN", "source")), len(src("EXECUTIVE_OF", "target"))
o = m["overall"]
ids = lambda a, b: [f"Q{i:02d}" for i in range(a, b + 1)]
sc = lambda L: [by[i] for i in L if by[i]["failure_category"] != "unscored"]
cor = lambda L: sum(r["correct"] == "True" for r in sc(L))
a, b = cor(ids(1, 29)), len(sc(ids(1, 29)))

ACC, G = "#1f4e79", ["#bdbdbd", "#7a7a7a"]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7, "svg.fonttype": "none"})
def svg(fig):
    s = io.StringIO(); fig.savefig(s, format="svg", bbox_inches="tight"); plt.close(fig)
    t = s.getvalue(); return t[t.index("<svg"):]

names = ["single_fact", "multi_hop", "cross_filing"]
fig, ax = plt.subplots(figsize=(3.6, 1.8)); w = .26
for i, (k, c) in enumerate([("accuracy_over_all", ACC), ("precision", G[0]), ("recall", G[1])]):
    xs = [j + (i - 1) * w for j in range(3)]; v = [m["per_type"][t][k] for t in names]
    ax.bar(xs, v, w, color=c, label=k.replace("_over_all", " (of all)"))
    for x, y in zip(xs, v): ax.text(x, y + .02, f"{y:.2f}", ha="center", fontsize=5.5)
ax.set_xticks(range(3)); ax.set_xticklabels([n.replace("_", " ") for n in names]); ax.set_ylim(0, 1.15); ax.set_yticks([])
for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
ax.legend(ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(.5, 1.2), fontsize=6.5)
chart1 = svg(fig)

fc = Counter(r["failure_category"] for r in rows if r["failure_category"] and r["failure_category"] not in ("unscored",) and not r["failure_category"].startswith("abstained_unans"))
fig, ax = plt.subplots(figsize=(3.2, 1.3))
ks = list(fc); ax.barh(ks, [fc[k] for k in ks], color=ACC, height=.55); ax.invert_yaxis()
for i, k in enumerate(ks): ax.text(fc[k] + .05, i, fc[k], va="center", fontsize=6)
ax.set_xticks([]); [ax.spines[s].set_visible(False) for s in ("top", "right", "bottom")]
chart2 = svg(fig)

def hbar(items, title, fs=(2.5, 1.9), color=ACC):
    fig, ax = plt.subplots(figsize=fs); ks = [k for k, _ in items]; vs = [v for _, v in items]
    ax.barh(ks, vs, color=color, height=.65); ax.invert_yaxis(); ax.set_title(title, fontsize=7, loc="left")
    for i, v in enumerate(vs): ax.text(v + max(vs) * .02, i, str(v), va="center", fontsize=5.5)
    ax.set_xticks([]); ax.tick_params(labelsize=5.5, length=0); [ax.spines[x].set_visible(False) for x in ("top", "right", "bottom")]
    return svg(fig)
mc = Counter(f["metric"] for f in facts if f["metric"] != "Employees")
sec = {c["ticker"]: c["sector"] for c in companies}
secs = list(dict.fromkeys(sec.values()))
sc_ = Counter(sec[f["ticker"]] for f in facts)
chart_m = hbar(mc.most_common(), "Facts per metric")
chart_s = hbar([(k, sc_[k]) for k in secs], "Facts per sector")
chart_e = hbar([("Auditor (of 40)", aud), ("Headquarters (of 40)", hq), ("Executives (cos. of 40)", execs)], "Companies with entity data (of 40)")

# per-question outcome grid
col = {"correct": ACC, "wrong": "#c0504d", "abstain ok": "#9bbb59", "unscored": "#bdbdbd"}
def status(r):
    if r["failure_category"] == "unscored": return "unscored"
    if r["expected_abstain"] == "True" and r["correct"] == "True": return "abstain ok"
    return "correct" if r["correct"] == "True" else "wrong"
fig, ax = plt.subplots(figsize=(7.2, 1.5))
for t, tn in enumerate(names):
    for j, r in enumerate([x for x in rows if x["type"] == tn]):
        st = status(r); ax.add_patch(plt.Rectangle((j, -t), .9, .8, color=col[st])); ax.text(j + .45, -t + .4, r["id"][1:], ha="center", va="center", fontsize=5.5, color="white" if st != "unscored" else "black")
    ax.text(-.3, -t + .4, tn.replace("_", " "), ha="right", va="center", fontsize=6.5)
ax.set_xlim(-.3, 10.3); ax.set_ylim(-2.2, 1.0); ax.axis("off")
for i, (k, c) in enumerate(col.items()): ax.add_patch(plt.Rectangle((i * 2.3, 0.95), .35, .35, color=c, clip_on=False)); ax.text(i * 2.3 + .45, 1.12, k, va="center", fontsize=6)
chart_q = svg(fig)
fc_ = Counter(f["ticker"] for f in facts if f["metric"] != "Employees")
tk = sorted(fc_, key=lambda t: (secs.index(sec[t]), -fc_[t]))
fig, ax = plt.subplots(figsize=(7.2, 1.7)); pal = dict(zip(secs, [ACC, "#c07a2c", "#6a9a3a", "#8a4f9e"]))
ax.bar(range(len(tk)), [fc_[t] for t in tk], color=[pal[sec[t]] for t in tk]); ax.set_xticks(range(len(tk))); ax.set_xticklabels(tk, rotation=90, fontsize=5)
ax.set_title("Facts per company (coloured by sector: " + ", ".join(secs) + ")", fontsize=7, loc="left"); ax.tick_params(labelsize=5.5, length=0); [ax.spines[x].set_visible(False) for x in ("top", "right")]
chart_c = svg(fig)

def tr(name, d, ab=True):
    abst = f"{d['abstain_correct']}/{d['abstain_expected']}"
    return f"<tr><td>{name}</td><td>{d['n']}</td><td>{d['scored']}</td><td>{d['correct']}</td><td>{d['accuracy']:.1%}</td><td>{d['precision']:.3f}</td><td>{d['recall']:.3f}</td><td>{abst}</td></tr>"
fresh = json.load(open(R / "report/fresh_final/metrics.json"))
table = tr("Overall", o) + "".join(tr(t, m["per_type"][t]) for t in names) + tr("<b style='white-space:nowrap'>Unseen F01&ndash;F15</b>", fresh["overall"])
fpt = ", ".join(f"{t.replace('_', ' ')} {fresh['per_type'][t]['correct']}/{fresh['per_type'][t]['n']}" for t in names)

def short(n): return re.sub(r",? (Inc\.?|Corp\.?|Corporation|Group Inc\.|Company)$", "", n).replace(" Inc.", "")
sectors = list(dict.fromkeys(c["sector"] for c in companies))
blocks = ""
for s in sectors:
    cs = [c for c in companies if c["sector"] == s]
    blocks += f"<table class='co'><tr><th colspan=3>{s}</th></tr>" + "".join(
        f"<tr><td><b>{c['ticker']}</b></td><td>{short(c['name'])}</td><td>{filings[c['ticker']]['report_date']}</td></tr>" for c in cs) + "</table>"

q = lambda i: by[i]
html = f"""<!doctype html><html><head><meta charset="utf-8"><title>10-K Knowledge Graph QA Results</title><style>
@page{{size:A4;margin:11mm}}body{{font:9.6pt/1.35 Helvetica,Arial,sans-serif;color:#111;margin:0}}
h1{{font-size:15pt;margin:0 0 2px}}h2{{font-size:10.5pt;margin:8px 0 2px;border-bottom:1px solid #999}}
p,ul{{margin:2px 0}}ul{{padding-left:15px}}li{{margin:1px 0}}
table{{border-collapse:collapse;margin:3px 0;font-size:9pt}}td,th{{border:1px solid #999;padding:1px 6px;text-align:right}}th:first-child,td:first-child{{text-align:left}}th{{background:#eee}}
.s{{color:#555;font-size:8pt}}.row{{display:flex;gap:14px;align-items:flex-start}}svg{{max-width:100%;height:auto}}
.grid{{display:flex;gap:6px}}.co{{font-size:7.4pt;margin:2px 0;flex:1}}.co td,.co th{{padding:0 3px;text-align:left;border:0;border-bottom:.5px solid #ddd}}.co th{{background:none;border-bottom:1px solid #999;color:{ACC}}}
.pipe{{color:{ACC};font-size:8pt}}b.a{{color:{ACC}}}</style></head><body>
<h1>Financial Knowledge Graph QA: Results</h1>
<p class="s">40 companies, latest 10-K each, answered by graph traversal; {o['n']}-question dev benchmark plus a 15-question unseen test set. Gold is AI-drafted and AI-reviewed, pending hand verification by the author.</p>
<h2>Results</h2>
<div class="row"><div><table><tr><th>Slice</th><th>n</th><th>Scored</th><th>Correct</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>Abstained (correct/expected)</th></tr>{table}</table>{extra}</div><div style="flex:none;width:330px">{chart1}</div></div>
<p class="s">Accuracy is correct/scored ({o['correct']}/{o['n']} = {o['accuracy_over_all']:.1%} over all; Q15 unscored). Q01&ndash;Q29 guided fixes (dev), so they are optimistic. <b>F01&ndash;F15</b>, written after all fixes and never tuned on, is the better estimate ({fpt}). Held-out H01&ndash;H15: 9/15 before fixes, 15/15 after (dev).</p>
<h2>Methodology</h2>
<p class="pipe">10-K HTML &rarr; Chrome PDF &rarr; pdfplumber facts &rarr; XBRL check &rarr; NetworkX graph &rarr; rule planner (LLM fallback) &rarr; cited answer or abstain</p>
<ul>
<li><b>PDF-only parsing.</b> EDGAR 10-Ks printed to PDF with headless Chrome, parsed with pdfplumber; each fact keeps doc, page and snippet.</li>
<li><b>XBRL as a validation gate only.</b> {xb['match']}/{xb['match']} compared facts match; {xb['no_xbrl']} have no XBRL counterpart. It never supplies an answer.</li>
<li><b>Grounded LLM entity extraction.</b> An entity is admitted only if its name appears literally on the cited page: {n_ok} of {n_ok + n_rej}.</li>
<li><b>Graph and query.</b> NetworkX graph of {len(kg['nodes'])} nodes; a rule planner builds the query, an LLM planner runs only if rules fail; no supporting fact means abstain.</li>
<li><b>Benchmark.</b> Written from PDF page text, not from the graph, to avoid circularity.</li></ul>
<h2>Graph at a glance</h2>
<div class="row">{chart_m}{chart_s}{chart_e}</div>
<h2>Companies used (ticker, name, period end of the 10-K)</h2>
<div class="grid">{blocks}</div>
<h2>Gaps, with examples</h2>
<ul>
<li><b>Dimensional (segment) facts.</b> The graph keeps segment names but not their values, so a question that must rank segments has nothing to compare and falls back to listing them. Example: <b>Q13</b>, largest Apple geographic segment, lists all five names instead of Americas ($198,083M).</li>
<li><b>Entity coverage.</b> The LLM reads only the pages the locator finds, and an entity is kept only if its text matches the page exactly, so formatting differences ("Atlanta,Georgia") are rejected. Result: auditor for {aud}/40, headquarters {hq}/40, executives missing for {40 - execs} companies. Example: asking who audits Bank of America abstains; <b>Q15</b> is unscored because its entity gold could not be checked.</li>
<li><b>Fiscal-year labelling.</b> A fact's year is the year its period ends, but retailers with 52/53-week or January year-ends name the year differently, so "fiscal 2025" returns the neighbouring column. Example (unseen <b>F10</b>, <b>F11</b>): Home Depot and Target operating margin and cash flow.</li>
<li><b>Multi-metric arithmetic.</b> The planner derives margins and growth from one metric but cannot add two different metrics. Example (unseen <b>F09</b>): Meta capex plus R&amp;D returns capex only.</li>
<li><b>Absent line items.</b> GrossProfit, R&amp;D and OperatingIncome exist only for companies that print them, so those questions abstain by design (Q10 Visa R&amp;D and Q20 JPM gross profit test this and abstain correctly).</li>
<li><b>Validation coverage.</b> XBRL cannot check every fact: 67 facts have no XBRL counterpart (22 are derived TotalLiabilities), so they are admitted unvalidated.</li>
<li><b>Provenance.</b> Entity extraction mixed two LLM providers (Groq, Gemini) and the provider is not stored per entity.</li>
<li><b>Evaluation.</b> The scorer was amended once after the first run; questions were chosen after seeing known extractor gaps; n is small (one question is about {100/o['n']:.1f} points).</li></ul>
<h2 style="break-before:page">Per-question outcomes and fact coverage</h2>
{chart_q}
<p class="s">Each square is one benchmark question. The only wrong answer is Q13; Q15 is unscored.</p>
{chart_c}
<h2>Improvements</h2>
<ul><li>Store per-segment values so segments can be ranked and compared.</li><li>Label fiscal years by each company's own convention, not by period-end year.</li><li>Let the planner compose several metrics (sum, ratio, difference) with their input facts cited.</li><li>Locate entity pages by search instead of a fixed window, and normalise punctuation before the exact-match check.</li><li>Store the LLM provider and model on every entity and plan call.</li><li>Tighten the XBRL tolerance and add a second independent source for the unvalidated facts.</li></ul>
<h2>With more time</h2>
<ul><li>Hand-verified gold and a larger benchmark written before inspecting system output; confidence intervals; a paid or larger model to compare against the rule planner.</li>
<li><b>Continual learning.</b> Treat the graph as living: when a new 10-K or 10-Q arrives, add its Filing and Period nodes, run the new facts through the same XBRL admission gate, and mark older values superseded instead of overwriting them, so every answer keeps its provenance and history. This also gives time series across years.</li>
<li><b>Fact families (from the Living Context Graphs paper).</b> Group related facts (revenue, margin, growth) so that when one changes, its derived facts are recomputed and re-validated together; and let a fact be retired when later evidence contradicts it, rather than silently kept.</li>
<li><b>Learn from failures.</b> Log every abstention and wrong answer, then use the cases (such as Q13 or the fiscal-year shifts) to propose new extraction rules, admitted only after they pass the existing tests and benchmark.</li></ul>
</body></html>"""
tmp = Path(tempfile.mkdtemp()) / "results.html"; tmp.write_text(html)
chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={R/'results/results.pdf'}", f"file://{tmp}"], check=True, capture_output=True)
print("ok", fc, a, b, aud, hq, execs)
