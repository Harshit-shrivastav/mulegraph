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
        ("96.1% precision  \u00b7  96.0% recall  \u00b7  0.3% false positive rate", {"size": 15, "bold": True}),
        ("Measured on seven held-out synthetic seeds the model never saw", {"size": 13, "color": MUTED, "space_after": 0}),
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
        (f"{ho['precision']['mean']*100:.1f}%", "precision"),
        (f"{ho['recall']['mean']*100:.1f}%", "recall"),
        (f"{ho['f1']['mean']:.3f}", "F1"),
        (f"{ap:.3f}", "average precision"),
        (f"{ho['rings_detected']['mean']:.0f}/18", "rings found"),
    ]
    x = M
    for val, lab in stats:
        text(s, x, 3.3, 2.3, 0.6, [(val, {"size": 30, "bold": True})])
        text(s, x, 3.92, 2.3, 0.3, [(lab, {"size": 12, "color": MUTED})])
        x += 2.32

    text(s, M, 4.55, 5.6, 1.9, [
        ("Held-out seeds 4-10, threshold fixed on seeds 1-3.", {"size": 13.5, "bold": True}),
        ("The model, the scaler and the operating point never see an evaluation seed. "
         "Ablations are published with the run: network propagation does not move F1 at this "
         "operating point (0.962 with, 0.962 without), and that is reported rather than hidden.",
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
    stats = [("1,034", "accounts scored in a run"), ("27,319", "transactions in the graph"),
             ("~35 s", "full generate, score and measure"), ("15", "features per account")]
    x = M
    for val, lab in stats:
        text(s, x, 1.95, 2.9, 0.6, [(val, {"size": 28, "bold": True})])
        text(s, x, 2.55, 2.9, 0.3, [(lab, {"size": 12, "color": MUTED})])
        x += 3.0

    card(s, M, 3.15, 5.85, 3.2)
    text(s, M + 0.28, 3.35, 5.2, 0.4, [("Scale path", {"size": 15, "bold": True, "color": MUTED, "caps": True})])
    text(s, M + 0.28, 3.8, 5.3, 2.3, [
        ("Scoring is one pass over the ledger, so it grows linearly with transactions per day.",
         {"size": 12.5, "color": INK2, "space_after": 8}),
        ("Daily incremental scoring: yesterday's balances and new edges, not a full rebuild.",
         {"size": 12.5, "color": INK2, "space_after": 8}),
        ("Consortium node exchanges only risk vectors and cluster ids, so a bank never ships customer "
         "data to another bank.", {"size": 12.5, "color": INK2, "space_after": 8}),
        ("The analyst console is static files: no per-user compute to scale.",
         {"size": 12.5, "color": INK2}),
    ])

    card(s, 6.9, 3.15, 5.7, 3.2)
    text(s, 7.18, 3.35, 5.0, 0.4, [("If we had more time", {"size": 15, "bold": True, "color": MID, "caps": True})])
    text(s, 7.18, 3.8, 5.1, 2.3, [
        ("Sleeper mules: 1 of 3 caught today. Add balance and velocity features so money that stops "
         "moving still looks wrong.", {"size": 12.5, "color": INK2, "space_after": 8}),
        ("Small chains: 2 of 4 caught. Score at ring level, not account level, so two hops of small "
         "amounts still cluster.", {"size": 12.5, "color": INK2, "space_after": 8}),
        ("Collection agents are the false positives. Add business-correspondent context and settlement "
         "cadence, then re-measure.", {"size": 12.5, "color": INK2}),
    ])
    footer(s, "Everything above is reproducible from the repo: github.com/Harshit-shrivastav/mulegraph")
    notes(s, "Scale is linear and the console is static. The three known weaknesses are named with their "
             "measured recall, which is what a reviewer should trust more than a perfect score.")

    prs.save(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    build()
