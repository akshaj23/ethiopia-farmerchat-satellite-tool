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
sec.left_margin = sec.right_margin = Inches(0.6); sec.top_margin = Inches(0.4); sec.bottom_margin = Inches(0.35)
n = d.styles["Normal"]; n.font.name = "Arial"; n.font.size = Pt(7.6)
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
t = d.add_table(rows=1, cols=3); t.autofit = False
w = [Inches(5.0), Inches(1.15), Inches(1.15)]
for i, c in enumerate(t.rows[0].cells): c.width = w[i]; shade(c, "EEF4FC")
for i, col in enumerate(t.columns): col.width = w[i]
c0, c1, c2 = t.rows[0].cells
c0.paragraphs[0].text = ""; runs(c0.paragraphs[0], "**Open the tool (no login, runs in any browser)**")
p = c0.add_paragraph(); hyperlink(p, TOOL, TOOL)
p = c0.add_paragraph(); p.paragraph_format.space_before = Pt(4); runs(p, "**Code and data pipeline (GitHub)**")
p = c0.add_paragraph(); hyperlink(p, REPO, REPO)
para(c0, "Raw data, rasters, FarmerChat records and the EDA notebooks are not in the repository.", 7.6, GREY, before=4)
for cc, url, cap in ((c1, TOOL, "Scan: open the tool"), (c2, REPO, "Scan: GitHub repo")):
    buf = io.BytesIO(); qrcode.make(url, box_size=6, border=1).save(buf); buf.seek(0)
    cc.paragraphs[0].add_run().add_picture(buf, width=Inches(0.9)); para(cc, cap, 7.2, GREY)

h2("1. The satellite tool: what it is")
para(d, "A map that puts **where farmers used FarmerChat** next to **what satellites saw on the land**: where the weather turned bad, did high-use areas do better than low-use areas? Works by **zone** (91 admin-2 zones, the finest level of FarmerChat usage) or **woreda** (1,082 admin-3, incl. the 68 experiment woredas: Control, Treatment 1, Treatment 2). Woredas show their parent zone's usage; satellite values are per woreda.", after=3)
def grid(rows, widths):
    tb = d.add_table(rows=len(rows), cols=len(rows[0])); tb.style = "Table Grid"; tb.autofit = False
    for i, r in enumerate(rows):
        for j, txt in enumerate(r):
            c = tb.rows[i].cells[j]; c.width = widths[j]; c.paragraphs[0].text = ""
            rr = c.paragraphs[0].add_run(txt); rr.font.size = Pt(7.5)
            if i == 0: rr.bold = True; rr.font.color.rgb = RGBColor(255, 255, 255); shade(c, "1D5FB8")
    for j, col in enumerate(tb.columns): col.width = widths[j]
SRC = [('Source', 'Feature we use', 'How it helps', 'In tool'), ('FarmerChat (Hugging Face)', 'Questions per zone and month; share about weather, planting, pests, fertilizer (Oct 2025 to May 2026; 9,123 matched to zones)', 'Shows where and when farmers sought advice: the usage side of every comparison', 'Yes'), ('CHIRPS v3 rainfall (UC Santa Barbara)', 'Monthly and daily rain per woreda (~5 km), 1998 to Oct 2026', 'Rain vs normal; our own rains-start (onset) date. Lets us separate a dry year from a real change in farming', 'Yes'), ('MODIS NDVI (Planetary Computer) + ESA WorldCover', '16-day greenness, cropland pixels only, 2018 to Oct 2026', 'Crop condition, green-up date, peak greenness, season length', 'Yes'), ('WorldPop; admin boundaries', 'Population; admin-2 and admin-3 codes', 'Fair usage rates (per 1,000 people) and one key to join every source', 'Yes'), ('HarvestStat Africa', 'Zone yields and crop area, 2003 to 2021', 'Checks greenness against real yields (a weak match) and compares crops grown with crops asked about', 'Results tab'), ('Google Earth Engine', 'Soil moisture, plus extra rainfall, soil and imagery datasets (see section 3)', 'Independent data to test our own estimates; no large downloads', 'Soil moisture')]
EE = [('Earth Engine dataset', 'What we took', 'Status'), ('ERA5-Land (ECMWF model)', 'Soil moisture, top 7 cm, monthly, every woreda and zone (area-weighted)', 'In the tool: map layers and panel chart'), ('CHIRPS v2 daily; NASA IMERG; JAXA GSMaP; ERA5-Land daily', 'Daily rain per woreda, 2026, to re-run our onset rule on independent sources', 'Built and compared with the registry; kept out of the menu (2026 only)'), ('iSDAsoil Africa (30 m)', 'Clay, sand, pH, organic carbon, nitrogen per woreda', 'Built; kept out of the menu'), ('Sentinel-2 (10 m)', 'Finer greenness for the 68 study woredas, where 1 km MODIS blurs small areas', 'Tested only')]
h2("2. Data sources: features we use and how they help")
grid(SRC, [Inches(1.3), Inches(2.4), Inches(2.6), Inches(0.9)])
h2("3. Google Earth Engine, in this tool")
para(d, "Google's online library of satellite and climate data. The analysis runs on Google's servers and we download only one number per woreda, not huge image files. It needs a Google sign-in and a Cloud project; ours is on the free non-commercial research tier (research and teaching only, monthly quota).", after=3)
grid(EE, [Inches(1.75), Inches(3.0), Inches(2.45)])
para(d, "**Why it helps:** many woredas are only a few km across, so Earth Engine's finer, independent data let us check our CHIRPS-based onset dates and add soil context. **Limit:** ERA5-Land is a ~11 km weather model, so neighbouring woredas can share a value. Sources are shown side by side, never blended.", before=3)
h2("4. How to use it")
bullets(['Pick a **Layer**, drag the **month slider** or press Play, and click any area for its charts. Switch **Zone level** to Admin 3, filter by **Experiment arm**, or **Find** a place; **Copy link to this view** shares your exact map.', '**Study woredas** tab ranks the 68 experiment woredas by how late the rains started. **Results** tab tests usage against season shifts, with 2024 and earlier years as a yardstick.'])
h2("5. What it can and cannot tell you")
bullets(['**Association only.** Heavy-use zones may differ in roads, phones, income or crops; FarmerChat records cover English-preferring users and start Oct 2025, so there is no before-and-after for the app.', '**Gaps left visible.** No MODIS scenes Jul to Oct 2025 (greenness blank, no 2025 season markers). Satellite pixels (1 to 5 km) are coarser than many woredas and farms.', '**Not yet possible:** showing the app improved yields. That needs recent zone yields (Ethiopian Statistics Service) and Digital Green user-level records and programme start dates.'])
h2("6. EDA of FarmerChat questions: key findings")
bullets(['**Countries ask different things.** Of 1.13 million questions (Kenya 858,674; India 238,030; Ethiopia 38,114): Ethiopia asks about wheat, maize, coffee, teff; India chili (27%), rice, wheat; Kenya maize, cattle, chicken, coffee.', "**Heavy repetition.** 65% of India's, 34% of Kenya's, 30% of Ethiopia's questions are asked more than once, so fixing a few common answers helps many farmers. Some India chili data looks like test traffic.", '**Short questions, long answers.** ~13 words in, ~270 out. About 1 in 5 questions has no usable crop or animal label; ~14% are too short or unclear to act on unconfirmed. 86% of answers mention the crop or topic asked.', '**Similar questions get similar advice, rarely local.** Top 5 assets in India, Nigeria, Ethiopia: irrigation-timing questions get the most consistent answers, broad pest and disease ones the most generic. Answers were more alike within a state than across states in only 7 of 67 problems.', '**Follow-ups cannot be verified.** No session IDs or history in the data. Rules called 73.6% follow-ups; a language model agreed barely beyond chance (kappa 0.005), so do not rely on follow-up labels yet.'])
para(d, "EDA caveats: English-script questions only; text analysis on samples (up to 100,000 per country; 2,000 per asset); categories and similarity notes come from AI models (Qwen, embeddings), not manual review. FarmerChat data: Digital Green, CC BY 4.0.", 7.2, GREY, before=4)
d.core_properties.title = "FarmerChat and satellite signals in Ethiopia: tool and EDA handout"
d.save(OUT); print("wrote", OUT)
