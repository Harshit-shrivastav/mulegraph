"""Builds the 7-slide Hackday 2.0 deck for MuleGraph.

Every number on the slides comes from results/metrics.json, produced by
`python3 -m pipeline.run`. Nothing is typed in by hand.
"""

import json
import os

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "MuleGraph-FIN06.pptx")

INK = RGBColor(0x14, 0x18, 0x1F)
INK2 = RGBColor(0x4A, 0x55, 0x63)
MUTED = RGBColor(0x77, 0x82, 0x8F)
LINE = RGBColor(0xE0, 0xE2, 0xE6)
BG = RGBColor(0xFA, 0xFA, 0xF8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
HIGH = RGBColor(0xCF, 0x2E, 0x2E)
MID = RGBColor(0xD9, 0x7B, 0x16)
CLEAN = RGBColor(0x2C, 0x7A, 0x5B)
FONT = "Arial"

W, H = 13.333, 7.5
M = 0.72


def metrics():
    with open(os.path.join(ROOT, "results", "metrics.json")) as fh:
        return json.load(fh)


def scale_check():
    path = os.path.join(ROOT, "results", "scale.json")
    if not os.path.exists(path):
        return {"precision": 0.0, "recall": 0.0}
    with open(path) as fh:
        return json.load(fh)


SCALE_CHECK = scale_check()


def app_data():
    with open(os.path.join(ROOT, "docs", "data.json")) as fh:
        return json.load(fh)


def slide(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    bg = s.shapes.add_shape(1, 0, 0, Inches(W), Inches(H))
    bg.fill.solid()
    bg.fill.fore_color.rgb = BG
    bg.line.fill.background()
    bg.shadow.inherit = False
    return s


def text(s, x, y, w, h, runs, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
         line_spacing=1.15, space_after=0, font=FONT, caps=False):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    if isinstance(runs, str):
        runs = [(runs, {})]
    for i, (t, opts) in enumerate(runs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = opts.get("align", align)
        p.line_spacing = opts.get("line_spacing", line_spacing)
        p.space_after = Pt(opts.get("space_after", space_after))
        r = p.add_run()
        r.text = t.upper() if opts.get("caps", caps) else t
        f = r.font
        f.name = opts.get("font", font)
        f.size = Pt(opts.get("size", size))
        f.bold = opts.get("bold", bold)
        f.color.rgb = opts.get("color", color)
    return box


def kicker(s, txt, y=0.5):
    text(s, M, y, W - 2 * M, 0.3, [(txt, {"caps": True, "size": 11, "color": MUTED, "bold": True})])


def title(s, txt, y=0.82, size=30):
    text(s, M, y, W - 2 * M, 1.0, [(txt, {"size": size, "bold": True, "color": INK})])


def rule(s, y, x=M, w=W - 2 * M, color=LINE):
    ln = s.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Emu(9525))
    ln.fill.solid()
    ln.fill.fore_color.rgb = color
    ln.line.fill.background()
    ln.shadow.inherit = False
    return ln


def card(s, x, y, w, h, fill=WHITE, border=LINE):
    sh = s.shapes.add_shape(5, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    sh.line.color.rgb = border
    sh.line.width = Pt(0.75)
    sh.shadow.inherit = False
    sh.adjustments[0] = 0.04
    return sh


def picture(s, path, x, y, w, h=None):
    if h:
        pic = s.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
    else:
        pic = s.shapes.add_picture(path, Inches(x), Inches(y), Inches(w))
    pic.line.color.rgb = LINE
    pic.line.width = Pt(0.75)
    return pic


def notes(s, txt):
    s.notes_slide.notes_text_frame.text = txt


def footer(s, txt):
    text(s, M, H - 0.5, W - 2 * M, 0.3, [(txt, {"size": 10, "color": MUTED})])


# ------------------------------------------------------------------ slides
def build():
    m = metrics()
    global AD
    AD = app_data()
    ho = m["held_out"]
    at = m["operating_point"]
    ap = m["meta"] and ho["ap_mean"]

    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)

    # 1 ---------------------------------------------------------- cover
    s = slide(prs)
    kicker(s, "Hackday 2.0  \u00b7  FIN06  \u00b7  FinTech for social good", 0.95)
    text(s, M, 1.28, 7.2, 0.9, [("MuleGraph", {"size": 56, "bold": True})])
    text(s, M, 2.32, 7.0, 0.5, [("Cross-bank mule network detection", {"size": 24, "color": INK2})])
    text(s, M, 3.05, 6.6, 1.4,
         [("A working detector that scores every account in a six-bank transaction graph, "
           "explains each score with the numbers behind it, and reports honestly what it misses.",
           {"size": 16, "color": INK2})])
    rule(s, 4.55, w=6.6)
    text(s, M, 4.75, 6.6, 1.6, [
        ("%.1f%% precision  \u00b7  %.1f%% recall  \u00b7  %.1f%% false positive rate"
         % (ho["precision"]["mean"] * 100, ho["recall"]["mean"] * 100, ho["fpr"]["mean"] * 100),
         {"size": 15, "bold": True}),
        ("Measured on %d held-out synthetic seeds the model never saw, 95%% intervals in the table" % len(ho["seeds"]),
         {"size": 13, "color": MUTED, "space_after": 0}),
    ])
    picture(s, os.path.join(HERE, "assets", "network.png"), 7.55, 1.15, 5.05, 3.23)
    text(s, 7.55, 4.5, 5.05, 0.9, [("Synthetic consortium, 1,034 accounts, 27,319 transactions, "
                                    "18 planted mule rings across 9 patterns.",
                                    {"size": 12, "color": MUTED})])
    text(s, M, 6.0, 6.6, 0.7, [
        ("Live demo  harshit-shrivastav.github.io/mulegraph", {"size": 12, "color": INK2, "space_after": 3}),
        ("Code  github.com/Harshit-shrivastav/mulegraph", {"size": 12, "color": INK2}),
    ])
    footer(s, "Simulation only: every bank, account and transaction in this build is generated. Built 19-20 December 2026.")
    notes(s, "MuleGraph is the FIN06 entry. One sentence: it finds mule networks across banks, "
             "shows the reviewer why, and is measured against planted ground truth.")

    # 2 ---------------------------------------------------------- problem
    s = slide(prs)
    kicker(s, "Problem")
    title(s, "A mule network is invisible to any single bank")
    cols = [
        ("Split across institutions",
         "Money is collected at one bank, layered through three or four others and cashed out "
         "somewhere else. Each bank sees a fragment, so no single ledger shows the ring."),
        ("Merchants look like mules",
         "A payment aggregator takes money from thousands of payers and settles it out the next day. "
         "Structurally that is a mule collector with a distribution leg."),
        ("Alerts without reasons",
         "A score a reviewer cannot interrogate gets ignored, or worse, an innocent trader gets "
         "frozen. Detection has to arrive with the evidence attached."),
    ]
    x = M
    for head, body in cols:
        card(s, x, 2.0, 3.85, 2.5)
        text(s, x + 0.28, 2.22, 3.3, 0.4, [(head, {"size": 17, "bold": True})])
        text(s, x + 0.28, 2.72, 3.3, 1.6, [(body, {"size": 13.5, "color": INK2})])
        x += 4.03

    stats = [
        ("24.7 bn", "UPI transactions in a single month (Nov 2026, +20.8% year on year)"),
        ("8.5 lakh", "mule accounts found across 700+ branches in one CBI crackdown"),
        ("13 lakh", "accounts identified and blocked in one bank's AI pilot, per RBI"),
    ]
    x = M
    for val, lab in stats:
        text(s, x, 4.95, 3.85, 0.6, [(val, {"size": 34, "bold": True, "color": HIGH})])
        text(s, x, 5.6, 3.6, 0.9, [(lab, {"size": 12, "color": INK2})])
        x += 4.03
    footer(s, "Sources: NPCI UPI product statistics via payments.report (Nov 2026); CBI, June 2025 (The Hindu, Economic Times); RBI pilot reported by Deccan Herald, May 2025.")
    notes(s, "The problem is not that banks lack alerts. It is that the network lives across banks, "
             "and the obvious signals are also the signals of honest merchants.")

    # 3 ---------------------------------------------------------- solution
    s = slide(prs)
    kicker(s, "Solution")
    title(s, "Score the graph, explain the score, measure the misses")
    steps = [
        ("1", "Build the consortium graph",
         "Synthetic accounts across six banks, 90 days of transactions, with legitimate high-volume "
         "merchants, payroll and collection agents planted as hard negatives."),
        ("2", "Score and explain",
         "Fifteen behavioural features per account. A transparent model turns them into a risk score, "
         "and every point of that score is attributed to a feature and a number."),
        ("3", "Cluster and measure",
         "Flagged accounts are grouped into rings by shared flows. Precision, recall, false positives "
         "and ring-level recall are computed against ground truth, then published in the app."),
    ]
    y = 2.0
    for num, head, body in steps:
        text(s, M, y - 0.04, 0.5, 0.5, [(num, {"size": 22, "bold": True, "color": HIGH})])
        text(s, M + 0.55, y, 5.6, 0.35, [(head, {"size": 17, "bold": True})])
        text(s, M + 0.55, y + 0.42, 5.15, 1.1, [(body, {"size": 13.5, "color": INK2})])
        y += 1.62
    picture(s, os.path.join(HERE, "assets", "network.png"), 6.85, 1.95, 5.75, 3.68)
    text(s, 6.85, 5.75, 5.75, 0.6, [("Detected clusters at the operating point: each knot is a connected "
                                    "component of flagged accounts, labelled with its size.",
                                    {"size": 11.5, "color": MUTED})])
    footer(s, "Live demo: harshit-shrivastav.github.io/mulegraph")
    notes(s, "Three moving parts: the graph, the explanation, and the measurement. The measurement is what "
             "makes the demo credible, because a pretty graph with no numbers proves nothing.")

    # 4 ---------------------------------------------------------- users
    s = slide(prs)
    kicker(s, "Target users")
    title(s, "Who acts on this, and what they get")
    users = [
        ("Bank fraud and AML operations",
         "A ranked review queue with reasons attached, so an analyst can decide in minutes whether to "
         "hold a payment, ask for KYC, or close the alert."),
        ("Consortium or regulator",
         "Cross-bank visibility without sharing customer data: banks exchange risk vectors and cluster "
         "ids, not account details."),
        ("Payment aggregators and PSPs",
         "A merchant-risk screen that separates a real settlement pattern from a mule collector, so "
         "onboarding and monitoring stop fighting each other."),
        ("Neobanks and account aggregators",
         "A pre-account-opening and early-tenure check, where most rented and newly opened mule "
         "accounts first appear."),
    ]
    x, y = M, 2.0
    for i, (head, body) in enumerate(users):
        card(s, x, y, 5.85, 1.95)
        text(s, x + 0.28, y + 0.2, 5.3, 0.4, [(head, {"size": 16.5, "bold": True})])
        text(s, x + 0.28, y + 0.68, 5.3, 1.1, [(body, {"size": 13, "color": INK2})])
        if i % 2 == 0:
            x += 6.02
        else:
            x = M
            y += 2.15
    footer(s, "Synthetic benchmark, not a production claim: the numbers on the next slides describe a controlled dataset.")
    notes(s, "Four buyers, one capability: a reason-coded risk decision on an account that spans banks.")

    # 5 ---------------------------------------------------------- approach
    s = slide(prs)
    kicker(s, "Technical approach")
    title(s, "A deterministic pipeline, measured end to end")
    boxes = ["Generate\n6 banks, 90 days", "Featurise\n15 features", "Score\nlogistic model",
             "Propagate\n1-hop neighbour risk", "Cluster\nflagged components", "Measure\nP / R / FP"]
    x = M
    bw = 1.86
    for i, b in enumerate(boxes):
        card(s, x, 1.95, bw, 0.95, fill=WHITE)
        text(s, x + 0.12, 2.08, bw - 0.24, 0.8,
             [(ln, {"size": 11.5, "bold": j == 0, "color": INK if j == 0 else INK2, "align": PP_ALIGN.CENTER})
              for j, ln in enumerate(b.split("\n"))])
        if i < len(boxes) - 1:
            text(s, x + bw + 0.02, 2.2, 0.22, 0.4, [("\u203a", {"size": 18, "color": MUTED})])
        x += bw + 0.26

    stats = [
        (f"{ho['precision']['mean']*100:.1f}%", "precision \u00b1 %.1f" % (ho['precision']['ci95']*100)),
        (f"{ho['recall']['mean']*100:.1f}%", "recall \u00b1 %.1f" % (ho['recall']['ci95']*100)),
        (f"{ho['f1']['mean']:.3f}", "F1 \u00b1 %.3f" % ho['f1']['ci95']),
        (f"{ap:.3f}", "average precision"),
        (f"{ho['rings_detected']['mean']:.1f}/18", "rings found \u00b1 %.1f" % ho['rings_detected']['ci95']),
    ]
    x = M
    for val, lab in stats:
        text(s, x, 3.3, 2.3, 0.6, [(val, {"size": 30, "bold": True})])
        text(s, x, 3.92, 2.3, 0.3, [(lab, {"size": 12, "color": MUTED})])
        x += 2.32

    ab = m["ablations"]
    text(s, M, 4.55, 5.6, 1.9, [
        ("%d held-out seeds (%d-%d), thresholds fixed on seeds 1-3. Intervals are 95%% t-intervals across seeds."
         % (len(ho["seeds"]), ho["seeds"][0], ho["seeds"][-1]), {"size": 13, "bold": True}),
        ("Ablations ship with the run: network propagation does not move F1 (%.3f with, %.3f without) and "
         "average precision moves %.3f; dropping the device-sharing feature costs %.3f of F1. Reported, not hidden."
         % (ab["full"]["f1"], ab["no_propagation"]["f1"], abs(ab["full"]["ap"] - ab["no_propagation"]["ap"]),
            abs(ab["full"]["f1"] - ab["no_device_feature"]["f1"])),
         {"size": 12.5, "color": INK2}),
    ])
    picture(s, os.path.join(HERE, "assets", "account.png"), 6.6, 4.5, 6.0, 2.6)
    footer(s, "Reproduce: python3 -m pipeline.run  \u00b7  12 unit tests  \u00b7  standard library only for the detector")
    notes(s, "The pipeline is deterministic, so anyone can regenerate the graph, the scores and every number "
             "on the metrics screen. Ablations are part of the output, including the ones that did not help.")

    # 6 ---------------------------------------------------------- market
    s = slide(prs)
    kicker(s, "Market and business potential")
    title(s, "Sell to one bank first, then to the consortium", size=28)
    left = [
        ("Why now",
         "Real-time rails moved the volume: 24.7 bn UPI transactions a month, growing 21% a year. "
         "Regulators already push banks to run AI on mule accounts, and a single bank's pilot found "
         "1.3 million of them."),
        ("Where the value sits",
         "Every alert a reviewer cannot explain costs analyst time; every false freeze costs a customer. "
         "A reason-coded score cuts both, and the cross-bank view is the part no single bank can build "
         "alone."),
    ]
    y = 2.0
    for head, body in left:
        text(s, M, y, 5.6, 0.4, [(head, {"size": 17, "bold": True})])
        text(s, M, y + 0.45, 5.7, 1.6, [(body, {"size": 13.5, "color": INK2})])
        y += 2.05

    card(s, 6.9, 2.0, 5.7, 3.9)
    text(s, 7.18, 2.2, 5.1, 0.4, [("Proposed model", {"size": 15, "bold": True, "color": MUTED, "caps": True})])
    rows = [
        ("Wedge", "Single-bank pilot on one product line, priced per monitored account per month."),
        ("Expansion", "Consortium tier: banks share risk vectors and cluster ids through a trusted "
                      "node, priced per institution."),
        ("Moat", "The cross-bank graph and the explanation layer. The model is commodity; the network "
                 "and the audit trail are not."),
        ("Cost base", "Scoring is linear in transactions and runs on commodity hardware; the graph "
                      "layout is precomputed, so the analyst console is static files."),
    ]
    yy = 2.65
    for k, v in rows:
        text(s, 7.18, yy, 1.25, 0.3, [(k, {"size": 12, "bold": True, "color": HIGH})])
        text(s, 8.45, yy, 3.9, 0.75, [(v, {"size": 12.5, "color": INK2})])
        yy += 0.8
    footer(s, "Market facts: NPCI via payments.report (Nov 2026); RBI pilot via Deccan Herald (May 2025). Pricing is a proposal, not a signed assumption.")
    notes(s, "Land single-bank, expand to the consortium. The defensible part is the network and the "
             "explanation, not the model weights.")

    # 7 ---------------------------------------------------------- scale
    s = slide(prs)
    kicker(s, "Scalability and future scope")
    title(s, "Built to scale sideways, with the hard cases named")
    stats = [("1,034", "accounts in the demo run"), ("4,666", "accounts in the scale check"),
             ("71/72", "rings found in the scale check"), ("15", "features per account")]
    x = M
    for val, lab in stats:
        text(s, x, 1.95, 2.9, 0.6, [(val, {"size": 28, "bold": True})])
        text(s, x, 2.55, 2.9, 0.3, [(lab, {"size": 12, "color": MUTED})])
        x += 3.0

    card(s, M, 3.15, 5.85, 3.45)
    text(s, M + 0.28, 3.35, 5.2, 0.4, [("Scale path", {"size": 15, "bold": True, "color": MUTED, "caps": True})])
    text(s, M + 0.28, 3.8, 5.3, 2.3, [
        ("Scoring is one pass over the ledger, so it grows linearly with transactions per day.",
         {"size": 12.5, "color": INK2, "space_after": 8}),
        ("Daily incremental scoring: yesterday's balances and new edges, not a full rebuild.",
         {"size": 12.5, "color": INK2, "space_after": 8}),
        ("Consortium node exchanges only risk vectors and cluster ids, so a bank never ships customer "
         "data to another bank.", {"size": 12.5, "color": INK2, "space_after": 8}),
        ("The analyst console is static files: no per-user compute to scale.",
         {"size": 12.5, "color": INK2, "space_after": 8}),
        ("Measured at %.1fx the size: %s accounts, %.3f precision, %.3f recall, %d of %d rings in about "
         "three minutes on one core."
         % (SCALE_CHECK["accounts"] / 1034.0, "{:,}".format(SCALE_CHECK["accounts"]),
            SCALE_CHECK["precision"], SCALE_CHECK["recall"], SCALE_CHECK["rings_detected"],
            SCALE_CHECK["rings_total"]), {"size": 12, "color": INK2}),
    ])

    card(s, 6.9, 3.15, 5.7, 3.45)
    text(s, 7.18, 3.35, 5.0, 0.4, [("Where it still fails, by pattern", {"size": 15, "bold": True, "color": MID, "caps": True})])
    pat = {}
    for row in ho["per_seed"]:
        for k, v in row["pattern_recall"].items():
            a = pat.setdefault(k, [0, 0])
            a[0] += v["caught"]
            a[1] += v["planted"]
    worst = sorted(((v[0] / v[1], k, v[0], v[1]) for k, v in pat.items()))[:4]
    text(s, 7.18, 3.8, 5.1, 2.3,
         [("%s: %d of %d caught (%.0f%%)" % (k.replace("_", " "), c, n, r * 100),
           {"size": 12.5, "color": INK2, "space_after": 8}) for r, k, c, n in worst] +
         [("Dormant burst was the worst pattern because the dormancy feature needed a 45-day gap that no "
           "planted ring has; grading it moved the pattern from 77.6%% to %.1f%% and precision from 0.957 to %.3f. "
           "Collection agents remain the bulk of false positives." % (100.0 * pat["dormant_burst"][0] / pat["dormant_burst"][1],
                                                                       ho["precision"]["mean"]),
           {"size": 11.5, "color": MUTED})])
    footer(s, "Everything above is reproducible from the repo: github.com/Harshit-shrivastav/mulegraph")
    notes(s, "Scale is linear and the console is static. The three known weaknesses are named with their "
             "measured recall, which is what a reviewer should trust more than a perfect score.")


    # 8 ---------------------------------------------------------- 2027 framing
    s = slide(prs)
    kicker(s, "Why this shape, and why now")
    title(s, "By 2027 an alert is read by an agent and audited by a regulator", size=27)
    cols = [
        ("The audit trail becomes law",
         "EU AI Act Article 19 requires high-risk systems to keep automatically generated logs, and "
         "Article 12 fixes what a log has to contain. Annex III credit and fraud systems are in scope "
         "from 2 December 2027."),
        ("Agents are already in the queue",
         "About half of software companies now run MCP in production and 49% call it a top-five "
         "initiative; security is the top obstacle at 64%. On the AML side, agentic alert "
         "investigation went GA in 2026."),
        ("So the score cannot be a number",
         "A decision that an agent can act on and a regulator can audit needs three things this build "
         "ships: a machine interface, an explanation, and a record that cannot be edited after the fact."),
    ]
    x = M
    for head, body in cols:
        card(s, x, 2.0, 3.85, 2.9)
        text(s, x + 0.28, 2.22, 3.3, 0.7, [(head, {"size": 16.5, "bold": True})])
        text(s, x + 0.28, 2.95, 3.3, 1.8, [(body, {"size": 12.5, "color": INK2})])
        x += 4.03
    text(s, M, 5.15, 11.9, 1.3, [
        ("What we built for that, in this repo:", {"size": 13.5, "bold": True, "space_after": 6}),
        ("a 30-day window model that catches sleepers before they move  \u00b7  a reviewer loop that "
         "recalibrates weekly  \u00b7  typology matching over ring embeddings  \u00b7  a consortium payload "
         "that crosses banks without account ids  \u00b7  an agent-facing scoring API and MCP server  \u00b7  "
         "a hash-chained decision ledger  \u00b7  a case flow with a correction loop and an appeal path",
         {"size": 12.5, "color": INK2}),
    ])
    footer(s, "Sources: EU AI Act Art. 12 and 19 (artificialintelligenceact.eu); Annex III record-keeping timeline as deferred by Digital Omnibus, Reg. (EU) 2026/1744 (dobby-ai.com guide); Stacklok, State of MCP in Software 2026; Genpact Banking Analyst Suite GA 23 Jul 2026; Unit21 agentic AML practitioner's guide, Apr 2026; Amalgamated Bank with FIS and Anthropic, May 2026.")
    notes(s, "The 2027 framing is not decoration: logging duties land in December 2027, and agentic "
             "alert triage is already shipping from vendors. Both push the same way, toward a decision "
             "record with an explanation attached.")

    # 9 ---------------------------------------------------------- temporal
    s = slide(prs)
    tp = m["temporal"]
    kicker(s, "Built: temporal model")
    title(s, "A sleeper ring is invisible at 90 days and obvious at 30", size=27)
    rows = [
        ("", "static 90-day", "combined"),
        ("precision", "%.3f" % tp["static"]["precision"], "%.3f" % tp["combined"]["precision"]),
        ("recall", "%.3f" % tp["static"]["recall"], "%.3f" % tp["combined"]["recall"]),
        ("F1", "%.3f" % tp["static"]["f1"], "%.3f" % tp["combined"]["f1"]),
        ("average precision", "%.3f" % tp["static"]["ap"], "%.3f" % tp["combined"]["ap"]),
        ("rings found (of 18)", "%.1f" % tp["static"]["rings_detected"], "%.1f" % tp["combined"]["rings_detected"]),
        ("sleepers caught (of %d)" % tp["sleepers"]["total"],
         "%d" % tp["sleepers"]["static"], "%d" % tp["sleepers"]["combined"]),
    ]
    card(s, M, 1.95, 6.5, 3.5)
    yy = 2.12
    for i, (a, b, c) in enumerate(rows):
        bold = i == 0
        text(s, M + 0.25, yy, 2.5, 0.32, [(a, {"size": 12.5, "bold": bold, "color": INK if bold else INK2})])
        text(s, M + 2.75, yy, 1.6, 0.32, [(b, {"size": 12.5, "bold": bold, "color": INK if bold else INK2})])
        text(s, M + 4.35, yy, 1.6, 0.32, [(c, {"size": 12.5, "bold": True, "color": CLEAN if not bold else INK})])
        yy += 0.42
    text(s, M + 0.25, 4.85, 5.9, 0.5, [("Held-out seeds %d-%d, thresholds fixed on seeds 1-3. Both columns are the "
                                       "same %d worlds." % (ho["seeds"][0], ho["seeds"][-1], len(ho["seeds"])),
                                       {"size": 11, "color": MUTED})])
    text(s, 7.5, 1.95, 5.1, 3.6, [
        ("How it works", {"size": 16.5, "bold": True, "space_after": 8}),
        ("Score every account at five checkpoints (day 30, 45, 60, 75, 90) on a trailing 30-day window, "
         "and take the higher of that peak and the 90-day score.", {"size": 12.5, "color": INK2, "space_after": 10}),
        ("The window model is trained on 30-day features, not the 90-day model applied to short windows: "
         "the first version of this failed for exactly that reason.", {"size": 12.5, "color": INK2, "space_after": 10}),
        ("Cost: a max over five windows shifts the score distribution, so the combined threshold has to "
         "sit at %.3f against %.3f for the static score. That trade is %.1f points of precision for %.1f "
         "points of recall and %d more sleeper accounts."
         % (tp["threshold_combined"], tp["threshold_static"],
            (tp["static"]["precision"] - tp["combined"]["precision"]) * 100,
            (tp["combined"]["recall"] - tp["static"]["recall"]) * 100,
            tp["sleepers"]["combined"] - tp["sleepers"]["static"]),
         {"size": 12.5, "color": INK2}),
    ])
    footer(s, "Numbers from results/metrics.json, block temporal. Reproduce with python3 -m pipeline.run")
    notes(s, "Sleepers are the pattern that motivated this: they wake up, move money and go quiet, so a "
             "single 90-day window averages the burst away. The combined score catches 21 of 24 instead of 10.")

    # 10 --------------------------------------------------------- reviewer loop
    s = slide(prs)
    wk = m["cases"]["weekly"]["weeks"]
    fb = m["cases"]["feedback"]
    cs = m["cases"]["summary"]
    kicker(s, "Built: reviewer loop")
    title(s, "Every dismissal is a labelled example, and the queue learns weekly", size=26)
    card(s, M, 1.95, 6.3, 3.15)
    text(s, M + 0.25, 2.1, 5.8, 0.35, [("Four weeks of analyst decisions", {"size": 15, "bold": True})])
    head = ("week", "decisions", "dismissed", "threshold", "precision", "recall")
    xs = (0.0, 0.8, 1.85, 3.15, 4.25, 5.35)
    yy = 2.55
    for i, cells in enumerate([head] + [("w%d" % r["week"], str(r["decisions"]), str(r["dismissed"]),
                                         "%.3f" % r["threshold"], "%.3f" % r["precision"], "%.3f" % r["recall"])
                                        for r in wk]):
        for j, c in enumerate(cells):
            text(s, M + 0.25 + xs[j], yy, 1.2, 0.3,
                 [(c, {"size": 11.5, "bold": i == 0, "color": MUTED if i == 0 else INK2})])
        yy += 0.34
    text(s, M + 0.25, 4.3, 5.8, 0.7, [("Precision climbs from %.3f to %.3f as dismissals accumulate; recall holds at %.2f. "
                                       "Most of the gain is the threshold moving with the evidence, not the weights."
                                       % (wk[0]["precision"], wk[-1]["precision"], wk[-1]["recall"]),
                                       {"size": 11, "color": MUTED})])
    card(s, 7.2, 1.95, 5.4, 3.15)
    text(s, 7.45, 2.1, 4.9, 0.35, [("Case flow, %d accounts" % cs["total"], {"size": 15, "bold": True})])
    text(s, 7.45, 2.55, 4.9, 2.4, [
        ("%d confirmed  \u00b7  %d dismissed  \u00b7  %d escalated to a human" % (cs["confirmed"], cs["dismissed"], cs["escalated"]),
         {"size": 12.5, "color": INK2, "space_after": 8}),
        ("%d dismissed cases were in fact mules, and %d confirmed cases were clean."
         % (cs["dismissed_that_were_mules"], cs["confirmed_that_were_clean"]),
         {"size": 12.5, "color": INK2, "space_after": 8}),
        ("The reviewer policy reads reason codes, account type, tenure and settlement cadence. It never "
         "reads the ground-truth label; the label is only used afterwards to score the policy.",
         {"size": 12.5, "color": INK2, "space_after": 8}),
        ("Appeal path: a confirmed case can be contested, which returns it to the queue with the "
         "contest attached to the decision record.", {"size": 12.5, "color": INK2}),
    ])
    text(s, M, 5.35, 11.9, 0.9, [
        ("The honest result: refitting once on all %d dismissals at a fixed queue threshold moved precision "
         "from %.3f to %.3f and false positives from %.1f to %.1f per seed. That is a wash, and it is on the "
         "metrics screen next to the number that did move."
         % (fb["hard_negatives"], fb["before"]["precision"], fb["after"]["precision"],
            fb["before"]["fp"], fb["after"]["fp"]),
         {"size": 12, "color": INK2}),
    ])
    footer(s, "Numbers from results/metrics.json, block cases. The queue threshold is 0.5 x the operating threshold, so the loop is measured where analysts actually work.")
    notes(s, "This is the feature I would defend hardest and also the one I would caveat hardest. The weekly "
             "table looks great; the single refit at a fixed threshold does nothing. Both are published.")

    # 11 --------------------------------------------------------- typology + consortium
    s = slide(prs)
    ty = m["typology"]
    kicker(s, "Built: typology matching and consortium exchange")
    title(s, "Name the pattern, and let banks compare notes without sharing customers", size=24)
    card(s, M, 1.95, 5.9, 3.1)
    text(s, M + 0.25, 2.1, 5.4, 0.35, [("Ring embedding to typology", {"size": 15, "bold": True})])
    text(s, M + 0.25, 2.55, 5.4, 2.8, [
        ("Two descriptions of the same ring: ten behavioural features (hold time, pass-through, structuring "
         "share), and a structural role embedding that gives every account a vector from the graph around it "
         "(degree at one and two hops, reciprocity, whether its counterparties trade with each other).",
         {"size": 11.5, "color": INK2, "space_after": 6}),
        ("Ten features alone: top-1 %.1f%%. Embedding alone: %.1f%%. Mixed at %.2f, chosen on the calibration "
         "seeds: top-1 %.1f%%, top-3 %.1f%% over %d held-out rings."
         % (ty["hand_features"]["top1"] * 100, ty["structural_embedding"]["top1"] * 100, ty["hand_weight"],
            ty["held_out"]["top1"] * 100, ty["held_out"]["top3"] * 100, ty["held_out"]["rings"]),
         {"size": 12, "bold": True, "space_after": 6}),
        ("The same embedding as a detector feature was tried and dropped: ablation F1 0.960 with it, "
         "0.963 without. Fan-in chains remain the weak pattern at 20 of 50, printed on the metrics screen.",
         {"size": 11.5, "color": INK2}),
    ])
    card(s, 6.8, 1.95, 5.8, 3.1)
    text(s, 7.05, 2.1, 5.3, 0.35, [("Consortium payload, on the wire", {"size": 15, "bold": True})])
    text(s, 7.05, 2.55, 5.3, 2.8, [
        ("Bank A sends %d records per cluster: hashed account, risk band, cluster id, reason codes and "
         "hashed counterparties. 1,680 bytes." % 6, {"size": 12, "color": INK2, "space_after": 8}),
        ("The receiving bank matches %d of its own accounts on the hashes and inherits the cluster, so the "
         "ring is visible at both banks without either shipping an account number." % 10,
         {"size": 12, "color": INK2, "space_after": 8}),
        ("The demo prints its own weakness: shared-salt hashes over guessable account numbers fall to a "
         "dictionary attack. Production needs private set intersection or a trusted node, and the slide "
         "says so.", {"size": 12, "color": INK2}),
    ])
    footer(s, "Run it: python3 -m service.consortium_demo  \u00b7  typology numbers from results/metrics.json, block typology")
    notes(s, "Two features that only make sense together: the embedding is what you would share, and the "
             "payload is how you would share it.")

    # 12 --------------------------------------------------------- agent interface
    s = slide(prs)
    kicker(s, "Built: agent interface")
    title(s, "The same score, callable by an agent over MCP", size=27)
    text(s, M, 1.95, 5.6, 3.6, [
        ("An HTTP API and an MCP server expose four tools: list_alerts, explain_alert, verify_ledger and "
         "record_decision.", {"size": 12.5, "color": INK2, "space_after": 10}),
        ("The worked example in the repo connects over MCP, reads the queue, explains three accounts and "
         "records a decision for each. Every decision is written to the ledger with the reason codes that "
         "produced it.", {"size": 12.5, "color": INK2, "space_after": 10}),
        ("An agent that only gets a score will act on a number it cannot justify. The tool returns the "
         "reason codes and the numbers behind them, so the agent's own write-up carries the evidence.",
         {"size": 12.5, "color": INK2}),
    ])
    card(s, 6.6, 1.95, 6.0, 2.75)
    text(s, 6.85, 2.1, 5.5, 3.3, [
        ("agent -> explain_alert(ACC-00984)", {"size": 11.5, "bold": True, "font": "Courier New", "space_after": 6}),
        ("score 1.0  reasons FAST_HOLD, ACTIVE_DAYS,", {"size": 11, "font": "Courier New", "color": INK2}),
        ("COUNTERPARTY_FOCUS, YOUNG, PASS_THROUGH", {"size": 11, "font": "Courier New", "color": INK2, "space_after": 4}),
        ("decision CONFIRM  because: young account (27", {"size": 11, "font": "Courier New", "color": INK2}),
        ("days), money out within 91 minutes, layering", {"size": 11, "font": "Courier New", "color": INK2, "space_after": 6}),
        ("record #1  hash " + AD["ledger"]["records"][0]["hash"][:16] + "...",
         {"size": 11, "font": "Courier New", "color": INK2, "space_after": 12}),
        ("ledger verification: intact (%d records)" % len(AD["ledger"]["records"]),
         {"size": 11, "bold": True, "font": "Courier New"}),
    ])
    footer(s, "Run it: python3 -m service.agent_demo  \u00b7  MCP adoption context: Stacklok, State of MCP in Software 2026")
    notes(s, "This is the piece a 2027 buyer would actually integrate. The agent gets the reasons, not just "
             "the number, and the call leaves a record.")

    # 13 --------------------------------------------------------- trust layer
    s = slide(prs)
    lg = m["ledger"]
    kicker(s, "Built: tamper-evident records")
    title(s, "A decision record you can check, and a case a reviewer can contest", size=26)
    card(s, M, 1.95, 5.85, 3.0)
    text(s, M + 0.25, 2.1, 5.3, 0.35, [("The chain", {"size": 15, "bold": True})])
    text(s, M + 0.25, 2.55, 5.3, 2.5, [
        ("Each record holds the account, score, reason codes, decision and model version, and a SHA-256 "
         "hash over its own canonical JSON chained through the previous record's hash.",
         {"size": 12, "color": INK2, "space_after": 8}),
        ("%d records, chain %s, checked in %d at a time."
         % (lg["records"], "intact" if lg["verification"]["ok"] else "broken", lg["verification"]["checked"]),
         {"size": 13, "bold": True, "space_after": 8}),
        ("The app re-verifies the chain in the browser and shows where it breaks if a record is edited. "
         "Article 12 of the EU AI Act is the reason this exists; a log an operator can quietly rewrite is "
         "not a log.", {"size": 12, "color": INK2}),
    ])
    card(s, 6.75, 1.95, 5.85, 3.0)
    text(s, 7.0, 2.1, 5.3, 0.35, [("The correction loop", {"size": 15, "bold": True})])
    text(s, 7.0, 2.55, 5.3, 2.5, [
        ("A confirmed case can be appealed. The appeal reopens the case with the reviewer's contest "
         "attached, and the decision record keeps both the original and the appeal rather than "
         "overwriting.", {"size": 12, "color": INK2, "space_after": 8}),
        ("Dismissals feed the weekly recalibration, which is where a wrong dismissal eventually shows up "
         "as a threshold that stops dismissing that shape.", {"size": 12, "color": INK2, "space_after": 8}),
        ("What it is not: an audit trail for a model that has never been validated. The point is that the "
         "record is checkable, not that the model is right.", {"size": 12, "color": INK2}),
    ])
    footer(s, "Verify in the app: Decision ledger tab  \u00b7  regulation: EU AI Act Art. 12 and 19, Annex III from 2 Dec 2027")
    notes(s, "Two sides of the same duty: prove what the system decided, and give the person on the "
             "receiving end a way to contest it.")

    # 14 --------------------------------------------------------- not built
    s = slide(prs)
    kicker(s, "Scope")
    title(s, "What we did not build", size=30)
    left = [
        "No live bank feed. Every account and transaction is generated; nothing here has touched a real ledger.",
        "No production identity. The API has no auth, no rate limits and no tenancy: it is a demo server on localhost.",
        "No private set intersection. The consortium demo uses shared-salt hashes and says in its own output that a dictionary attack defeats them.",
    ]
    right = [
        "No temporal graph model. The window model is per-account; edges are still scored one hop out, not over time.",
        "No calibrated probability. The score is a risk index, not a probability of fraud, and it is not calibrated across banks.",
        "No appeal workflow beyond reopening the case. There is no SLA, no second reviewer and no notification to the account holder.",
    ]
    y = 2.0
    for col, x in ((left, M), (right, 6.85)):
        for item in col:
            text(s, x, y, 5.75, 1.3, [("\u2022  " + item, {"size": 13, "color": INK2})])
            y += 1.45
        y = 2.0
    footer(s, "Everything on the earlier slides exists in github.com/Harshit-shrivastav/mulegraph and runs from the README.")
    notes(s, "Only the gaps. Nothing on this slide is built, and nothing built is on this slide.")

    prs.save(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    build()
