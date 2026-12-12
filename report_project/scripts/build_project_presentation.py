from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "report_project" / "figures"
OUT = ROOT / "output" / "ppt"
OUT.mkdir(parents=True, exist_ok=True)


# A quiet, screen-first palette: cool paper, deep ink, and two controlled
# signal accents. The deck deliberately avoids gradients, shadows, and a
# different visual treatment for every slide.
PAPER = RGBColor(245, 248, 250)
PAPER_ALT = RGBColor(251, 253, 254)
INK = RGBColor(15, 29, 40)
MUTED = RGBColor(91, 108, 118)
SLATE = RGBColor(43, 64, 76)
CLAY = RGBColor(18, 133, 145)
SAGE = RGBColor(43, 103, 243)
BLUE = RGBColor(42, 96, 177)
OCHRE = RGBColor(219, 151, 54)
ROSE = RGBColor(205, 91, 87)
LINE = RGBColor(211, 222, 229)
WHITE = RGBColor(255, 255, 255)
DARK = RGBColor(12, 31, 45)
LIGHT_SAGE = RGBColor(229, 239, 250)
LIGHT_CLAY = RGBColor(222, 244, 244)
LIGHT_BLUE = RGBColor(229, 237, 247)
LIGHT_OCHRE = RGBColor(249, 240, 220)
LIGHT_ROSE = RGBColor(248, 232, 231)

W = 13.333
H = 7.5
BODY_FONT = "Helvetica Neue"
DISPLAY_FONT = "Avenir Next"


def add_rect(slide, x, y, w, h, fill=None, line=None, width=0.8):
    shape = slide.shapes.add_shape(
        MSO_AUTO_SHAPE_TYPE.RECTANGLE,
        Inches(x), Inches(y), Inches(w), Inches(h),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill or PAPER_ALT
    shape.line.color.rgb = line or (fill or PAPER_ALT)
    shape.line.width = Pt(width)
    return shape


def add_outline_box(slide, x, y, w, h, line=LINE, fill=WHITE, width=0.8):
    return add_rect(slide, x, y, w, h, fill=fill, line=line, width=width)


def add_text(
    slide,
    text,
    x,
    y,
    w,
    h,
    size=18,
    color=INK,
    bold=False,
    align=PP_ALIGN.LEFT,
    font=BODY_FONT,
    valign=MSO_ANCHOR.TOP,
    margin=0.02,
    italic=False,
):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(margin)
    frame.margin_bottom = Inches(margin)
    frame.vertical_anchor = valign
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return box


def add_bullets(slide, lines, x, y, w, h, size=11, color=MUTED, spacing=1.08):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.02)
    frame.margin_right = Inches(0.02)
    frame.margin_top = Inches(0.01)
    frame.margin_bottom = Inches(0.01)
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = "•  " + line
        paragraph.font.name = BODY_FONT
        paragraph.font.size = Pt(size)
        paragraph.font.color.rgb = color
        paragraph.line_spacing = spacing
    return box


def add_rule(slide, x, y, w, color=LINE, thickness=0.8):
    return add_rect(slide, x, y, w, thickness / 72, fill=color, line=color, width=0)


def add_picture_contain(slide, path, x, y, w, h, background=None, border=LINE):
    path = Path(path)
    with Image.open(path) as image:
        iw, ih = image.size
    if background is not None:
        add_outline_box(slide, x, y, w, h, line=border, fill=background)
    scale = min(w / iw, h / ih)
    rw, rh = iw * scale, ih * scale
    slide.shapes.add_picture(
        str(path),
        Inches(x + (w - rw) / 2),
        Inches(y + (h - rh) / 2),
        width=Inches(rw),
        height=Inches(rh),
    )


def add_label(slide, text, x, y, w, color=CLAY, align=PP_ALIGN.LEFT):
    return add_text(slide, text.upper(), x, y, w, 0.18, size=8.5, color=color,
                    bold=True, align=align, margin=0)


def add_section_title(slide, number, section, title, subtitle=None, dark=False):
    label_color = LIGHT_CLAY if dark else CLAY
    title_color = WHITE if dark else INK
    subtitle_color = RGBColor(213, 222, 218) if dark else MUTED
    line_color = RGBColor(113, 132, 132) if dark else LINE
    add_text(slide, f"{number:02d}", 0.72, 0.23, 0.52, 0.56, size=22,
             color=label_color, bold=True, font=DISPLAY_FONT, margin=0)
    add_label(slide, section, 1.42, 0.31, 4.8, color=label_color)
    add_text(slide, title, 0.72, 0.76, 12.0, 0.44, size=25, color=title_color,
             bold=True, font=DISPLAY_FONT, margin=0)
    if subtitle:
        add_text(slide, subtitle, 0.74, 1.28, 11.85, 0.24, size=10.6,
                 color=subtitle_color, margin=0)
    add_rule(slide, 0.72, 1.68, 11.9, color=line_color, thickness=0.8)


def add_footer(slide, number, dark=False):
    color = RGBColor(171, 193, 198) if dark else RGBColor(122, 143, 153)
    rule = RGBColor(65, 92, 101) if dark else LINE
    add_rule(slide, 0.72, 6.98, 11.9, color=rule, thickness=0.6)
    add_text(slide, "WEARABLE STRESS DETECTION  /  PROJECT PRESENTATION", 0.74, 7.11,
             5.8, 0.14, size=7.1, color=color, margin=0)
    add_text(slide, f"{number:02d}", 12.05, 7.11, 0.55, 0.14, size=7.1,
             color=color, align=PP_ALIGN.RIGHT, margin=0)


def add_stat(slide, value, label, x, y, w, accent=CLAY, value_size=24):
    add_text(slide, value, x, y, w, 0.42, size=value_size, color=INK, bold=True,
             font=DISPLAY_FONT)
    add_text(slide, label, x, y + 0.46, w, 0.36, size=9.4, color=MUTED)
    add_rule(slide, x, y + 0.92, w, color=accent, thickness=1.7)


def add_numbered_row(slide, number, title, body, x, y, w, accent=CLAY, line=True):
    add_text(slide, f"{number:02d}", x, y, 0.42, 0.28, size=12, color=accent,
             bold=True, font=DISPLAY_FONT, margin=0)
    add_text(slide, title, x + 0.58, y - 0.01, w - 0.58, 0.22, size=13.2,
             color=INK, bold=True, margin=0)
    add_text(slide, body, x + 0.58, y + 0.29, w - 0.58, 0.43, size=10.4,
             color=MUTED, margin=0)
    if line:
        add_rule(slide, x, y + 0.91, w, color=LINE, thickness=0.7)


def new_slide(prs, color=PAPER):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color
    return slide


def build_deck():
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)

    # 1. Title: a quiet editorial cover with one strong image and a single
    # accent. The title wording is intentionally refreshed on the cover only.
    slide = new_slide(prs, DARK)
    add_rect(slide, 0, 0, 0.14, H, fill=CLAY, line=CLAY, width=0)
    add_rect(slide, 7.42, 0, 5.91, H, fill=RGBColor(229, 239, 242),
             line=RGBColor(229, 239, 242), width=0)
    add_text(slide, "ECE  /  NIT PATNA", 0.82, 0.55, 3.0, 0.2, size=8.5,
             color=LIGHT_CLAY, bold=True, margin=0)
    add_rule(slide, 0.82, 0.92, 1.1, color=CLAY, thickness=2.0)
    add_picture_contain(slide, FIG / "nit_patna_logo.png", 11.28, 0.48, 1.18, 1.18,
                        background=RGBColor(229, 239, 242), border=RGBColor(229, 239, 242))
    add_text(slide, "Stress detection,\nmade inspectable.", 0.82, 1.58, 6.0, 1.35,
             size=34, color=WHITE, bold=True, font=DISPLAY_FONT, margin=0)
    add_text(slide, "Wearable sensing  ·  physiological signals  ·  machine learning",
             0.84, 3.32, 5.85, 0.25, size=12.5, color=RGBColor(208, 224, 228), margin=0)
    add_text(slide, "A multimodal sensing and machine-learning system for an\ninspectable, non-diagnostic stress cue.",
             0.84, 3.92, 5.35, 0.62, size=15, color=RGBColor(181, 204, 210), margin=0)
    add_rule(slide, 0.84, 4.95, 5.1, color=RGBColor(65, 96, 108), thickness=0.8)
    add_text(slide, "ALOK CHANDRA", 0.84, 5.26, 2.25, 0.22, size=10.2,
             color=LIGHT_CLAY, bold=True, margin=0)
    add_text(slide, "B.Tech + M.Tech (Dual Degree), 9th Semester  |  ECE\nNational Institute of Technology Patna  |  Supervisor: Dr. Anupam Kumar",
             0.84, 5.62, 5.85, 0.53, size=10.3, color=RGBColor(181, 204, 210), margin=0)
    add_text(slide, "01  /  15", 0.84, 6.73, 1.0, 0.18, size=8.2,
             color=RGBColor(151, 180, 187), bold=True, margin=0)
    add_picture_contain(slide, FIG / "hardware" / "wearable_prototype_back.png",
                        7.83, 1.46, 4.68, 4.93, background=WHITE, border=WHITE)
    add_text(slide, "PHYSICAL PROTOTYPE / SENSING PATH", 7.88, 6.58, 4.0, 0.18,
             size=8.1, color=RGBColor(70, 96, 104), bold=True, margin=0)
    add_text(slide, "01", 12.42, 7.11, 0.38, 0.14, size=7.1,
             color=RGBColor(70, 96, 104), align=PP_ALIGN.RIGHT, margin=0)

    # 2. Motivation.
    slide = new_slide(prs)
    add_section_title(slide, 2, "WHY THIS MATTERS", "Stress is a pattern across signals, not one number.",
                      "A wearable can provide an early, supportive cue when the physiological pattern is changing.")
    add_text(slide, "Heart rate, skin conductance, and temperature each tell only part of the story. The project brings them together without presenting the result as a medical diagnosis.",
             0.82, 2.0, 5.35, 1.78, size=17.6, color=INK, bold=True, font=DISPLAY_FONT)
    add_text(slide, "The design question is practical: can a person see what the system measured, how it interpreted the window, and when the evidence is weak?",
             0.84, 4.04, 5.1, 0.62, size=11.5, color=MUTED)
    add_rule(slide, 6.75, 1.98, 5.48, color=LINE, thickness=0.8)
    add_numbered_row(slide, 1, "Measure", "Capture three physiological channels from a small wearable prototype.", 6.75, 2.18, 5.48, BLUE)
    add_numbered_row(slide, 2, "Interpret", "Convert a validated 30-second window into a stress probability.", 6.75, 3.34, 5.48, SAGE)
    add_numbered_row(slide, 3, "Support", "Show the result with quality, context, and self-regulation cues.", 6.75, 4.50, 5.48, CLAY, line=False)
    add_rect(slide, 0.82, 5.58, 11.42, 0.82, fill=LIGHT_SAGE, line=LIGHT_SAGE, width=0)
    add_label(slide, "PROJECT GOAL", 1.08, 5.84, 1.35, color=SAGE)
    add_text(slide, "An explainable, real-time stress cue from wearable signals — for research and supportive monitoring.",
             2.55, 5.77, 9.1, 0.28, size=13.4, color=INK, bold=True)
    add_footer(slide, 2)

    # 3. Contribution.
    slide = new_slide(prs)
    add_section_title(slide, 3, "PROJECT CONTRIBUTION", "Project contribution")
    contribution_rows = [
        ("01", "Two public sources", "WESAD + HHISS with namespaced subjects.", BLUE),
        ("02", "Training-to-serving parity", "18-feature order, cadence, calibration, and quality gates.", SAGE),
        ("03", "Probability fusion", "SVM, Random Forest, XGBoost, and MLP as a lightweight fallback.", OCHRE),
        ("04", "Personalized live path", "120 s resting calibration for user-relative features.", CLAY),
        ("05", "Inspectable dashboard", "Context and uncertainty remain visible to the user.", ROSE),
    ]
    for i, (num, title, body, accent) in enumerate(contribution_rows):
        y = 2.02 + i * 0.92
        add_text(slide, num, 0.82, y + 0.03, 0.55, 0.28, size=17.5, color=accent,
                 bold=True, font=DISPLAY_FONT, margin=0)
        add_text(slide, title, 1.62, y, 4.15, 0.34, size=16.2,
                 color=INK, bold=True, margin=0)
        add_text(slide, body, 6.12, y - 0.01, 5.78, 0.54, size=13.8,
                 color=MUTED, margin=0)
        add_rule(slide, 0.82, y + 0.7, 11.4, color=LINE, thickness=1.0)
    add_footer(slide, 3)

    # 4. Architecture.
    slide = new_slide(prs)
    add_section_title(slide, 4, "SYSTEM ARCHITECTURE", "One timing contract connects the prototype to the dashboard.",
                      "Raw packets become regularized samples, model windows, predictions, and a human-facing session state.")
    stages = [
        ("SENSORS", "MAX30105\nGSR\nMLX90614", BLUE),
        ("ACQUIRE", "ESP8266\nUSB serial\n115200 baud", SAGE),
        ("PROCESS", "Clock\nregularization\nquality gates", OCHRE),
        ("FEATURES", "30 s window\n18 features\n120 s calibration", CLAY),
        ("INFER", "Extra Trees\nor soft voting\nGASI path", ROSE),
        ("PRESENT", "FastAPI\nWebSocket\nReact + sessions", SLATE),
    ]
    x0, y0, box_w, gap = 0.74, 2.25, 1.84, 0.23
    for i, (label, body, accent) in enumerate(stages):
        x = x0 + i * (box_w + gap)
        add_outline_box(slide, x, y0, box_w, 2.05, line=LINE, fill=WHITE)
        add_rect(slide, x, y0, box_w, 0.07, fill=accent, line=accent, width=0)
        add_label(slide, label, x + 0.16, y0 + 0.28, box_w - 0.32, color=accent, align=PP_ALIGN.CENTER)
        add_text(slide, body, x + 0.16, y0 + 0.75, box_w - 0.32, 0.98, size=13,
                 color=INK, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        if i < len(stages) - 1:
            add_rule(slide, x + box_w + 0.04, y0 + 1.01, gap - 0.08, color=LINE, thickness=1.2)
    add_rect(slide, 1.1, 5.18, 11.1, 0.75, fill=DARK, line=DARK, width=0)
    add_label(slide, "OPERATIONAL CADENCE", 1.43, 5.44, 1.72, color=LIGHT_CLAY)
    add_text(slide, "PPG ~100 Hz  ·  GSR ~20 Hz  ·  temperature ~4 Hz  →  one processed sample/s  →  prediction every 5 s",
             3.37, 5.36, 8.32, 0.26, size=13, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    add_footer(slide, 4)

    # 5. Hardware.
    slide = new_slide(prs)
    add_section_title(slide, 5, "PHYSICAL PROTOTYPE", "The sensing stack is small; the verification boundary is not.",
                      "Three model channels are acquired through an ESP8266 host, with optical and contact signals used for quality checks.")
    add_picture_contain(slide, FIG / "hardware" / "wearable_prototype_back.png", 0.78, 1.93, 5.15, 3.85,
                        background=WHITE)
    add_text(slide, "Prototype assembly / sensor placement", 0.84, 5.95, 4.2, 0.2,
             size=8.7, color=MUTED, italic=True)
    hardware = [
        ("MAX30105", FIG / "hardware" / "max30105_module.png", "PPG: IR/red counts, BPM, SpO2 support", BLUE),
        ("GSR sensor", FIG / "hardware" / "gsr_sensor.png", "Skin conductance through analog ADC", SAGE),
        ("MLX90614", FIG / "hardware" / "mlx90614_module.png", "Object/skin and ambient temperature", OCHRE),
        ("ESP8266 / NodeMCU", FIG / "hardware" / "esp8266_board.png", "Transport, timing, and coordination", CLAY),
    ]
    for i, (title, path, desc, accent) in enumerate(hardware):
        y = 1.96 + i * 0.93
        add_picture_contain(slide, path, 6.52, y, 0.86, 0.72, background=WHITE)
        add_text(slide, title, 7.62, y + 0.08, 2.32, 0.23, size=12.5, color=INK, bold=True)
        add_text(slide, desc, 7.62, y + 0.38, 4.45, 0.25, size=10.2, color=MUTED)
        add_rule(slide, 7.62, y + 0.78, 4.42, color=accent, thickness=1.1)
    add_rect(slide, 6.52, 5.8, 5.56, 0.66, fill=LIGHT_BLUE, line=LIGHT_BLUE, width=0)
    add_label(slide, "ENGINEERING BOUNDARY", 6.76, 5.98, 1.72, color=BLUE)
    add_text(slide, "A connected USB port is not proof of acquisition: raw bytes, valid samples, windows, and a dashboard prediction must all be observed.",
             8.62, 5.91, 3.1, 0.34, size=9.8, color=INK, bold=True)
    add_footer(slide, 5)

    # 6. Data sources.
    slide = new_slide(prs)
    add_section_title(slide, 6, "DATA SOURCES", "Different evidence streams answer different questions.",
                      "Public datasets support model development; physical recordings support synchronization and chart validation.")
    add_picture_contain(slide, FIG / "dataset_overview.png", 0.76, 1.92, 6.42, 3.78, background=WHITE)
    add_text(slide, "Data-source overview", 0.82, 5.86, 2.0, 0.18, size=8.7, color=MUTED, italic=True)
    add_stat(slide, "61", "public subjects / WESAD + HHISS", 7.68, 2.04, 1.35, BLUE, 24)
    add_stat(slide, "85,600", "unified 1 Hz rows", 9.39, 2.04, 1.55, SAGE, 21)
    add_stat(slide, "14,946", "30 s feature windows", 11.25, 2.04, 1.2, CLAY, 18)
    add_bullets(slide, [
        "WESAD: 15 subjects; hardware-compatible legacy and personalized evaluation.",
        "HHISS: 46 namespaced subjects; cross-source harmonization and domain audit.",
        "Project recordings: 2 people × 3 days × 5 readings/day × 31 samples/reading.",
        "Slow thermometer readings were placed on the common timeline with labelled endpoint averages.",
    ], 7.7, 3.55, 4.6, 1.75, size=10.5, color=MUTED, spacing=1.06)
    add_rect(slide, 0.78, 6.2, 11.45, 0.42, fill=LIGHT_CLAY, line=LIGHT_CLAY, width=0)
    add_text(slide, "Important distinction: demonstration recordings are not labelled stress-training data.",
             1.02, 6.31, 10.98, 0.18, size=11.2, color=INK, bold=True, align=PP_ALIGN.CENTER)
    add_footer(slide, 6)

    # 7. Personalized inference.
    slide = new_slide(prs)
    add_section_title(slide, 7, "PERSONALIZED INFERENCE",
                      "The model adapts to each wearer’s resting state.",
                      "Calibration changes the feature representation; it does not retrain the classifier during a session.")
    personalization = [
        ("01  CALIBRATE", "120 s resting\nHR · GSR · temp means", BLUE),
        ("02  NORMALIZE", "HR/GSR relative to rest\nTemperature as Δ from rest", SAGE),
        ("03  CLASSIFY", "18-feature window\nPersonalized Extra Trees", OCHRE),
        ("04  SMOOTH", "EMA state update\nNew score every 5 s", CLAY),
    ]
    x0, y0, w0, gap = 0.83, 2.05, 2.58, 0.38
    for i, (label, body, accent) in enumerate(personalization):
        x = x0 + i * (w0 + gap)
        add_outline_box(slide, x, y0, w0, 1.62, line=accent, fill=WHITE)
        add_label(slide, label, x + 0.16, y0 + 0.2, w0 - 0.32, color=accent, align=PP_ALIGN.CENTER)
        add_text(slide, body, x + 0.16, y0 + 0.56, w0 - 0.32, 0.82, size=13.2,
                 color=INK, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        if i < len(personalization) - 1:
            add_rule(slide, x + w0 + 0.07, y0 + 0.81, gap - 0.14, color=LINE, thickness=1.1)
    add_rect(slide, 0.83, 4.24, 5.45, 1.38, fill=DARK, line=DARK, width=0)
    add_label(slide, "CALIBRATED PATH", 1.12, 4.52, 2.25, color=LIGHT_CLAY)
    add_text(slide, "Complete HR, GSR, and temperature baselines activate the personalized path.",
             1.12, 4.9, 4.7, 0.46, size=13.2, color=WHITE, bold=True)
    add_rect(slide, 6.72, 4.24, 5.5, 1.38, fill=LIGHT_SAGE, line=LIGHT_SAGE, width=0)
    add_label(slide, "FALLBACK", 7.02, 4.52, 1.55, color=SAGE)
    add_bullets(slide, [
        "Soft voting serves before calibration or when the bundle is unavailable.",
        "The same 18-feature contract is preserved end to end.",
    ], 7.02, 4.84, 4.85, 0.58, size=10.2, color=INK, spacing=1.02)
    add_text(slide, "Calibration is a setup phase; its windows are excluded from scored evaluation.",
             2.1, 6.18, 9.1, 0.22, size=10.2, color=CLAY, bold=True, align=PP_ALIGN.CENTER)
    add_footer(slide, 7)

    # 8. Models.
    slide = new_slide(prs)
    add_section_title(slide, 8, "MODEL ECOSYSTEM", "Model plurality is useful when the deployment path is explicit.",
                      "Four conventional models provide a lightweight fallback; personalization and temporal context are evaluated separately.")
    models = [
        ("SVM", "smooth boundary", BLUE),
        ("Random Forest", "bagged trees", SAGE),
        ("XGBoost", "boosted interactions", OCHRE),
        ("MLP", "dense nonlinear model", ROSE),
    ]
    for i, (name, desc, accent) in enumerate(models):
        x = 0.95 + i * 2.1
        add_label(slide, f"0{i + 1}", x, 2.12, 0.32, color=accent)
        add_text(slide, name, x, 2.47, 1.72, 0.26, size=14, color=INK, bold=True)
        add_text(slide, desc, x, 2.82, 1.72, 0.22, size=9.5, color=MUTED)
        add_rule(slide, x, 3.25, 1.72, color=accent, thickness=1.4)
    add_rule(slide, 1.0, 3.64, 7.56, color=LINE, thickness=1.1)
    add_rule(slide, 4.76, 3.64, 0.01, color=LINE, thickness=1.1)
    add_text(slide, "EQUAL-WEIGHT SOFT VOTING", 2.35, 4.04, 4.9, 0.24, size=15,
             color=INK, bold=True, font=DISPLAY_FONT, align=PP_ALIGN.CENTER)
    add_text(slide, "p_vote = (p_SVM + p_RF + p_XGB + p_MLP) / 4", 2.35, 4.45, 4.9, 0.24,
             size=11.5, color=MUTED, align=PP_ALIGN.CENTER)
    add_rule(slide, 8.92, 2.1, 0.01, color=LINE, thickness=1.0)
    add_label(slide, "DEPLOYMENT PATHS", 9.35, 2.13, 2.2, color=CLAY)
    add_numbered_row(slide, 1, "Fallback", "Soft voting is available before personal calibration.", 9.35, 2.55, 2.75, BLUE)
    add_numbered_row(slide, 2, "Personalized", "Extra Trees uses user-relative features after 120 s rest.", 9.35, 3.73, 2.75, CLAY)
    add_numbered_row(slide, 3, "GASI", "Temporal context, uncertainty, abstention, and guarded memory.", 9.35, 4.91, 2.75, SAGE, line=False)
    add_footer(slide, 8)

    # 9. Runtime decision path.
    slide = new_slide(prs)
    add_section_title(slide, 9, "RUNTIME DECISION",
                      "A live score is only shown with its evidence.",
                      "The service combines signal validity, model output, smoothing, and session context before the dashboard responds.")
    steps = [
        ("01", "Signal gate", "1 Hz summaries pass HR, GSR, and temperature quality checks.", BLUE),
        ("02", "Window", "A 30 s rolling window produces 18 features every 5 s.", SAGE),
        ("03", "Decision", "The model returns P(stress); EMA smoothing reduces flicker.", OCHRE),
        ("04", "User state", "The dashboard pairs the label with physiology, quality, and history.", CLAY),
    ]
    for i, (num, title, body, accent) in enumerate(steps):
        x = 0.82 + i * 3.04
        add_text(slide, num, x, 2.25, 0.55, 0.42, size=21, color=accent, bold=True,
                 font=DISPLAY_FONT, margin=0)
        add_rule(slide, x, 2.9, 2.45, color=accent, thickness=1.8)
        add_text(slide, title, x, 3.2, 2.45, 0.25, size=14.2, color=INK, bold=True)
        add_text(slide, body, x, 3.62, 2.45, 0.72, size=10.2, color=MUTED)
        if i < 3:
            add_rule(slide, x + 2.51, 2.48, 0.43, color=LINE, thickness=1.0)
    add_rect(slide, 0.82, 5.27, 5.45, 0.96, fill=DARK, line=DARK, width=0)
    add_label(slide, "VISIBLE STATE", 1.12, 5.55, 1.55, color=LIGHT_CLAY)
    add_text(slide, "Baseline / stress / uncertain  ·  probability  ·  confidence  ·  sensor quality",
             1.12, 5.88, 4.7, 0.22, size=10.2, color=WHITE, bold=True)
    add_rect(slide, 6.72, 5.27, 5.35, 0.96, fill=LIGHT_CLAY, line=LIGHT_CLAY, width=0)
    add_label(slide, "NEXT STEP", 7.02, 5.55, 1.25, color=CLAY)
    add_text(slide, "Record annotations or open guided breathing; the prompt never changes the model output.",
             7.02, 5.84, 4.65, 0.28, size=10.0, color=INK, bold=True)
    add_footer(slide, 9)

    # 10. Model comparison.
    slide = new_slide(prs)
    add_section_title(slide, 10, "MODEL COMPARISON", "Probability fusion is competitive on the defined legacy protocol.",
                      "Subject-held-out WESAD evaluation; the chart is read together with the protocol, not in isolation.")
    add_picture_contain(slide, FIG / "model_comparison.png", 0.72, 1.9, 8.25, 4.55, background=WHITE)
    add_text(slide, "Legacy hardware-compatible comparison", 0.78, 6.0, 3.5, 0.18,
             size=8.7, color=MUTED, italic=True)
    add_rule(slide, 9.45, 2.02, 2.8, color=LINE, thickness=0.8)
    add_label(slide, "HEADLINE RESULT", 9.45, 2.25, 2.6, color=CLAY)
    add_stat(slide, "0.912", "soft-voting accuracy", 9.45, 2.72, 2.6, CLAY, 26)
    add_stat(slide, "0.903", "soft-voting macro-F1", 9.45, 4.03, 2.6, SAGE, 26)
    add_text(slide, "Averages four stress probabilities and stays lightweight enough to serve as the pre-calibration path.",
             9.45, 5.48, 2.65, 0.58, size=10.4, color=MUTED)
    add_footer(slide, 10)

    # 11. Primary result.
    slide = new_slide(prs)
    add_section_title(slide, 11, "PRIMARY RESULT", "Personalization is strongest within its defined WESAD protocol.",
                      "Cross-source evidence adds an important caution: good within-protocol performance does not remove domain shift.")
    add_picture_contain(slide, FIG / "primary_vs_gasi.png", 0.7, 1.92, 8.0, 4.55, background=WHITE)
    add_text(slide, "Primary path versus temporal research path", 0.77, 6.0, 4.1, 0.18,
             size=8.7, color=MUTED, italic=True)
    add_rule(slide, 9.05, 2.02, 3.0, color=LINE, thickness=0.8)
    add_label(slide, "EVIDENCE SUMMARY", 9.05, 2.25, 2.9, color=CLAY)
    add_stat(slide, "95.74%", "Personalized Extra Trees accuracy", 9.05, 2.72, 3.0, BLUE, 23)
    add_stat(slide, "0.954", "personalized macro-F1", 9.05, 4.03, 3.0, SAGE, 25)
    add_stat(slide, "0.993", "source-predictability accuracy", 9.05, 5.34, 3.0, ROSE, 25)
    add_footer(slide, 11)

    # 12. Dashboard.
    slide = new_slide(prs)
    add_section_title(slide, 12, "HUMAN-FACING BEHAVIOUR", "The dashboard keeps the estimate connected to its evidence.",
                      "A prediction is shown with physiology, quality, connection state, calibration progress, and session history.")
    add_picture_contain(slide, FIG / "live_baseline.png", 0.75, 1.94, 5.82, 3.72, background=WHITE)
    add_picture_contain(slide, FIG / "session_detail.png", 6.78, 1.94, 5.78, 3.72, background=WHITE)
    add_text(slide, "Live baseline", 0.82, 5.86, 1.2, 0.18, size=8.7, color=MUTED, italic=True)
    add_text(slide, "Session detail", 6.85, 5.86, 1.35, 0.18, size=8.7, color=MUTED, italic=True)
    add_rect(slide, 0.78, 6.22, 11.55, 0.36, fill=LIGHT_SAGE, line=LIGHT_SAGE, width=0)
    add_text(slide, "live state  ·  probability  ·  HR / GSR / temperature  ·  quality  ·  calibration  ·  session history",
             1.0, 6.31, 11.1, 0.16, size=10.2, color=INK, bold=True, align=PP_ALIGN.CENTER)
    add_footer(slide, 12)

    # 13. Workbook charts.
    slide = new_slide(prs)
    add_section_title(slide, 13, "RECORDING EVIDENCE", "Separate sessions remain separate on purpose.",
                      "Workbook-derived figures preserve participant, day, device, and missingness boundaries instead of merging them into one attractive line.")
    add_picture_contain(slide, FIG / "excel_workbook_physiology.png", 0.7, 1.93, 8.08, 4.55, background=WHITE)
    add_text(slide, "Workbook-derived physiology chart", 0.77, 6.0, 3.2, 0.18, size=8.7, color=MUTED, italic=True)
    add_rule(slide, 9.15, 2.03, 3.0, color=LINE, thickness=0.8)
    add_label(slide, "WHAT IS PRESERVED", 9.15, 2.26, 2.8, color=CLAY)
    add_bullets(slide, [
        "BPM, SpO2, temperature, and GSR remain separate chart families.",
        "D1-R1 through D3-R5 keep their own 0–900 s axes.",
        "MAX30102 and reference traces remain distinct series.",
        "Day boundaries and missingness remain visible.",
        "The charts validate synchronization, not stress classification.",
    ], 9.15, 2.72, 3.0, 2.62, size=10.6, color=MUTED, spacing=1.08)
    add_rule(slide, 9.15, 5.78, 2.95, color=BLUE, thickness=1.5)
    add_text(slide, "Publication-oriented vector figures", 9.15, 5.93, 2.95, 0.18,
             size=9.5, color=BLUE, bold=True)
    add_footer(slide, 13)

    # 14. Quality and limits.
    slide = new_slide(prs)
    add_section_title(slide, 14, "QUALITY AND LIMITS", "Honest interpretation is part of the system design.",
                      "Model evidence, hardware evidence, and demonstration-chart evidence are kept separate.")
    add_picture_contain(slide, FIG / "excel_workbook_quality.png", 0.7, 1.92, 7.28, 4.56, background=WHITE)
    add_text(slide, "Quality view from the authoritative workbooks", 0.77, 6.0, 4.0, 0.18,
             size=8.7, color=MUTED, italic=True)
    add_rule(slide, 8.7, 2.02, 3.45, color=LINE, thickness=0.8)
    add_label(slide, "THREE BOUNDARIES", 8.7, 2.25, 3.1, color=CLAY)
    boundaries = [
        ("01", "Temperature", "Thermometer samples more slowly than 30 s; endpoint averages are labelled estimates.", OCHRE),
        ("02", "Labels", "Two-person recordings have no synchronized stress labels, so they cannot validate classification performance.", ROSE),
        ("03", "Clinical scope", "A consumer pulse oximeter is a comparison channel, not a gold-standard clinical instrument.", SAGE),
    ]
    for i, (num, title, body, accent) in enumerate(boundaries):
        y = 2.73 + i * 1.12
        add_text(slide, num, 8.7, y, 0.4, 0.23, size=11.5, color=accent, bold=True,
                 font=DISPLAY_FONT, margin=0)
        add_text(slide, title, 9.25, y - 0.01, 2.8, 0.22, size=12.5, color=INK, bold=True)
        add_text(slide, body, 9.25, y + 0.33, 2.85, 0.52, size=9.8, color=MUTED)
        if i < 2:
            add_rule(slide, 8.7, y + 0.95, 3.35, color=LINE, thickness=0.7)
    add_footer(slide, 14)

    # 15. Conclusion.
    slide = new_slide(prs, DARK)
    add_rect(slide, 0, 0, 0.13, H, fill=CLAY, line=CLAY, width=0)
    add_section_title(slide, 15, "CONCLUSION", "From sensor packets to an inspectable stress estimate.",
                      "The project is strongest when every performance claim remains tied to the protocol that produced it.", dark=True)
    add_rule(slide, 0.82, 2.22, 11.35, color=RGBColor(113, 132, 132), thickness=0.8)
    add_label(slide, "WHAT IS READY", 0.84, 2.55, 2.0, color=LIGHT_CLAY)
    add_bullets(slide, [
        "End-to-end hardware-to-dashboard path",
        "Subject-safe model evaluation",
        "Four-model soft-voting fallback",
        "Personalized Extra Trees deployment path",
        "Separate workbook-derived publication charts",
    ], 0.84, 2.96, 5.15, 1.75, size=12, color=WHITE, spacing=1.12)
    add_rule(slide, 6.73, 2.55, 0.8, color=CLAY, thickness=1.8)
    add_label(slide, "NEXT STUDY", 7.08, 2.55, 2.0, color=LIGHT_CLAY)
    add_bullets(slide, [
        "Collect synchronized labels on actual hardware",
        "Recruit more independent participants",
        "Quantify placement, packet loss, and contact effects",
        "Report calibration, abstention, and coverage beside accuracy",
    ], 7.08, 2.96, 5.0, 1.75, size=12, color=WHITE, spacing=1.12)
    add_rule(slide, 0.84, 5.55, 11.3, color=RGBColor(113, 132, 132), thickness=0.8)
    add_text(slide, "Thank you", 0.84, 5.85, 2.0, 0.35, size=21, color=WHITE, bold=True, font=DISPLAY_FONT)
    add_text(slide, "Alok Chandra  |  ECE, NIT Patna  |  Supervisor: Dr. Anupam Kumar", 4.1, 5.94,
             7.95, 0.2, size=11.5, color=RGBColor(213, 222, 218), align=PP_ALIGN.RIGHT)
    add_footer(slide, 15, dark=True)

    out = OUT / "wearable_stress_detection_project.pptx"
    prs.save(out)
    print(out)


if __name__ == "__main__":
    build_deck()
