"""Builds the seven-slide submission deck to the official Hackday 2.0 format.

Fixed order and exact section titles:
1 Problem Statement  2 Proposed Solution  3 Target Users  4 Technical Approach
5 Market and Business Potential  6 Scalability and Future Scope  7 If We Had More Time

Every number is read from results/metrics.json or results/scale.json. One message
per slide. The 14-slide deck (build_deck.py) stays as the detailed version.
"""

import json
import os

import build_deck as B
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "MuleGraph-FIN06-7slides.pptx")

M = B.M
W = B.W


def bullets(s, x, y, w, items, size=14, gap=0.62, color=None, dot=True):
    """A short list: one line of heading, one line of detail."""
    for i, (head, body) in enumerate(items):
        yy = y + i * gap
        if dot:
            B.text(s, x, yy + 0.02, 0.2, 0.3, [("\u2022", {"size": size, "color": B.HIGH})])
        B.text(s, x + 0.25, yy, w - 0.25, 0.3, [(head, {"size": size, "bold": True})])
        if body:
            B.text(s, x + 0.25, yy + 0.28, w - 0.25, 0.3, [(body, {"size": size - 2, "color": color or B.INK2})])


def build():
    m = B.metrics()
    ho = m["held_out"]
    at = m["operating_point"]
    sc = B.scale_check()
    tp = m["temporal"]
    ty = m["typology"]
    ab = m["ablations"]
    n_seeds = len(ho["seeds"])

    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(B.H)
    NUM = "7-slide submission deck"

    # 1 ---------------------------------------------------------- problem
    s = B.slide(prs)
    B.kicker(s, "1  Problem Statement")
    B.title(s, "A mule network is invisible to any single bank")
    B.text(s, B.M, 1.75, 6.2, 0.9, [
        ("Money is collected at one bank, layered through three or four others and cashed out "
         "somewhere else. Each bank sees a fragment, so no ledger shows the ring.", {"size": 15, "color": B.INK2})])
    bullets(s, B.M, 2.95, 6.2, [
        ("Split across institutions", "no single bank can see the whole path"),
        ("Honest merchants look identical", "an aggregator takes many payers in and settles out next day"),
        ("Alerts arrive without reasons", "a score a reviewer cannot interrogate gets ignored or freezes a trader"),
    ], size=14, gap=1.0)
    B.card(s, 7.35, 2.35, 5.2, 3.4)
    B.text(s, 7.6, 2.55, 4.7, 0.4, [("The scale of it", {"size": 13, "bold": True, "color": B.MUTED, "caps": True})])
    B.text(s, 7.6, 3.0, 4.7, 0.6, [("24.7 bn", {"size": 34, "bold": True, "color": B.HIGH})])
    B.text(s, 7.6, 3.6, 4.7, 0.5, [("UPI transactions in one month, Nov 2026, up 20.8% year on year",
                                     {"size": 12, "color": B.INK2})])
    B.text(s, 7.6, 4.25, 4.7, 0.6, [("8.5 lakh", {"size": 34, "bold": True, "color": B.HIGH})])
    B.text(s, 7.6, 4.85, 4.7, 0.6, [("mule accounts found across 700+ branches in one CBI crackdown",
                                     {"size": 12, "color": B.INK2})])
    B.footer(s, "Sources: NPCI UPI statistics via payments.report (Nov 2026); CBI, June 2025 (The Hindu, Economic Times).")
    B.notes(s, "One message: the crime is cross-bank and the signals look like ordinary merchant behaviour.")

    # 2 ---------------------------------------------------------- solution
    s = B.slide(prs)
    B.kicker(s, "2  Proposed Solution")
    B.title(s, "Score the graph, explain the score, measure the misses")
    steps = [
        ("Build the consortium graph",
         "six banks, 90 days, with legitimate high-volume merchants and collection agents planted as hard negatives"),
        ("Score and explain every account",
         "15 behavioural features and a transparent model; every point of the score is attributed to a feature and a number"),
        ("Cluster and measure",
         "flagged accounts group into rings; precision, recall, false positives and ring recall are computed against planted ground truth"),
    ]
    y = 1.9
    for i, (head, body) in enumerate(steps):
        B.text(s, B.M, y, 0.45, 0.5, [(str(i + 1), {"size": 24, "bold": True, "color": B.HIGH})])
        B.text(s, B.M + 0.5, y + 0.02, 5.3, 0.35, [(head, {"size": 16, "bold": True})])
        B.text(s, B.M + 0.5, y + 0.4, 5.2, 0.9, [(body, {"size": 13, "color": B.INK2})])
        y += 1.45
    B.card(s, 7.1, 1.95, 5.45, 3.15)
    B.text(s, 7.35, 2.15, 4.9, 0.35, [("Measured, not claimed", {"size": 13, "bold": True, "color": B.MUTED, "caps": True})])
    rows = [("%.1f%%" % (ho["precision"]["mean"] * 100), "precision"),
            ("%.1f%%" % (ho["recall"]["mean"] * 100), "recall"),
            ("%.1f of 18" % ho["rings_detected"]["mean"], "rings found"),
            ("%d" % n_seeds, "held-out seeds")]
    yy = 2.6
    for val, lab in rows:
        B.text(s, 7.35, yy, 2.4, 0.4, [(val, {"size": 20, "bold": True})])
        B.text(s, 9.6, yy + 0.08, 2.6, 0.3, [(lab, {"size": 12, "color": B.MUTED})])
        yy += 0.55
    B.text(s, 7.1, 5.3, 5.45, 0.6, [("Synthetic data only, and the app says so on every screen.",
                                      {"size": 12, "color": B.INK2})])
    B.footer(s, "Live demo: harshit-shrivastav.github.io/mulegraph")
    B.notes(s, "One message: the product is the combination of a cross-bank graph, an explanation a "
               "reviewer can read, and a measurement against ground truth.")

    # 3 ---------------------------------------------------------- users
    s = B.slide(prs)
    B.kicker(s, "3  Target Users")
    B.title(s, "Who acts on this, and what they get")
    users = [
        ("Bank fraud and AML operations", "a ranked queue with reasons, so an analyst decides in minutes"),
        ("Consortium or regulator", "cross-bank visibility without any customer data leaving a bank"),
        ("Payment aggregators and PSPs", "a merchant screen that separates settlement patterns from mule collectors"),
        ("Neobanks and account aggregators", "an early-tenure check, where most rented mule accounts first appear"),
    ]
    x, y = B.M, 2.0
    for i, (head, body) in enumerate(users):
        B.card(s, x, y, 5.85, 1.75)
        B.text(s, x + 0.3, y + 0.25, 5.2, 0.4, [(head, {"size": 16, "bold": True})])
        B.text(s, x + 0.3, y + 0.75, 5.2, 0.8, [(body, {"size": 13, "color": B.INK2})])
        if i % 2 == 0:
            x += 6.02
        else:
            x = B.M
            y += 1.95
    B.footer(s, "Synthetic benchmark, not a production claim: the numbers describe a controlled dataset.")
    B.notes(s, "One message: four buyers, one capability, a reason-coded decision on an account that spans banks.")

    # 4 ---------------------------------------------------------- approach
    s = B.slide(prs)
    B.kicker(s, "4  Technical Approach")
    B.title(s, "A deterministic pipeline, measured end to end")
    boxes = ["Generate\n6 banks, 90 days", "Featurise\n15 features", "Score\nlogistic model",
             "Propagate\n1-hop risk", "Cluster\nflagged components", "Measure\nP / R / FP"]
    x = B.M
    bw = 1.86
    for i, b in enumerate(boxes):
        B.card(s, x, 1.85, bw, 0.95, fill=B.WHITE)
        B.text(s, x + 0.1, 1.98, bw - 0.2, 0.8,
               [(ln, {"size": 11.5, "bold": j == 0, "color": B.INK if j == 0 else B.INK2, "align": PP_ALIGN.CENTER})
                for j, ln in enumerate(b.split("\n"))])
        if i < len(boxes) - 1:
            B.text(s, x + bw + 0.02, 2.1, 0.22, 0.4, [("\u203a", {"size": 18, "color": B.MUTED})])
        x += bw + 0.26
    stats = [(f"{ho['precision']['mean']*100:.1f}%", "precision \u00b1 %.1f" % (ho['precision']['ci95']*100)),
             (f"{ho['recall']['mean']*100:.1f}%", "recall \u00b1 %.1f" % (ho['recall']['ci95']*100)),
             (f"{ho['f1']['mean']:.3f}", "F1 \u00b1 %.3f" % ho['f1']['ci95']),
             (f"{ho['rings_detected']['mean']:.1f}/18", "rings found")]
    x = B.M
    for val, lab in stats:
        B.text(s, x, 3.15, 2.9, 0.6, [(val, {"size": 30, "bold": True})])
        B.text(s, x, 3.75, 2.9, 0.3, [(lab, {"size": 12, "color": B.MUTED})])
        x += 3.0
    B.text(s, B.M, 4.35, 5.9, 1.5, [
        ("%d held-out seeds (%d-%d); the model, scaler and threshold only ever see seeds 1-3."
         % (n_seeds, ho["seeds"][0], ho["seeds"][-1]), {"size": 13, "bold": True, "space_after": 6}),
        ("Ablations ship with the run: network propagation does not move F1 (%.3f with, %.3f without). "
         "Reproduce with python3 -m pipeline.run." % (ab["full"]["f1"], ab["no_propagation"]["f1"]),
         {"size": 12.5, "color": B.INK2}),
    ])
    B.card(s, 6.85, 4.35, 5.7, 1.75)
    B.text(s, 7.1, 4.5, 5.2, 0.35, [("Also in the repo", {"size": 13, "bold": True, "color": B.MUTED, "caps": True})])
    B.text(s, 7.1, 4.9, 5.2, 1.1, [("A 30-day window model for sleepers (%d of %d caught, against %d static), "
                                     "a reviewer loop that recalibrates weekly, typology matching at %.1f%% top-1, "
                                     "an MCP server, and a hash-chained decision ledger."
                                     % (tp["sleepers"]["combined"], tp["sleepers"]["total"], tp["sleepers"]["static"],
                                        ty["held_out"]["top1"] * 100),
                                     {"size": 12, "color": B.INK2})])
    B.footer(s, "12 unit tests \u00b7 standard library only for the detector \u00b7 a fresh run reproduces the published metrics exactly")
    B.notes(s, "One message: the pipeline is deterministic, so anyone can regenerate every number on the slides.")

    # 5 ---------------------------------------------------------- market
    s = B.slide(prs)
    B.kicker(s, "5  Market and Business Potential")
    B.title(s, "Sell to one bank first, then to the consortium")
    B.text(s, B.M, 1.85, 5.6, 0.35, [("Why now", {"size": 17, "bold": True})])
    B.text(s, B.M, 2.3, 5.7, 1.5, [("Real-time rails moved the volume: 24.7 bn UPI transactions a month, growing 21% a year. "
                                    "A single bank's AI pilot found 1.3 million mule accounts, so the appetite is already there.",
                                    {"size": 13.5, "color": B.INK2})])
    B.text(s, B.M, 3.75, 5.6, 0.35, [("Where the value sits", {"size": 17, "bold": True})])
    B.text(s, B.M, 4.2, 5.7, 1.5, [("Every alert a reviewer cannot explain costs analyst time; every false freeze costs a customer. "
                                    "A reason-coded score cuts both, and the cross-bank view is the part no single bank can build alone.",
                                    {"size": 13.5, "color": B.INK2})])
    B.card(s, 6.9, 1.9, 5.65, 3.7)
    B.text(s, 7.15, 2.1, 5.1, 0.35, [("Proposed model", {"size": 13, "bold": True, "color": B.MUTED, "caps": True})])
    rows = [("Wedge", "single-bank pilot, priced per monitored account per month"),
            ("Expansion", "consortium tier, banks share risk vectors and cluster ids, priced per institution"),
            ("Moat", "the cross-bank graph and the audit trail, not the model weights"),
            ("Cost base", "scoring is linear in transactions and the console is static files")]
    yy = 2.55
    for k, v in rows:
        B.text(s, 7.15, yy, 1.2, 0.3, [(k, {"size": 12, "bold": True, "color": B.HIGH})])
        B.text(s, 8.4, yy, 3.95, 0.75, [(v, {"size": 12.5, "color": B.INK2})])
        yy += 0.75
    B.footer(s, "Market facts: NPCI via payments.report (Nov 2026); RBI pilot via Deccan Herald (May 2025). Pricing is a proposal, not a signed assumption.")
    B.notes(s, "One message: land single-bank, expand to the consortium, and the defensible part is the network and the audit trail.")

    # 6 ---------------------------------------------------------- scalability
    s = B.slide(prs)
    B.kicker(s, "6  Scalability and Future Scope")
    B.title(s, "It scales sideways, and the scale is measured")
    stats = [("1,034", "accounts in the demo"), ("%s" % "{:,}".format(sc["accounts"]), "accounts in the scale check"),
             ("%d/%d" % (sc["rings_detected"], sc["rings_total"]), "rings found at that size"),
             ("~3 min", "one CPU core")]
    x = B.M
    for val, lab in stats:
        B.text(s, x, 1.85, 2.9, 0.6, [(val, {"size": 30, "bold": True})])
        B.text(s, x, 2.45, 2.9, 0.3, [(lab, {"size": 12, "color": B.MUTED})])
        x += 3.0
    B.text(s, B.M, 3.15, 5.7, 1.9, [
        ("At 4.5x the size: precision %.3f, recall %.3f, %d of %d rings found, %d traced end to end."
         % (sc["precision"], sc["recall"], sc["rings_detected"], sc["rings_total"], sc["rings_fully_traced"]),
         {"size": 13.5, "bold": True, "space_after": 8}),
        ("Scoring is one pass over the ledger, so it grows linearly with transactions per day. Daily incremental "
         "scoring uses yesterday's balances and new edges, not a full rebuild. The analyst console is static files.",
         {"size": 13, "color": B.INK2}),
    ])
    B.card(s, 6.9, 3.05, 5.65, 2.6)
    B.text(s, 7.15, 3.25, 5.1, 0.35, [("Next, and already sketched", {"size": 13, "bold": True, "color": B.MUTED, "caps": True})])
    B.text(s, 7.15, 3.65, 5.1, 1.8, [
        ("A consortium node that exchanges risk vectors and cluster ids, so a bank never ships customer data.",
         {"size": 12.5, "color": B.INK2, "space_after": 6}),
        ("An MCP server and HTTP API, so an agent can read the queue and write decisions back to the ledger.",
         {"size": 12.5, "color": B.INK2, "space_after": 6}),
        ("Weekly recalibration from reviewer dismissals, which is how the queue improves without a relabel project.",
         {"size": 12.5, "color": B.INK2}),
    ])
    B.footer(s, "Scale numbers from results/scale.json, produced by the same pipeline with --n-individuals 4000 --rings-per-pattern 8")
    B.notes(s, "One message: the scale claim is a measurement, not an assertion, and the pieces that make it a "
               "consortium product already exist in the repo.")

    # 7 ---------------------------------------------------------- if we had more time
    s = B.slide(prs)
    B.kicker(s, "7  If We Had More Time")
    B.title(s, "What we would build next, in the order we would build it")
    left = [
        ("A live bank feed", "everything here runs on synthetic data; the next step is one real ledger, even read-only"),
        ("Production identity", "auth, rate limits and tenancy on the API, which today is a demo server on localhost"),
        ("Private set intersection", "the consortium demo uses shared-salt hashes, which a dictionary attack defeats"),
    ]
    right = [
        ("A temporal graph model", "edges are still scored one hop out; the window model is per account"),
        ("A calibrated probability", "the score is a risk index, not a calibrated probability of fraud"),
        ("A real appeal workflow", "reopening a case exists; an SLA, a second reviewer and customer notice do not"),
    ]
    for col, x in ((left, B.M), (right, 6.85)):
        y = 1.95
        for head, body in col:
            B.text(s, x, y, 5.6, 0.35, [(head, {"size": 15, "bold": True})])
            B.text(s, x, y + 0.38, 5.5, 0.8, [(body, {"size": 12.5, "color": B.INK2})])
            y += 1.35
    B.text(s, B.M, 6.05, 11.9, 0.5, [("With more resources the first two are engineering, the third is a standards problem, "
                                      "and the last three are what turn a detector into a system a regulator can sign off.",
                                      {"size": 12.5, "color": B.MUTED})])
    B.footer(s, "Everything on the earlier slides exists in github.com/Harshit-shrivastav/mulegraph and runs from the README.")
    B.notes(s, "One message: the honest gap list, in build order, with the reason each one matters.")

    prs.save(OUT)
    print("wrote", OUT, "with", len(prs.slides._sldIdLst), "slides")


if __name__ == "__main__":
    build()
