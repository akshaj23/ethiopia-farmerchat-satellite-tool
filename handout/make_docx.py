"""Builds handout.docx (one page, editable). Needs python-docx and qrcode[pil]. Run: python3 handout/make_docx.py"""
import os, re, io, qrcode
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_BREAK
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "handout.docx")
TOOL = "https://akshaj23.github.io/ethiopia-farmerchat-satellite-tool/"
REPO = "https://github.com/akshaj23/ethiopia-farmerchat-satellite-tool"
BLUE = RGBColor(0x1D, 0x5F, 0xB8); GREY = RGBColor(0x52, 0x51, 0x4E)

d = Document()
sec = d.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.left_margin = sec.right_margin = Inches(0.6); sec.top_margin = Inches(0.45); sec.bottom_margin = Inches(0.4)
n = d.styles["Normal"]; n.font.name = "Arial"; n.font.size = Pt(8.5)
n.element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
n.paragraph_format.space_after = Pt(0); n.paragraph_format.space_before = Pt(0)

def hyperlink(p, url, text):
    r_id = d.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), r_id)
    r = OxmlElement("w:r"); rp = OxmlElement("w:rPr")
    c = OxmlElement("w:color"); c.set(qn("w:val"), "1D5FB8"); u = OxmlElement("w:u"); u.set(qn("w:val"), "single")
    rp.append(c); rp.append(u); r.append(rp); t = OxmlElement("w:t"); t.text = text; r.append(t); h.append(r); p._p.append(h)

def runs(p, text, size=None, color=None):
    for part in re.split(r"(\*\*.+?\*\*)", text):
        if not part: continue
        b = part.startswith("**"); r = p.add_run(part.strip("*") if b else part); r.bold = b
        if size: r.font.size = Pt(size)
        if color: r.font.color.rgb = color

def para(container, text, size=None, color=None, after=0, before=0, style=None):
    p = container.add_paragraph(style=style) if style else container.add_paragraph()
    runs(p, text, size, color); p.paragraph_format.space_after = Pt(after); p.paragraph_format.space_before = Pt(before); return p

def h2(text):
    p = para(d, f"**{text}**", 10.5, BLUE, after=2, before=7); p.paragraph_format.keep_with_next = True

def bullets(items):
    for t in items:
        p = para(d, t, after=1.5, style="List Bullet"); p.paragraph_format.left_indent = Inches(0.2); p.paragraph_format.first_line_indent = Inches(-0.17)

def shade(cell, hexcol):
    tcPr = cell._tc.get_or_add_tcPr(); s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), hexcol); tcPr.append(s)

d.paragraphs[0]._p.getparent().remove(d.paragraphs[0]._p) if d.paragraphs else None
para(d, "**FarmerChat use and satellite signals in Ethiopia**", 17)
para(d, "An interactive map tool, plus a first look (EDA) at what farmers ask FarmerChat", 9.5, GREY, after=5)

# links box with QR
t = d.add_table(rows=1, cols=2); t.autofit = False
w = [Inches(6.0), Inches(1.3)]
for i, c in enumerate(t.rows[0].cells): c.width = w[i]; shade(c, "EEF4FC")
for i, col in enumerate(t.columns): col.width = w[i]
c0, c1 = t.rows[0].cells
c0.paragraphs[0].text = ""; runs(c0.paragraphs[0], "**Open the tool (no login, runs in any browser)**")
p = c0.add_paragraph(); hyperlink(p, TOOL, TOOL)
p = c0.add_paragraph(); p.paragraph_format.space_before = Pt(4); runs(p, "**Code and data pipeline (GitHub)**")
p = c0.add_paragraph(); hyperlink(p, REPO, REPO)
para(c0, "Raw data, rasters, FarmerChat records and the EDA notebooks are not in the repository.", 7.6, GREY, before=4)
buf = io.BytesIO(); qrcode.make(TOOL, box_size=6, border=1).save(buf); buf.seek(0)
c1.paragraphs[0].add_run().add_picture(buf, width=Inches(0.95)); para(c1, "Scan to open the tool", 7.6, GREY)

h2("1. The satellite tool: what it is")
para(d, "A map that puts **where farmers used FarmerChat** next to **what satellites saw on the land**, so a reader can ask: where the weather turned bad, did high-use areas do better than low-use areas? "
        "It works at **zone level** (91 admin-2 zones, the finest level FarmerChat usage is recorded at) and **woreda level** (1,082 admin-3 woredas, including the 68 woredas in the experiment: Control, Treatment 1, Treatment 2). "
        "In woreda view, usage is the parent zone's value; satellite values are computed per woreda.", after=3)
rows = [("Layer", "What it shows", "Source"),
 ("FarmerChat use", "Questions per 1,000 people, count, share about weather or planting, by month (Oct 2025 to May 2026; 9,123 questions matched to zones)", "FarmerChat dataset (Hugging Face)"),
 ("Crop greenness", "Monthly NDVI on cropland only, and difference from the 2018 to 2024 normal", "MODIS via Planetary Computer; ESA WorldCover"),
 ("Rainfall", "Monthly rain and difference from normal, 2018 to Oct 2026", "CHIRPS v3 (UC Santa Barbara)"),
 ("Rainy-season onset", "Our own estimate of when the rains started, every woreda, 2018 to 2026, vs the 1998 to 2020 median (2026 matches the registry within 3 days for ~80% of its woredas)", "Daily CHIRPS v3"),
 ("Soil moisture", "Monthly, Jan 2024 onward, vs 2018 to 2023 normal (modelled, ~11 km pixels)", "ERA5-Land via Earth Engine")]
tb = d.add_table(rows=len(rows), cols=3); tb.style = "Table Grid"; tb.autofit = False
cw = [Inches(1.15), Inches(4.2), Inches(1.95)]
for i, r in enumerate(rows):
    for j, txt in enumerate(r):
        c = tb.rows[i].cells[j]; c.width = cw[j]; c.paragraphs[0].text = ""
        rr = c.paragraphs[0].add_run(txt); rr.font.size = Pt(8)
        if i == 0: rr.bold = True; rr.font.color.rgb = RGBColor(255, 255, 255); shade(c, "1D5FB8")

for j, col in enumerate(tb.columns): col.width = cw[j]
h2("2. How to use it")
bullets(["Choose a **Layer**, then drag the **month slider** or press Play. Click any area to open its charts (queries, topics, greenness, rainfall, soil moisture, onset by year).",
 "Switch **Zone level** to Admin 3, filter by **Experiment arm**, or use **Find** to jump to one place. **Copy link to this view** shares the exact map you are looking at.",
 "**Study woredas** tab: the 68 experiment woredas ranked by how late the rains started. **Results** tab: tests of usage against season shifts, with 2024 and earlier years as a yardstick."])
h2("3. What it can and cannot tell you")
bullets(["**Association only.** Heavy-use zones may differ in roads, phones, income or crops. FarmerChat records cover English-preferring users only, and start in Oct 2025, so there is no before-and-after for the app itself.",
 "**Known gaps, left visible.** No MODIS scenes for Jul to Oct 2025, so greenness is blank for those months and 2025 season markers are missing. Satellite pixels (1 to 5 km) are coarser than many woredas and farms.",
 "**Not yet possible:** showing whether the app improved yields. That needs recent zone yields (Ethiopian Statistics Service) and Digital Green's user-level records and programme start dates."])
h2("4. EDA of FarmerChat questions: key findings")
bullets(["**Countries ask different things.** Of 1.13 million questions (Kenya 858,674; India 238,030; Ethiopia 38,114), Ethiopia asks mostly about wheat, maize, coffee and teff; India about chili (27%), rice, wheat; Kenya about maize, cattle, chicken, coffee. One set of answers will not fit all.",
 "**Heavy repetition.** 65% of India's, 34% of Kenya's and 30% of Ethiopia's questions are asked more than once, so improving answers to a few common questions helps many farmers. Part of India's chili data looks like test traffic (Kenya and California places).",
 "**Short questions, long answers.** About 13 words in, about 270 words out. About 1 in 5 questions has no usable crop or animal label, and about 14% are too short or unclear to act on without confirming. 86% of answers do mention the crop or topic asked.",
 "**Similar questions get similar advice, mostly not local.** Across the top 5 assets in India, Nigeria and Ethiopia (2,000-question samples), irrigation and water-timing questions get the most consistent answers; broad pest and disease questions get the most generic ones. Answers were more alike within a state than across states in only 7 of 67 problems with enough data, so advice is rarely tailored to place.",
 "**Follow-ups cannot be verified.** The data has no session IDs or conversation history. Rules called 73.6% of questions follow-ups, and a language model barely agreed with them beyond chance (kappa 0.005), so follow-up labels should not be relied on yet."])
para(d, "EDA caveats: English-script questions only; text analysis on samples (up to 100,000 per country; 2,000 per asset); category labels and answer-similarity notes come from an AI model (Qwen) and an embedding model, not manual review. "
        "Credits: FarmerChat (Digital Green, CC BY 4.0); CHIRPS (CHC, UCSB); MODIS; ESA WorldCover; WorldPop; HarvestStat Africa; ERA5-Land (Copernicus C3S).", 7.6, GREY, before=5)
d.core_properties.title = "FarmerChat and satellite signals in Ethiopia: tool and EDA handout"
d.save(OUT); print("wrote", OUT)
