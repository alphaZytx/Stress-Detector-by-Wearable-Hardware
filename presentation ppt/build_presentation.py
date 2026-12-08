from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "wearable_stress_detection_presentation.pptx"
FIG = ROOT / "report_project" / "figures"

NAVY = RGBColor(15, 23, 42)
BLUE = RGBColor(37, 99, 235)
SKY = RGBColor(219, 234, 254)
ORANGE = RGBColor(234, 88, 12)
GREEN = RGBColor(22, 163, 74)
PURPLE = RGBColor(124, 58, 237)
SLATE = RGBColor(71, 85, 105)
MUTED = RGBColor(100, 116, 139)
LINE = RGBColor(226, 232, 240)
BG = RGBColor(248, 250, 252)
WHITE = RGBColor(255, 255, 255)


def text(slide, value, x, y, w, h, size=18, color=NAVY, bold=False,
         align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = Inches(0.03)
    tf.margin_right = Inches(0.03)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = valign
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = value
    run.font.name = "Aptos"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return box


def bullets(slide, values, x, y, w, h, size=15, color=SLATE):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = Inches(0.08)
    tf.margin_right = Inches(0.04)
    for i, value in enumerate(values):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = value
        p.font.name = "Aptos"
        p.font.size = Pt(size)
        p.font.color.rgb = color
        p.space_after = Pt(8)
        p.bullet = True
    return box


def rect(slide, x, y, w, h, fill, line=None, radius=False):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
    return shape


def picture(slide, path, x, y, w, h):
    slide.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def card(slide, x, y, w, h, title, body, accent=BLUE):
    rect(slide, x, y, w, h, WHITE, LINE, radius=True)
    rect(slide, x, y, 0.07, h, accent)
    text(slide, title, x + 0.22, y + 0.16, w - 0.35, 0.3, size=15, bold=True)
    text(slide, body, x + 0.22, y + 0.55, w - 0.38, h - 0.65, size=12, color=SLATE)


def base_slide(prs, title, kicker, number):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = BG
    rect(slide, 0, 0, 13.333, 0.12, BLUE)
    text(slide, kicker.upper(), 0.65, 0.34, 5.0, 0.22, size=9, color=BLUE, bold=True)
    text(slide, title, 0.65, 0.62, 11.5, 0.48, size=27, bold=True)
    text(slide, f"{number:02d}", 12.25, 0.66, 0.42, 0.25, size=12, color=MUTED, bold=True, align=PP_ALIGN.RIGHT)
    rect(slide, 0.65, 1.24, 1.0, 0.05, BLUE)
    text(slide, "Wearable Stress Detection System", 0.65, 7.14, 4.0, 0.18, size=8, color=MUTED)
    text(slide, "Alok Chandra  |  NIT Patna", 9.2, 7.14, 3.5, 0.18, size=8, color=MUTED, align=PP_ALIGN.RIGHT)
    return slide


def metric(slide, x, y, w, h, value, label, accent=BLUE):
    rect(slide, x, y, w, h, WHITE, LINE, radius=True)
    rect(slide, x, y, w, 0.08, accent)
    text(slide, value, x + 0.18, y + 0.22, w - 0.3, 0.48, size=26, color=accent, bold=True)
    text(slide, label, x + 0.18, y + 0.8, w - 0.3, 0.34, size=11, color=SLATE)


def main():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Slide 1: cover
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid(); slide.background.fill.fore_color.rgb = NAVY
    rect(slide, 0, 0, 0.22, 7.5, BLUE)
    rect(slide, 8.8, 0, 4.53, 7.5, RGBColor(30, 41, 59))
    if (FIG / "nit_patna_logo.png").exists():
        picture(slide, FIG / "nit_patna_logo.png", 0.82, 0.66, 1.1, 1.1)
    text(slide, "PROJECT PRESENTATION", 0.85, 2.02, 3.3, 0.25, size=11, color=SKY, bold=True)
    text(slide, "Real-time wearable\nstress detection", 0.82, 2.4, 7.6, 1.35, size=36, color=WHITE, bold=True)
    text(slide, "Multimodal sensing • personalized machine learning • live dashboard", 0.86, 4.05, 7.3, 0.35, size=16, color=RGBColor(191, 219, 254))
    text(slide, "Alok Chandra\nB.Tech+M.Tech (Dual Degree), 9th Semester\nECE, National Institute of Technology-Patna", 0.86, 5.0, 5.9, 0.9, size=15, color=WHITE)
    text(slide, "Under the supervision of Dr. Anupam Kumar", 0.86, 6.45, 5.9, 0.3, size=12, color=SKY)
    # A restrained hardware collage on the cover.
    picture(slide, FIG / "hardware" / "wearable_prototype_back.png", 9.4, 1.05, 2.95, 2.15)
    picture(slide, FIG / "hardware" / "max30105_module.png", 9.4, 3.55, 1.35, 1.55)
    picture(slide, FIG / "hardware" / "gsr_sensor.png", 10.95, 3.55, 1.35, 1.55)
    text(slide, "ECE PROJECT  |  2026", 9.4, 6.55, 2.95, 0.25, size=10, color=RGBColor(148, 163, 184), bold=True, align=PP_ALIGN.CENTER)

    # Slide 2: story
    slide = base_slide(prs, "Why this project?", "01 — motivation", 2)
    text(slide, "Stress is not a single-sensor problem.", 0.78, 1.7, 6.6, 0.6, size=27, color=NAVY, bold=True)
    text(slide, "The same person can show different physiological patterns across rest, movement, and daily activities. The project therefore combines complementary signals and preserves signal quality throughout the pipeline.", 0.8, 2.5, 5.8, 1.15, size=16, color=SLATE)
    metric(slide, 7.15, 1.7, 1.65, 1.45, "3", "sensor modalities", BLUE)
    metric(slide, 9.05, 1.7, 1.65, 1.45, "18", "model features", ORANGE)
    metric(slide, 10.95, 1.7, 1.65, 1.45, "1 Hz", "synchronized stream", GREEN)
    text(slide, "Project goals", 0.8, 4.35, 2.2, 0.35, size=19, bold=True)
    bullets(slide, [
        "Acquire BPM, GSR, and temperature from a compact wearable prototype.",
        "Convert raw packets into synchronized, quality-checked features.",
        "Use calibration and subject-held-out evaluation for a more realistic model assessment.",
        "Present the result in a dashboard that a user can understand.",
    ], 0.9, 4.85, 11.4, 1.55, size=15)

    # Slide 3: hardware
    slide = base_slide(prs, "What is inside the wearable?", "02 — hardware", 3)
    picture(slide, FIG / "hardware" / "wearable_prototype_back.png", 0.75, 1.58, 4.1, 2.95)
    text(slide, "Prototype view", 0.75, 4.67, 4.1, 0.25, size=12, color=MUTED, align=PP_ALIGN.CENTER)
    modules = [
        ("MAX30105", "BPM / optical quality", "max30105_module.png", BLUE),
        ("GSR", "Skin conductance", "gsr_sensor.png", ORANGE),
        ("MLX90614", "Body / ambient temperature", "mlx90614_module.png", GREEN),
        ("ESP8266", "Acquisition and transport", "esp8266_module.png", PURPLE),
    ]
    for i, (head, sub, image, accent) in enumerate(modules):
        x = 5.35 + (i % 2) * 3.65
        y = 1.58 + (i // 2) * 2.25
        rect(slide, x, y, 3.2, 1.85, WHITE, LINE, radius=True)
        picture(slide, FIG / "hardware" / image, x + 0.16, y + 0.16, 1.25, 1.18)
        rect(slide, x + 1.55, y + 0.18, 0.06, 1.28, accent)
        text(slide, head, x + 1.78, y + 0.38, 1.2, 0.3, size=15, bold=True)
        text(slide, sub, x + 1.78, y + 0.82, 1.2, 0.48, size=11, color=SLATE)
    text(slide, "The ESP8266 handles acquisition and transport; the host performs signal processing, feature extraction, inference, and dashboard broadcasting.", 5.4, 6.25, 6.8, 0.42, size=13, color=SLATE)

    # Slide 4: pipeline
    slide = base_slide(prs, "From raw signal to stress estimate", "03 — processing pipeline", 4)
    steps = [
        ("01", "Acquire", "Raw sensor packets", BLUE),
        ("02", "Synchronize", "1 Hz aligned stream", SKY),
        ("03", "Calibrate", "120 s resting baseline", ORANGE),
        ("04", "Extract", "18 features / 30 s window", GREEN),
        ("05", "Predict", "Personalized Extra Trees", PURPLE),
    ]
    for i, (num, head, body, accent) in enumerate(steps):
        x = 0.78 + i * 2.42
        rect(slide, x, 2.0, 1.95, 2.0, WHITE, LINE, radius=True)
        rect(slide, x, 2.0, 1.95, 0.12, accent)
        text(slide, num, x + 0.18, 2.35, 0.6, 0.3, size=17, color=accent, bold=True)
        text(slide, head, x + 0.18, 2.82, 1.55, 0.3, size=17, bold=True)
        text(slide, body, x + 0.18, 3.3, 1.5, 0.45, size=12, color=SLATE)
        if i < 4:
            rect(slide, x + 1.97, 2.95, 0.38, 0.06, RGBColor(148, 163, 184))
    text(slide, "Feature contract", 0.8, 4.85, 2.0, 0.3, size=20, bold=True)
    text(slide, "7 heart-rate descriptors  +  8 GSR descriptors  +  3 temperature descriptors  =  18 model inputs", 0.8, 5.35, 11.6, 0.4, size=18, color=BLUE, bold=True, align=PP_ALIGN.CENTER)
    text(slide, "SpO₂, infrared intensity, finger presence, and packet quality remain visible auxiliary signals rather than hidden classifier inputs.", 1.0, 6.05, 11.2, 0.45, size=13, color=SLATE, align=PP_ALIGN.CENTER)

    # Slide 5: data
    slide = base_slide(prs, "Data used for evaluation", "04 — dataset and protocol", 5)
    picture(slide, FIG / "dataset_overview.png", 0.75, 1.58, 6.0, 3.55)
    metric(slide, 7.35, 1.65, 1.65, 1.35, "61", "subjects", BLUE)
    metric(slide, 9.2, 1.65, 1.65, 1.35, "85,600", "1 Hz rows", ORANGE)
    metric(slide, 11.05, 1.65, 1.65, 1.35, "14,946", "feature windows", GREEN)
    text(slide, "Evaluation protocol", 7.35, 3.55, 3.0, 0.3, size=19, bold=True)
    bullets(slide, [
        "Subject-held-out validation reduces leakage from overlapping windows.",
        "The primary personalized model uses a 120-second resting calibration.",
        "Person 1 and Person 2 recordings are demonstration data for alignment and visualization, not labelled training data.",
    ], 7.45, 4.05, 5.0, 1.55, size=14)
    text(slide, "Scope: public-dataset metrics are not clinical accuracy or physical-device accuracy.", 7.4, 6.05, 5.0, 0.42, size=13, color=ORANGE, bold=True)

    # Slide 6: BPM charts
    slide = base_slide(prs, "BPM comparison across people and days", "05 — demonstration recordings", 6)
    chart_files = [
        ("person1_day1_bpm_comparison.png", 0.72, 1.5, "Person 1 • Day 1"),
        ("person1_day2_bpm_comparison.png", 4.5, 1.5, "Person 1 • Day 2"),
        ("person1_day3_bpm_comparison.png", 8.28, 1.5, "Person 1 • Day 3"),
        ("person2_day1_bpm_comparison.png", 0.72, 4.0, "Person 2 • Day 1"),
        ("person2_day2_bpm_comparison.png", 4.5, 4.0, "Person 2 • Day 2"),
        ("person2_day3_bpm_comparison.png", 8.28, 4.0, "Person 2 • Day 3"),
    ]
    for filename, x, y, label in chart_files:
        picture(slide, FIG / filename, x, y, 3.55, 2.05)
        text(slide, label, x, y + 2.12, 3.55, 0.18, size=10, color=SLATE, bold=True, align=PP_ALIGN.CENTER)
    text(slide, "Solid blue = MAX30102 BPM   |   dashed orange = pulse-oximeter BPM   |   missing-finger samples are blank", 0.85, 6.82, 11.7, 0.2, size=10, color=MUTED, align=PP_ALIGN.CENTER)

    # Slide 7: results
    slide = base_slide(prs, "What did the model evaluation show?", "06 — results", 7)
    picture(slide, FIG / "model_comparison.png", 0.7, 1.55, 6.55, 3.85)
    text(slide, "Best personalized path", 7.75, 1.6, 4.6, 0.3, size=18, bold=True)
    metric(slide, 7.75, 2.05, 2.15, 1.35, "95.74%", "accuracy", BLUE)
    metric(slide, 10.15, 2.05, 2.15, 1.35, "0.954", "macro-F1", GREEN)
    metric(slide, 7.75, 3.7, 2.15, 1.35, "0.994", "ROC-AUC", ORANGE)
    metric(slide, 10.15, 3.7, 2.15, 1.35, "0.912", "legacy soft-voting accuracy", PURPLE)
    text(slide, "Reading the result", 7.75, 5.45, 3.0, 0.3, size=18, bold=True)
    text(slide, "Calibration and person-relative features are promising. However, more participants wearing the actual prototype are needed before making hardware or clinical claims.", 7.75, 5.9, 4.7, 0.68, size=14, color=SLATE)

    # Slide 8: dashboard
    slide = base_slide(prs, "Live dashboard: from prediction to feedback", "07 — user interface", 8)
    picture(slide, FIG / "calibration_capture.png", 0.75, 1.55, 5.85, 4.5)
    picture(slide, FIG / "live_stress_alert.png", 6.75, 1.55, 5.85, 4.5)
    rect(slide, 0.75, 6.2, 5.85, 0.42, BLUE, radius=True)
    rect(slide, 6.75, 6.2, 5.85, 0.42, ORANGE, radius=True)
    text(slide, "Resting calibration", 0.75, 6.28, 5.85, 0.18, size=13, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    text(slide, "Elevated stress state + breathing prompt", 6.75, 6.28, 5.85, 0.18, size=13, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    text(slide, "Displayed context includes probability, BPM, HRV proxy, GSR, temperature, connection status, alerts, and session history.", 1.0, 6.8, 11.3, 0.2, size=10, color=MUTED, align=PP_ALIGN.CENTER)

    # Slide 9: close
    slide = base_slide(prs, "Conclusion and next steps", "08 — takeaways", 9)
    text(slide, "A complete, inspectable wearable pipeline", 0.8, 1.65, 7.2, 0.5, size=27, bold=True)
    text(slide, "The project connects sensing, data quality, personalization, model evaluation, and human-facing feedback in one workflow.", 0.82, 2.35, 6.2, 0.8, size=17, color=SLATE)
    card(slide, 7.5, 1.65, 4.8, 1.25, "Achieved", "Multimodal prototype, synchronized features, separate BPM comparisons, ML evaluation, and dashboard evidence.", BLUE)
    card(slide, 7.5, 3.12, 4.8, 1.25, "Main lesson", "A high score is not enough: provenance, leakage-safe evaluation, and honest scope boundaries matter.", GREEN)
    card(slide, 7.5, 4.59, 4.8, 1.25, "Next study", "Collect synchronized labels on the actual wearable and measure motion, placement, packet loss, and calibration effects.", ORANGE)
    rect(slide, 0.82, 4.05, 5.8, 1.85, NAVY, radius=True)
    text(slide, "Thank you", 1.05, 4.55, 5.35, 0.48, size=30, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    text(slide, "Questions and discussion", 1.05, 5.15, 5.35, 0.28, size=15, color=SKY, align=PP_ALIGN.CENTER)

    prs.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
