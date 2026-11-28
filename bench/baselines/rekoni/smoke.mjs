#!/usr/bin/env node
// Smoke test for the Rekoni bundle: replays the assertions of Rekoni's own unit tests at
// the pinned commit (services/rekoni/src/__tests__/demo.test.ts, hh.test.ts and
// docx.smoke.test.ts) against vendor/dist/rekoni-parser.cjs, using the demo files
// shipped in services/rekoni/demo/. PDFs go through recognizeFile(), i.e. the same
// path as the runner (MIME application/pdf -> extractDocument()). Then runs run.mjs once
// end to end. Exits non-zero on any mismatch.
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

console.log = console.error; // pdf.js / extractor logging -> stderr
const here = path.dirname(fileURLToPath(import.meta.url));
const rekoni = path.join(here, "vendor", "platform", "services", "rekoni");
process.chdir(here); // as in run.mjs: pdf.js cmaps/standard_fonts paths are cwd-relative
const R = createRequire(import.meta.url)(path.join(here, "vendor", "dist", "rekoni-parser.cjs"));

// Expected values copied from the upstream tests.
const cases = [
  ["demo/pdf6.pdf", { firstName: "Виктория", lastName: "Бондаренко", email: "wika.schneider@mail.ru", phone: "+7 952 929 53 49" }],
  ["demo/pdf5.pdf", { firstName: "Александр", lastName: "Сизых", city: "Томск", email: "alexsneezy@gmail.com", phone: "+7 953 920 11 22", skype: "https://join.skype.com/invite/hDFFG9b7tvRb", linkedin: "http://linkedin.com/in/asizykh" }],
  ["demo/pdf4.pdf", { firstName: "Алексей Владимирович", lastName: "Пешков", city: "Москва, м. Тимирязевская", email: "aleks.peshkov@gmail.com" }],
  ["demo/pdf3.pdf", { firstName: "Ильнур", lastName: "Сербаев", phone: "+7 917 049 18 13", skype: "serbaevilnur", city: "Уфа", email: "serbaevilnur@gmail.com" }],
  ["demo/pdf2.pdf", { firstName: "Дмитрий", lastName: "Войтенко", phone: "+7 960 986 12 95", email: "13unconnected37@gmail.com", city: "Новосибирск, м. Золотая нива" }],
  ["demo/pdf1.pdf", { firstName: "Sergey", lastName: "Ushnurtsev", email: "oceanite@yandex.ru", city: "Москва", github: "https://github.com/sergggio" }],
  ["demo/hh_err1.pdf", { format: "unknown", firstName: "Prosolupov", lastName: "Dmitry", email: "dmpros1987@gmail.com", phone: "+7 919 117 62 97", avatarName: "img_p0_1.jpeg" }],
];

let failures = 0;
const formats = {};
for (const [file, want] of cases) {
  const doc = await R.recognizeFile(path.join(rekoni, file));
  formats[file] = doc.format;
  for (const [k, v] of Object.entries(want)) {
    if (doc[k] !== v) {
      failures++;
      console.error(`FAIL ${file}: ${k} = ${JSON.stringify(doc[k])}, expected ${JSON.stringify(v)}`);
    }
  }
}

// docx.smoke.test.ts
const DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const fixture = path.join(rekoni, "src", "__tests__", "fixtures", "minimal-smoke.docx");
const { matched, content, error } = await R.extract("minimal-smoke.docx", DOCX_TYPE, fs.readFileSync(fixture));
if (error !== undefined || matched !== true || !content.includes("Hello DOCX smoke test")) {
  failures++;
  console.error(`FAIL docx extractor: matched=${matched} error=${error} content=${JSON.stringify(content)}`);
}
if (R.browserMimeType(fixture) !== DOCX_TYPE) {
  failures++;
  console.error(`FAIL mime type for .docx: ${R.browserMimeType(fixture)}`);
}

// run.mjs end to end (single-file mode prints the ReconiDocument).
const out = execFileSync(process.execPath, [path.join(here, "run.mjs"), path.join(rekoni, "demo", "pdf1.pdf")], {
  stdio: ["ignore", "pipe", "ignore"],
  encoding: "utf-8",
});
const viaCli = JSON.parse(out);
if (viaCli.format !== "podbor" || viaCli.lastName !== "Ushnurtsev") {
  failures++;
  console.error(`FAIL run.mjs: ${JSON.stringify({ format: viaCli.format, lastName: viaCli.lastName })}`);
}

if (failures) {
  console.error(`smoke test failed: ${failures} mismatch(es)`);
  process.exit(1);
}
console.error(`formats detected: ${JSON.stringify(formats)}`);
console.error(`ok: ${cases.length} upstream PDF test cases + docx extractor + run.mjs match`);
