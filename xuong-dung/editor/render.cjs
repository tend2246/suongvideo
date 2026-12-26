// Dùng OpenReel đã build, chỉ phục vụ tệp cục bộ trong phiên Chrome riêng.
const { chromium } = require("../editor_src/apps/web/node_modules/@playwright/test");
const fs = require("node:fs");
const path = require("node:path");
const dist = path.resolve(__dirname, "../editor_dist");
const [project, target] = process.argv.slice(2);

async function render() {
  const browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--disable-background-timer-throttling", "--disable-renderer-backgrounding"],
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, serviceWorkers: "block" });
    const origin = "http://localhost:18768";
    const api = "/api/du-an/auto";
    await page.route("**/*", async route => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      const f = url.pathname;
      if (request.method() === "PUT") {
        // Cầu nối tự lưu sau khi xuất. Không ghi đè dự án nguồn.
        if (f === api + "/xuat") {
          const data = request.postDataBuffer();
          if (!data?.length) return route.fulfill({ status: 400 });
          fs.writeFileSync(target, data, { flag: "wx" });
        }
        return route.fulfill({ json: {} });
      }
      if (f === api + "/oreel") return route.fulfill({ path: project, contentType: "application/octet-stream" });
      const file = path.join(dist, f === "/" ? "index.html" : f);
      if (!file.startsWith(dist + path.sep) || !fs.statSync(file, { throwIfNoEntry: false })?.isFile()) {
        return route.fulfill({ status: 404 });
      }
      return route.fulfill({ path: file, headers: {
        "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Embedder-Policy": "require-corp",
      }});
    });
    await page.goto(origin + "/?xuong=auto");
    const label = text => page.getByText(text, { exact: true });
    await label("Đã mở").waitFor({ timeout: 60000 });
    await label("Xuất").last().click();
    console.log("OpenReel đang xuất MP4…");
    await Promise.all([
      page.waitForResponse(r => r.url() === origin + api + "/xuat" && r.ok(), { timeout: 1500000 }),
      label("Xuất video").last().click(),
    ]);
  } finally {
    await browser.close();
  }
}

render().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
