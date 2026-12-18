import { SpreadsheetFile } from "@oai/artifact-tool";
import fs from "node:fs/promises";
import process from "node:process";

const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const task = JSON.parse(Buffer.concat(chunks).toString("utf8"));
const input = Buffer.from(task.data, "base64");
const wb = await SpreadsheetFile.importXlsx(input);
const sheet = wb.worksheets.getItem(task.sheet);
for (const edit of task.steps) {
  const cell = sheet.getRange(edit.cell);
  if (edit.problem === "wrong references" || edit.problem === "missing formula") {
    cell.formulas = [[edit.approved]];
  }
}
wb.recalculate();
const output = await SpreadsheetFile.exportXlsx(wb);
await output.save("checked.xlsx");
const bytes = await fs.readFile("checked.xlsx");
const saved = await SpreadsheetFile.importXlsx(bytes);
saved.recalculate();
const view = saved.worksheets.getItem(task.sheet);
for (const edit of task.steps) {
  if (view.getRange(edit.cell).values[0][0] !== edit.expected) throw Error("Recalculation failed");
}
for (const probe of task.probes) {
  const c = view.getRange(probe.input);
  const base = c.values[0][0];
  c.values = [[base + 1]];
  saved.recalculate();
  for (const [ref, number] of Object.entries(probe.results)) {
    if (view.getRange(ref).values[0][0] !== number) throw Error("Dependency failed");
  }
  c.values = [[base]];
  saved.recalculate();
}
await fs.writeFile("verified", String(task.probes.length), {flag:"wx"});

