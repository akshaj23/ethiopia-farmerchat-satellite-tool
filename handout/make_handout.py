"""Builds handout.pdf (one page). Run: python3 handout/make_handout.py"""
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Table, TableStyle, KeepInFrame
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
import os, re

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "handout.pdf")
TOOL = "https://akshaj23.github.io/ethiopia-farmerchat-satellite-tool/"
REPO = "https://github.com/akshaj23/ethiopia-farmerchat-satellite-tool"
INK, MUTED, BLUE, PALE = colors.HexColor("#0b0b0b"), colors.HexColor("#52514e"), colors.HexColor("#1d5fb8"), colors.HexColor("#eef4fc")
F = 7.5
def st(name, **k): return ParagraphStyle(name, fontName=k.pop("fontName", "Helvetica"), fontSize=k.pop("fontSize", F), leading=k.pop("leading", F * 1.3), textColor=k.pop("textColor", INK), **k)
body, small = st("b"), st("s", fontSize=7.6, leading=9.6, textColor=MUTED)
h2 = st("h2", fontName="Helvetica-Bold", fontSize=10.2, leading=12, textColor=BLUE, spaceBefore=4, spaceAfter=1.5)
title = st("t", fontName="Helvetica-Bold", fontSize=16, leading=18)
sub = st("sub", fontSize=9.4, leading=12, textColor=MUTED)
bul = st("bul", leftIndent=10, bulletIndent=0, spaceAfter=1.2)
cell = st("c", fontSize=6.9, leading=8.3)
def P(t, s=body): return Paragraph(t, s)
def B(items): return [Paragraph(t, bul, bulletText="•") for t in items]
link = lambda u, t=None: f'<link href="{u}" color="#1d5fb8"><u>{t or u}</u></link>'

def qr(url, size):
    w = QrCodeWidget(url); x0, y0, x1, y1 = w.getBounds()
    d = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0]); d.add(w); return d

M = 0.55 * inch
doc = BaseDocTemplate(OUT, pagesize=letter, leftMargin=M, rightMargin=M, topMargin=0.4 * inch, bottomMargin=0.35 * inch,
                      title="FarmerChat and satellite signals in Ethiopia: tool and EDA handout")
W = letter[0] - 2 * M
doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(M, 0.35 * inch, W, letter[1] - 0.75 * inch, 0, 0, 0, 0)])])
s = []
s += [P("FarmerChat use and satellite signals in Ethiopia", title), P("An interactive map tool, plus a first look (EDA) at what farmers ask FarmerChat", sub), Spacer(1, 3)]

# links box with QR
links = [P("<b>Open the tool (no login, runs in any browser)</b>", cell), P(link(TOOL), cell), Spacer(1, 3),
         P("<b>Code and data pipeline (GitHub)</b>", cell), P(link(REPO), cell), Spacer(1, 3),
         P("Raw data, rasters, FarmerChat records and the EDA notebooks are not in the repository.", st("x", fontSize=7.6, leading=9.6, textColor=MUTED))]
box = Table([[links, [qr(TOOL, 0.68 * inch), Spacer(1, 2), P("Scan: open the tool", st("cap", fontSize=7, leading=8.4, textColor=MUTED, alignment=1))], [qr(REPO, 0.68 * inch), Spacer(1, 2), P("Scan: GitHub repo", st("cap", fontSize=7, leading=8.4, textColor=MUTED, alignment=1))]]], colWidths=[W - 2.1 * inch, 1.05 * inch, 1.05 * inch])
box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOX", (0, 0), (-1, -1), .6, colors.HexColor("#cddff5")),
                         ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
s += [box]

s += [P("1. The satellite tool: what it is", h2),
      P("A map that puts <b>where farmers used FarmerChat</b> next to <b>what satellites saw on the land</b>: where the weather turned bad, did high-use areas do better than low-use areas? "
        "Works by <b>zone</b> (91 admin-2 zones, the finest level of FarmerChat usage) or <b>woreda</b> (1,082 admin-3, incl. the 68 experiment woredas: Control, Treatment 1, Treatment 2). Woredas show their parent zone's usage; satellite values are per woreda.")]
def tbl(rows, widths):
    t = Table([[P(c, st("th", fontName="Helvetica-Bold", fontSize=7.4, leading=9, textColor=colors.white) if i == 0 else cell) for c in r] for i, r in enumerate(rows)], colWidths=widths)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), BLUE), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f5f2")]), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), .3, colors.HexColor("#e2e1dc")), ("TOPPADDING", (0, 0), (-1, -1), 1.8), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
    return t
SRC = [('Source', 'Feature we use', 'How it helps', 'In tool'), ('FarmerChat (Hugging Face)', 'Questions per zone and month; share about weather, planting, pests, fertilizer (Oct 2025 to May 2026; 9,123 matched to zones)', 'Shows where and when farmers sought advice: the usage side of every comparison', 'Yes'), ('CHIRPS v3 rainfall (UC Santa Barbara)', 'Monthly and daily rain per woreda (~5 km), 1998 to Oct 2026', 'Rain vs normal; our own rains-start (onset) date. Lets us separate a dry year from a real change in farming', 'Yes'), ('MODIS NDVI (Planetary Computer) + ESA WorldCover', '16-day greenness, cropland pixels only, 2018 to Oct 2026', 'Crop condition, green-up date, peak greenness, season length', 'Yes'), ('WorldPop; admin boundaries', 'Population; admin-2 and admin-3 codes', 'Fair usage rates (per 1,000 people) and one key to join every source', 'Yes'), ('HarvestStat Africa', 'Zone yields and crop area, 2003 to 2021', 'Checks greenness against real yields (a weak match) and compares crops grown with crops asked about', 'Results tab'), ('Google Earth Engine', 'Soil moisture, plus extra rainfall, soil and imagery datasets (see section 3)', 'Independent data to test our own estimates; no large downloads', 'Soil moisture')]
EE = [('Earth Engine dataset', 'What we took', 'Status'), ('ERA5-Land (ECMWF model)', 'Soil moisture, top 7 cm, monthly, every woreda and zone (area-weighted)', 'In the tool: map layers and panel chart'), ('CHIRPS v2 daily; NASA IMERG; JAXA GSMaP; ERA5-Land daily', 'Daily rain per woreda, 2026, to re-run our onset rule on independent sources', 'Built and compared with the registry; kept out of the menu (2026 only)'), ('iSDAsoil Africa (30 m)', 'Clay, sand, pH, organic carbon, nitrogen per woreda', 'Built; kept out of the menu'), ('Sentinel-2 (10 m)', 'Finer greenness for the 68 study woredas, where 1 km MODIS blurs small areas', 'Tested only')]
bold = lambda t: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
s += [P("2. Data sources: features we use and how they help", h2), tbl(SRC, [1.35 * inch, 2.45 * inch, W - 4.6 * inch, 0.8 * inch])]
s += [P("3. Google Earth Engine, in this tool", h2), P("Google's online library of satellite and climate data. The analysis runs on Google's servers and we download only one number per woreda, not huge image files. It needs a Google sign-in and a Cloud project; ours is on the free non-commercial research tier (research and teaching only, monthly quota)."), Spacer(1, 2), tbl(EE, [1.75 * inch, W - 4.15 * inch, 2.4 * inch]), Spacer(1, 2), P(bold("**Why it helps:** many woredas are only a few km across, so Earth Engine's finer, independent data let us check our CHIRPS-based onset dates and add soil context. **Limit:** ERA5-Land is a ~11 km weather model, so neighbouring woredas can share a value. Sources are shown side by side, never blended."))]

s += [P("4. How to use it", h2)] + B([
    "Pick a <b>Layer</b>, drag the <b>month slider</b> or press Play, and click any area for its charts. Switch <b>Zone level</b> to Admin 3, filter by <b>Experiment arm</b>, or <b>Find</b> a place; <b>Copy link to this view</b> shares your exact map.",
    "<b>Study woredas</b> tab ranks the 68 experiment woredas by how late the rains started. <b>Results</b> tab tests usage against season shifts, with 2024 and earlier years as a yardstick."])

s += [P("5. What it can and cannot tell you", h2)] + B([
    "<b>Association only.</b> Heavy-use zones may differ in roads, phones, income or crops; FarmerChat records cover English-preferring users and start Oct 2025, so there is no before-and-after for the app.",
    "<b>Gaps left visible.</b> No MODIS scenes Jul to Oct 2025 (greenness blank, no 2025 season markers). Satellite pixels (1 to 5 km) are coarser than many woredas and farms.",
    "<b>Not yet possible:</b> showing the app improved yields. That needs recent zone yields (Ethiopian Statistics Service) and Digital Green user-level records and programme start dates."])

s += [P("6. EDA of FarmerChat questions: key findings", h2)] + B([
    "<b>Countries ask different things.</b> Of 1.13 million questions (Kenya 858,674; India 238,030; Ethiopia 38,114): Ethiopia asks about wheat, maize, coffee, teff; India chili (27%), rice, wheat; Kenya maize, cattle, chicken, coffee.",
    "<b>Heavy repetition.</b> 65% of India's, 34% of Kenya's, 30% of Ethiopia's questions are asked more than once, so fixing a few common answers helps many farmers. Some India chili data looks like test traffic.",
    "<b>Short questions, long answers.</b> ~13 words in, ~270 out. About 1 in 5 questions has no usable crop or animal label; ~14% are too short or unclear to act on unconfirmed. 86% of answers mention the crop or topic asked.",
    "<b>Similar questions get similar advice, rarely local.</b> Top 5 assets in India, Nigeria, Ethiopia: irrigation-timing questions get the most consistent answers, broad pest and disease ones the most generic. Answers were more alike within a state than across states in only 7 of 67 problems.",
    "<b>Follow-ups cannot be verified.</b> No session IDs or history in the data. Rules called 73.6% follow-ups; a language model agreed barely beyond chance (kappa 0.005), so do not rely on follow-up labels yet."])

s += [Spacer(1, 3), P("EDA caveats: English-script questions only; text analysis on samples (up to 100,000 per country; 2,000 per asset); categories and similarity notes come from AI models (Qwen, embeddings), not manual review. FarmerChat data: Digital Green, CC BY 4.0.", small)]
fit = KeepInFrame(W, letter[1] - 0.75 * inch, s, mode="error")
doc.build([fit])
print("wrote", OUT)
