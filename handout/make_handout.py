"""Builds handout.pdf (one page). Run: python3 handout/make_handout.py"""
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Table, TableStyle, KeepInFrame
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "handout.pdf")
TOOL = "https://akshaj23.github.io/ethiopia-farmerchat-satellite-tool/"
REPO = "https://github.com/akshaj23/ethiopia-farmerchat-satellite-tool"
INK, MUTED, BLUE, PALE = colors.HexColor("#0b0b0b"), colors.HexColor("#52514e"), colors.HexColor("#1d5fb8"), colors.HexColor("#eef4fc")
F = 8.6
def st(name, **k): return ParagraphStyle(name, fontName=k.pop("fontName", "Helvetica"), fontSize=k.pop("fontSize", F), leading=k.pop("leading", F * 1.3), textColor=k.pop("textColor", INK), **k)
body, small = st("b"), st("s", fontSize=7.6, leading=9.6, textColor=MUTED)
h2 = st("h2", fontName="Helvetica-Bold", fontSize=10.2, leading=12, textColor=BLUE, spaceBefore=6, spaceAfter=2)
title = st("t", fontName="Helvetica-Bold", fontSize=17, leading=20)
sub = st("sub", fontSize=9.4, leading=12, textColor=MUTED)
bul = st("bul", leftIndent=10, bulletIndent=0, spaceAfter=1.2)
cell = st("c", fontSize=8.2, leading=10.4)
def P(t, s=body): return Paragraph(t, s)
def B(items): return [Paragraph(t, bul, bulletText="•") for t in items]
link = lambda u, t=None: f'<link href="{u}" color="#1d5fb8"><u>{t or u}</u></link>'

def qr(url, size):
    w = QrCodeWidget(url); x0, y0, x1, y1 = w.getBounds()
    d = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0]); d.add(w); return d

M = 0.55 * inch
doc = BaseDocTemplate(OUT, pagesize=letter, leftMargin=M, rightMargin=M, topMargin=0.45 * inch, bottomMargin=0.4 * inch,
                      title="FarmerChat and satellite signals in Ethiopia: tool and EDA handout")
W = letter[0] - 2 * M
doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(M, 0.4 * inch, W, letter[1] - 0.85 * inch, 0, 0, 0, 0)])])
s = []
s += [P("FarmerChat use and satellite signals in Ethiopia", title), P("An interactive map tool, plus a first look (EDA) at what farmers ask FarmerChat", sub), Spacer(1, 5)]

# links box with QR
links = [P("<b>Open the tool (no login, runs in any browser)</b>", cell), P(link(TOOL), cell), Spacer(1, 3),
         P("<b>Code and data pipeline (GitHub)</b>", cell), P(link(REPO), cell), Spacer(1, 3),
         P("Raw data, rasters, FarmerChat records and the EDA notebooks are not in the repository.", st("x", fontSize=7.6, leading=9.6, textColor=MUTED))]
box = Table([[links, qr(TOOL, 0.95 * inch), P("Scan to open<br/>the tool", small)]], colWidths=[W - 1.75 * inch, 1.0 * inch, 0.75 * inch])
box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOX", (0, 0), (-1, -1), .6, colors.HexColor("#cddff5")),
                         ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
s += [box]

s += [P("1. The satellite tool: what it is", h2),
      P("A map that puts <b>where farmers used FarmerChat</b> next to <b>what satellites saw on the land</b>, so a reader can ask: where the weather turned bad, did high-use areas do better than low-use areas? "
        "It works at <b>zone level</b> (91 admin-2 zones, the finest level FarmerChat usage is recorded at) and <b>woreda level</b> (1,082 admin-3 woredas, including the 68 woredas in the experiment: Control, Treatment 1, Treatment 2). "
        "In woreda view, usage is the parent zone's value; satellite values are computed per woreda.")]
rows = [["Layer", "What it shows", "Source"],
        ["FarmerChat use", "Questions per 1,000 people, count, share about weather or planting, by month (Oct 2025 to May 2026; 9,123 questions matched to zones)", "FarmerChat dataset (Hugging Face)"],
        ["Crop greenness", "Monthly NDVI on cropland only, and difference from the 2018 to 2024 normal", "MODIS via Planetary Computer; ESA WorldCover"],
        ["Rainfall", "Monthly rain and difference from normal, 2018 to Oct 2026", "CHIRPS v3 (UC Santa Barbara)"],
        ["Rainy-season onset", "Our own estimate of when the rains started, every woreda, 2018 to 2026, vs the 1998 to 2020 median (2026 matches the registry within 3 days for ~80% of its woredas)", "Daily CHIRPS v3"],
        ["Soil moisture", "Monthly, Jan 2024 onward, vs 2018 to 2023 normal (modelled, ~11 km pixels)", "ERA5-Land via Earth Engine"]]
t = Table([[P(c, st("th", fontName="Helvetica-Bold", fontSize=8, textColor=colors.white) if i == 0 else cell) for c in r] for i, r in enumerate(rows)], colWidths=[0.95 * inch, W - 0.95 * inch - 1.85 * inch, 1.85 * inch])
t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), BLUE), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f5f2")]), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                       ("LINEBELOW", (0, 0), (-1, -1), .3, colors.HexColor("#e2e1dc")), ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
s += [Spacer(1, 3), t]

s += [P("2. How to use it", h2)] + B([
    "Choose a <b>Layer</b>, then drag the <b>month slider</b> or press Play. Click any area to open its charts (queries, topics, greenness, rainfall, soil moisture, onset by year).",
    "Switch <b>Zone level</b> to Admin 3, filter by <b>Experiment arm</b>, or use <b>Find</b> to jump to one place. <b>Copy link to this view</b> shares the exact map you are looking at.",
    "<b>Study woredas</b> tab: the 68 experiment woredas ranked by how late the rains started. <b>Results</b> tab: tests of usage against season shifts, with 2024 and earlier years as a yardstick."])

s += [P("3. What it can and cannot tell you", h2)] + B([
    "<b>Association only.</b> Heavy-use zones may differ in roads, phones, income or crops. FarmerChat records cover English-preferring users only, and start in Oct 2025, so there is no before-and-after for the app itself.",
    "<b>Known gaps, left visible.</b> No MODIS scenes for Jul to Oct 2025, so greenness is blank for those months and 2025 season markers are missing. Satellite pixels (1 to 5 km) are coarser than many woredas and farms.",
    "<b>Not yet possible:</b> showing whether the app improved yields. That needs recent zone yields (Ethiopian Statistics Service) and Digital Green's user-level records and programme start dates."])

s += [P("4. EDA of FarmerChat questions: key findings", h2)] + B([
    "<b>Countries ask different things.</b> Of 1.13 million questions (Kenya 858,674; India 238,030; Ethiopia 38,114), Ethiopia asks mostly about wheat, maize, coffee and teff; India about chili (27%), rice, wheat; Kenya about maize, cattle, chicken, coffee. One set of answers will not fit all.",
    "<b>Heavy repetition.</b> 65% of India's, 34% of Kenya's and 30% of Ethiopia's questions are asked more than once, so improving answers to a few common questions helps many farmers. Part of India's chili data looks like test traffic (Kenya and California places).",
    "<b>Short questions, long answers.</b> About 13 words in, about 270 words out. About 1 in 5 questions has no usable crop or animal label, and about 14% are too short or unclear to act on without confirming. 86% of answers do mention the crop or topic asked.",
    "<b>Similar questions get similar advice, mostly not local.</b> Across the top 5 assets in India, Nigeria and Ethiopia (2,000-question samples), irrigation and water-timing questions get the most consistent answers; broad pest and disease questions get the most generic ones. Answers were more alike within a state than across states in only 7 of 67 problems with enough data, so advice is rarely tailored to place.",
    "<b>Follow-ups cannot be verified.</b> The data has no session IDs or conversation history. Rules called 73.6% of questions follow-ups, and a language model barely agreed with them beyond chance (kappa 0.005), so follow-up labels should not be relied on yet."])

s += [Spacer(1, 4), P("EDA caveats: English-script questions only; text analysis on samples (up to 100,000 per country; 2,000 per asset); category labels and answer-similarity notes come from an AI model (Qwen) and an embedding model, not manual review. "
                      "Credits: FarmerChat (Digital Green, CC BY 4.0); CHIRPS (CHC, UCSB); MODIS; ESA WorldCover; WorldPop; HarvestStat Africa; ERA5-Land (Copernicus C3S).", small)]
fit = KeepInFrame(W, letter[1] - 0.85 * inch, s, mode="error")
doc.build([fit])
print("wrote", OUT)
