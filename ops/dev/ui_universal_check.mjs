// DEV check of apps/aurora-universal/web in Chromium against a live gateway. The page talks to the API through an
// injected window.auroraNative (same shape as the Electron bridge), implemented here with Node's fetch.
// env: AURORA_BASE (…/v1), AURORA_KEY, OUT (folder for screenshots + result.json),
//      STREAM=1: the bridge also offers requestStream (SSE read in Node, each event handed to the page as it arrives).
import { createRequire } from "module"; const require = createRequire(import.meta.url);
const { chromium } = require("playwright"); const fs = require("fs"); const path = require("path");
const BASE = process.env.AURORA_BASE, KEY = process.env.AURORA_KEY, OUT = process.env.OUT;
const page_url = "file://" + path.resolve(path.dirname(new URL(import.meta.url).pathname), "../../apps/aurora-universal/web/index.html");
const res = { checks: {}, console_errors: [] };
const browser = await chromium.launch();
async function run(viewport, shot) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 1, colorScheme: process.env.COLOR_SCHEME || "dark" });
  const page = await ctx.newPage();
  page.on("console", m => { if (m.type() === "error") res.console_errors.push(m.text()); });
  page.on("pageerror", e => res.console_errors.push(String(e)));
  await page.exposeFunction("__req", async (method, url, headers, body, timeoutMs) => {
    const r = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(timeoutMs || 180000) });
    return { status: r.status, text: await r.text() };
  });
  const ctrls = {};
  await page.exposeFunction("__sabort", id => ctrls[id] && ctrls[id].abort());
  await page.exposeFunction("__sreq", async (id, method, url, headers, body) => {
    const ac = new AbortController(); ctrls[id] = ac;
    try {
      const r = await fetch(url, { method, headers, body: JSON.stringify(body), signal: ac.signal });
      if (!(r.headers.get("content-type") || "").includes("text/event-stream")) return { status: r.status, text: await r.text() };
      const dec = new TextDecoder(); let buf = "";
      for await (const chunk of r.body) {
        buf += dec.decode(chunk, { stream: true }); let i;
        while ((i = buf.indexOf("\n\n")) >= 0) {
          const blk = buf.slice(0, i); buf = buf.slice(i + 2); let ev = "message", data = "";
          for (const l of blk.split("\n")) { if (l.startsWith("event: ")) ev = l.slice(7); else if (l.startsWith("data: ")) data += l.slice(6); }
          if (data) await page.evaluate(([id, ev, d]) => window.__sev(id, ev, d), [id, ev, JSON.parse(data)]);
        }
      }
      return { status: r.status, text: "" };
    } catch (e) { if (e.name === "AbortError") return { aborted: true }; throw e; }
    finally { delete ctrls[id]; }
  });
  await page.addInitScript(([b, k, stream]) => {
    window.auroraNative = { request: (...a) => window.__req(...a), getConfig: async () => ({ base: b, key: k }), setConfig: async () => true };
    if (stream) {
      const h = {}; window.__sev = (id, ev, d) => h[id] && h[id](ev, d);
      window.auroraNative.requestStream = async (m, u, hd, body, onEvent, signal) => {
        const id = String(Math.random()); h[id] = onEvent;
        signal && signal.addEventListener("abort", () => window.__sabort(id));
        try { const r = await window.__sreq(id, m, u, hd, body); if (r.aborted) { const e = new Error("aborted"); e.name = "AbortError"; throw e; } return r; }
        finally { delete h[id]; }
      };
    }
  }, [BASE, KEY, process.env.STREAM === "1"]);
  await page.goto(page_url);
  return page;
}
const page = await run({ width: 1280, height: 800 });
await page.waitForSelector("#status.ok", { timeout: 20000 });
await page.selectOption("#mode", "fast");
await page.fill("#q", "O meu número da sorte é 47. Responde só: entendido.");
await page.press("#q", "Enter");
await page.waitForSelector(".msg.ai [data-regen]", { timeout: 300000 });
if (process.env.STREAM === "1") {          // progressive text: sample the live bubble during a longer answer
  await page.click("#new"); await page.selectOption("#mode", "fast");
  await page.fill("#q", "Explica em cinco frases o que é o betão armado."); await page.press("#q", "Enter");
  const t0 = Date.now(); await page.waitForSelector("#live", { timeout: 30000 }); const lens = []; let first = null;
  while (Date.now() - t0 < 120000) {
    const n = await page.evaluate(() => { const e = document.querySelector("#live"); return e && !e.querySelector(".think") ? e.innerText.length : (e ? 0 : -1); });
    if (n > 0 && first === null) first = Date.now() - t0;
    if (n === -1) break; if (n > 0 && lens[lens.length - 1] !== n) lens.push(n);
    await page.waitForTimeout(100);
  }
  res.checks.stream_first_text_ms = first; res.checks.stream_distinct_lengths = lens.length;
  res.checks.stream_progressive = lens.length >= 3 && lens.every((v, i) => !i || v > lens[i - 1]);
  await page.screenshot({ path: path.join(OUT, "universal_stream_done.png") });
  await page.click("#convs li:nth-child(2) .open"); await page.waitForSelector(".msg.ai [data-regen]");
}
await page.fill("#q", "Qual é o meu número da sorte? Só o número.");
await page.press("#q", "Enter");
await page.waitForFunction(() => document.querySelectorAll(".msg.ai [data-regen]").length === 2 && !document.querySelector(".think") && !document.querySelector("#live"), null, { timeout: 300000 });
res.checks.second_answer = await page.locator(".msg.ai .b").nth(1).innerText();
await page.click(".msg.ai >> nth=1 >> [data-regen]");
await page.waitForFunction(() => [...document.querySelectorAll(".msg.ai .tools span")].some(s => s.textContent === "2/2") && !document.querySelector(".think") && !document.querySelector("#live"), null, { timeout: 300000 });
res.checks.regenerate_shows_2_of_2 = true;
await page.click(".msg.me >> nth=1 >> [data-edit]");
await page.fill("#edt", "Quanto é 6 vezes 7? Só o número.");
await page.click("#edsave");
await page.waitForFunction(() => [...document.querySelectorAll(".msg.me .tools span")].some(s => s.textContent === "2/2") && !document.querySelector(".think") && !document.querySelector("#live"), null, { timeout: 300000 });
res.checks.edited_answer = await page.locator(".msg.ai .b").nth(1).innerText();
await page.click(".msg.me >> nth=1 >> [data-nav]:not([disabled])");               // back to the first branch
await page.waitForFunction(() => document.querySelector(".msg.me:nth-child(3) .b")?.textContent.includes("sorte"), null, { timeout: 20000 });
res.checks.branch_switch_back = true;
await page.screenshot({ path: path.join(OUT, "universal_desktop.png") });
await page.fill("#search", "sorte"); await page.waitForTimeout(800);
res.checks.search_hits = await page.locator("#convs li").count();
await page.fill("#search", "inexistente-xyz"); await page.waitForTimeout(800);
res.checks.search_miss = await page.locator("#convs li").count();
await page.fill("#search", ""); await page.waitForTimeout(600);
// cancel a long generation
await page.click("#new"); await page.selectOption("#mode", "auto");
await page.fill("#q", "Escreve um texto longo, com 500 palavras, sobre pontes.");
await page.press("#q", "Enter");
await page.waitForSelector("#stop", { state: "visible" });
if (process.env.STREAM === "1") await page.waitForFunction(() => { const e = document.querySelector("#live"); return e && !e.querySelector(".think") && e.innerText.length > 20; }, null, { timeout: 180000 });
else await page.waitForTimeout(2500);
await page.click("#stop");
await page.waitForSelector("#send", { state: "visible", timeout: 30000 });
res.checks.after_cancel_status = await page.locator("#status").innerText();
res.checks.after_cancel_ai_messages = await page.locator(".msg.ai [data-regen]").count();
res.checks.after_cancel_marked_interrupted = await page.locator(".au-chip--warn", { hasText: "interrompida" }).count();
await page.screenshot({ path: path.join(OUT, "universal_after_cancel.png") });
const m = await run({ width: 390, height: 844 });
await m.waitForSelector("#status.ok", { timeout: 20000 });
await m.screenshot({ path: path.join(OUT, "universal_mobile.png") });
await browser.close();
fs.writeFileSync(path.join(OUT, "ui_result.json"), JSON.stringify(res, null, 1));
console.log(JSON.stringify(res, null, 1));
