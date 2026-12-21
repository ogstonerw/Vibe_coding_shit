// TB-001. Exercise the packaged UI against a new SQLite journal, never a user's server.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { createInterface } = require("node:readline");
const { chromium } = require("playwright-core");

async function smoke() {
  const pkg = path.resolve(process.argv[2]);
  const shots = path.resolve(process.argv[3]);
  fs.mkdirSync(shots, { recursive: true });
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "farm smoke "));
  const server = spawn("python3", ["-B", "-u", "-c", [
    "import farm_server as farm",
    "from pathlib import Path",
    "with farm.make_server(0, Path.cwd() / 'test.sqlite3') as server:",
    "    print(server.server_port)",
    "    server.serve_forever()",
  ].join("\n")], {
    cwd: dir, env: { PATH: process.env.PATH, PYTHONPATH: pkg },
    stdio: ["ignore", "pipe", "inherit"],
  });
  let browser;
  try {
    const lines = createInterface({ input: server.stdout });
    const [port] = await once(lines, "line", { signal: AbortSignal.timeout(10000) });
    assert.match(port, /^\d+$/);
    const base = "http://127.0.0.1:" + port;
    browser = await chromium.launch({ channel: "chrome", headless: true });
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    page.setDefaultTimeout(15000);
    const errors = [];
    page.on("pageerror", () => errors.push("page exception"));
    await page.route("**/*", route => {
      if (new URL(route.request().url()).origin === base) return route.continue();
      errors.push("external request");
      return route.abort();
    });
    const byId = name => page.getByTestId(name);
    const visible = (name, hasText) => byId(name).filter({ hasText }).waitFor();
    await page.goto(base);
    await page.locator('nav a[href="/dry-run"]').click();
    await page.getByText("Реальные ордера отключены", { exact: false }).first().waitFor();
    await visible("counts", "Событий 0 · Планов 0");
    async function run(key, disposition, expected, events, plans) {
      await byId("example-" + key).click();
      const response = page.waitForResponse(r =>
        r.url() === base + "/api/v1/dry-run" && r.request().method() === "POST");
      await byId("calculate").click();
      const data = await (await response).json();
      assert.equal(data.disposition, disposition);
      await visible("result", expected);
      await visible("counts", "Событий " + events + " · Планов " + plans);
      assert.equal(await byId("history-row").count(), events);
      console.log("TB-001", expected, disposition, { events, plans });
    }
    await run(1, "accepted", "0.012 BTC", 1, 1);
    await visible("plan", "22.2 из 22.5 USDT");
    await run(1, "duplicate", "Уже обработан", 1, 1);
    await run(3, "rejected", "MISSING_STOP", 2, 1);
    assert.equal(await byId("plan").count(), 0);
    await run(2, "accepted", "0.062 BTC", 3, 2);
    await page.reload();
    await visible("counts", "Событий 3 · Планов 2");
    await byId("history-row").filter({ hasText: "BTCUSDT LONG" }).click();
    await visible("result", "Из истории SQLite");
    await visible("plan", "0.012 BTC");
    await page.locator("main").evaluate(el => el.scrollTo(0, 0));
    const capture = name => page.screenshot({
      path: path.join(shots, name + ".png"), animations: "disabled",
    });
    await capture("desktop");
    assert.equal(page.url(), base + "/dry-run");
    assert.deepEqual(errors, []);
    if (process.env.GITHUB_ACTIONS === "true") {
      const jpg = await page.screenshot({ type: "jpeg", quality: 64, animations: "disabled" });
      for (const chunk of jpg.toString("base64").match(/.{1,4000}/g)) {
        console.log("FARM_SHOT " + chunk);
      }
    }
    for (const width of [390, 360]) {
      await page.setViewportSize({ width, height: 844 });
      await byId("plan").scrollIntoViewIfNeeded();
      await capture("phone-" + width);
      for (const name of ["calculate", "result", "plan", "history"]) {
        const box = await byId(name).boundingBox();
        assert(box && box.x >= -1 && box.x + box.width <= width + 1,
          name + " overflows at " + width + "px " + JSON.stringify(box));
      }
      console.log("PASS phone width", width);
    }
    assert.deepEqual(errors, []);
  } finally {
    server.kill();
    if (browser) await browser.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

smoke().catch(error => { console.error(error); process.exitCode = 1; });
