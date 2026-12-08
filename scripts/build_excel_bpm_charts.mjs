import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const repoRoot = path.resolve(path.dirname(decodeURIComponent(new URL(import.meta.url).pathname)), "..");
const dataRoot = path.join(repoRoot, "Data_for_chart");
const outputRoot = path.join(repoRoot, "Charts");

function parseSession(text) {
  const rows = text.trimEnd().split(/\r?\n/).map((line) => line.split(","));
  const maxHeaderIndex = rows.findIndex((row) => row[0] === "timestamp");
  const pulseMarkerIndex = rows.findIndex((row) => row[0].startsWith("using pulse oximeter data"));
  const number = (value) => value === "" ? null : Number(value);
  const maxHeaders = rows[maxHeaderIndex];
  const maxValues = rows.slice(maxHeaderIndex + 1, pulseMarkerIndex).filter((row) => row.length === 9).map((row) => [
    row[0], number(row[1]), number(row[2]), number(row[3]), number(row[4]), number(row[5]), number(row[6]),
    row[7] === "" ? null : row[7] === "true", row[8] === "" ? null : row[8] === "true",
  ]);
  const pulseHeaders = rows[pulseMarkerIndex + 1];
  const pulseValues = rows.slice(pulseMarkerIndex + 2).filter((row) => row.length >= 4).map((row) => [row[0], number(row[1]), number(row[2]), number(row[3])]);
  return { maxHeaders, maxValues, pulseHeaders, pulseValues };
}

async function loadSession(person, dayNumber, readingNumber) {
  const filePath = path.join(dataRoot, person, `day${dayNumber}`, `reading${readingNumber}.csv`);
  return parseSession(await fs.readFile(filePath, "utf8"));
}

async function loadDay(person, dayNumber) {
  const sessions = [];
  for (let readingNumber = 1; readingNumber <= 5; readingNumber += 1) {
    sessions.push({ readingNumber, session: await loadSession(person, dayNumber, readingNumber) });
  }
  const maxHeaders = ["reading", ...sessions[0].session.maxHeaders];
  const pulseHeaders = ["reading", ...sessions[0].session.pulseHeaders];
  const maxValues = sessions.flatMap(({ readingNumber, session }) => session.maxValues.map((row) => [readingNumber, ...row]));
  const pulseValues = sessions.flatMap(({ readingNumber, session }) => session.pulseValues.map((row) => [readingNumber, ...row]));
  const chartValues = sessions.flatMap(({ readingNumber, session }) => session.maxValues.map((maxRow, index) => [
    readingNumber, maxRow[0], maxRow[1] === null || maxRow[1] === 0 ? null : maxRow[1], session.pulseValues[index][1],
  ]));
  return { maxHeaders, maxValues, pulseHeaders, pulseValues, chartValues };
}

function buildSheet(sheet, data, person, dayNumber) {
  sheet.showGridLines = false;
  sheet.mergeCells("A1:O1");
  sheet.getRange("A1").values = [[`${person} — Day ${dayNumber}`]];
  sheet.getRange("A1:O1").format = { font: { bold: true, color: "#1F2937" }, rowHeight: 26 };
  sheet.mergeCells("A2:O2");
  sheet.getRange("A2").values = [["MAX30102, pulse oximeter, and thermometer readings with BPM comparison"]];
  sheet.getRange("A2:O2").format = { font: { italic: true, color: "#6B7280" } };

  sheet.mergeCells("A3:J3");
  sheet.getRange("A3").values = [["using MAX30102 sensor data"]];
  sheet.getRange("A3:J3").format = { fill: "#1F4E78", font: { bold: true, color: "#FFFFFF" } };
  sheet.mergeCells("L3:O3");
  sheet.getRange("L3").values = [["using pulse oximeter data (thermometer)"]];
  sheet.getRange("L3:O3").format = { fill: "#7C3AED", font: { bold: true, color: "#FFFFFF" } };
  sheet.mergeCells("Q3:T3");
  sheet.getRange("Q3").values = [["BPM chart data; dropped samples omitted"]];
  sheet.getRange("Q3:T3").format = { fill: "#374151", font: { bold: true, color: "#FFFFFF" } };

  sheet.getRange("A4:J4").values = [data.maxHeaders];
  sheet.getRange("L4:O4").values = [data.pulseHeaders];
  sheet.getRange("Q4:T4").values = [["reading", "Timestamp", "MAX30102 BPM", "Pulse oximeter BPM"]];
  for (const range of ["A4:J4", "L4:O4", "Q4:T4"]) {
    sheet.getRange(range).format = { fill: "#D9EAF7", font: { bold: true, color: "#1F2937" }, wrapText: true, verticalAlignment: "center" };
  }

  const maxEndRow = 4 + data.maxValues.length;
  const pulseEndRow = 4 + data.pulseValues.length;
  const chartEndRow = 4 + data.chartValues.length;
  sheet.getRange(`A5:J${maxEndRow}`).values = data.maxValues;
  sheet.getRange(`L5:O${pulseEndRow}`).values = data.pulseValues;
  sheet.getRange(`Q5:T${chartEndRow}`).values = data.chartValues;
  for (const range of [`A4:J${maxEndRow}`, `L4:O${pulseEndRow}`, `Q4:T${chartEndRow}`]) {
    sheet.getRange(range).format.borders = { preset: "insideHorizontal", style: "thin", color: "#E5E7EB" };
    sheet.getRange(range).format.verticalAlignment = "center";
  }
  sheet.getRange(`C5:D${maxEndRow}`).format.numberFormat = "0.0";
  sheet.getRange(`C5:C${maxEndRow}`).format.numberFormat = "0";
  sheet.getRange(`E5:G${maxEndRow}`).format.numberFormat = "0.00";
  sheet.getRange(`H5:H${maxEndRow}`).format.numberFormat = "0";
  sheet.getRange(`M5:M${pulseEndRow}`).format.numberFormat = "0";
  sheet.getRange(`N5:N${pulseEndRow}`).format.numberFormat = "0.0";
  sheet.getRange(`O5:O${pulseEndRow}`).format.numberFormat = "0.00";
  sheet.getRange(`S5:T${chartEndRow}`).format.numberFormat = "0";

  const widths = { A: 9, B: 21, C: 8, D: 8, E: 13, F: 18, G: 9, H: 10, I: 14, J: 10, K: 3, L: 9, M: 21, N: 8, O: 8, P: 3, Q: 9, R: 21, S: 16, T: 18 };
  for (const [column, width] of Object.entries(widths)) sheet.getRange(`${column}1:${column}${Math.max(maxEndRow, pulseEndRow)}`).format.columnWidth = width;
  sheet.freezePanes.freezeRows(4);
}

function addBpmChart(sheet, data, person, dayNumber) {
  const endRow = data.chartValues.length + 4;
  const chart = sheet.charts.add("line", [sheet.getRange(`R4:R${endRow}`), sheet.getRange(`S4:S${endRow}`), sheet.getRange(`T4:T${endRow}`)]);
  chart.setPosition("A163", "O185");
  chart.title = `${person} Day ${dayNumber}: BPM comparison (dropped samples omitted)`;
  chart.titleTextStyle.fontSize = 12;
  chart.titleTextStyle.typeface = "Arial";
  chart.legend = { position: "top", textStyle: { typeface: "Arial", fontSize: 10 } };
  chart.xAxis = { axisType: "textAxis", textStyle: { typeface: "Arial", fontSize: 10 } };
  chart.yAxis = { numberFormatCode: "0", numberFormatSourceLinked: false, textStyle: { typeface: "Arial", fontSize: 10 } };
  chart.xAxis.title.text = "Timestamp";
  chart.yAxis.title.text = "BPM";
  chart.series.items[0].name = "MAX30102 BPM";
  chart.series.items[1].name = "Pulse oximeter BPM";
  chart.series.items[0].fill = "#2563EB";
  chart.series.items[1].fill = "#EA580C";
}

async function buildWorkbook(person) {
  const workbook = Workbook.create();
  for (let dayNumber = 1; dayNumber <= 3; dayNumber += 1) {
    const sheet = workbook.worksheets.add(`Day ${dayNumber}`);
    const data = await loadDay(person, dayNumber);
    buildSheet(sheet, data, person, dayNumber);
    addBpmChart(sheet, data, person, dayNumber);
  }
  return workbook;
}

await fs.mkdir(outputRoot, { recursive: true });
for (const [person, filename] of [["person 1", "person_1_bpm_comparison.xlsx"], ["person 2", "person_2_bpm_comparison.xlsx"]]) {
  const workbook = await buildWorkbook(person);
  const output = await SpreadsheetFile.exportXlsx(workbook);
  await output.save(path.join(outputRoot, filename));
  console.log(`saved ${filename}`);
}
