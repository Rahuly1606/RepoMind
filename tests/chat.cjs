const { chromium } = require("../frontend/node_modules/playwright");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({
    channel: process.env.BROWSER_CHANNEL || "msedge",
  });
  const page = await browser.newPage({
    viewport: { width: 1220, height: 870 },
  });
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).first().click();
  const input = page.getByPlaceholder(/Ask about/);
  page.setDefaultTimeout(40000);
  page.on("pageerror", (error) => console.error(error.message));
  let created = false;
  try {
    await page.goto("http://127.0.0.1:3001");
    await click("Open local workspace");
    await click("Import repository");
    await page.locator("[type=file]").setInputFiles(".data/interview.zip");
    await page.locator("[name=branch]").fill("stream-" + Date.now());
    await click("Start indexing");
    await page.getByText("Index details").waitFor();
    created = true;
    await click("Ask AI");
    await input.fill("How does subtotal combine the items?");
    await click("Send");
    await page.getByText("Checking evidence…").waitFor();
    await page.screenshot({ path: "docs/chat-stream.png" });
    const stopped = page.waitForResponse(
      (res) =>
        res.url().endsWith("/api") &&
        res.request().postDataJSON()?.op === "stop",
      { timeout: 10000 },
    );
    await click("Stop generation");
    assert.equal((await stopped).status(), 200);
    console.log("Stop request accepted");
    await input.fill("Explain the relationship between checkout and subtotal.");
    await click("Send");
    console.log("Retry sent");
    await page.getByRole("button", { name: "Copy answer" }).first().waitFor();
    await page.screenshot({ path: "docs/chat-result.png", fullPage: true });
    await page
      .getByRole("button", { name: /\[1\].*L/ })
      .first()
      .click();
    await page.locator("mark").first().waitFor();
    await click("Ask AI");
    await page.getByRole("button", { name: "Copy answer" }).first().waitFor();
    await page.waitForTimeout(2500);
    assert.equal(
      await page.getByRole("button", { name: "Copy answer" }).count(),
      1,
      "cancelled chat persisted",
    );
    console.log(
      "Streaming, cancellation, persistence and source navigation passed",
    );
  } catch (error) {
    console.error(error.message);
    console.error(
      (await page.locator("[role=alert]").allTextContents()).join(" "),
    );
    throw error;
  } finally {
    if (created) {
      page.on("dialog", (dialog) => dialog.accept());
      await click("Delete repository");
      await page.getByRole("heading", { name: "Repositories" }).waitFor();
    }
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
