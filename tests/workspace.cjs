const { chromium } = require("../frontend/node_modules/playwright");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({
    channel: process.env.BROWSER_CHANNEL || "msedge",
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 1280, height: 980 },
    });
    const tag = process.argv[2];
    const click = (name) =>
      page.getByRole("button", { name, exact: true }).first().click();
    await page.goto("http://127.0.0.1:3001");
    await click("Open local workspace");
    await click("Profile");
    await page.getByLabel("Display name").waitFor();
    await click("Profile");
    await page
      .locator(".row")
      .filter({ hasText: "storefront-" + tag })
      .click();
    await click("Compare");
    const scope = page.getByRole("region", { name: "Workspace analysis" });
    for (const label of await scope.locator("label").all()) {
      if (!(await label.innerText()).includes(tag))
        await label.locator("input").uncheck();
    }
    for (const label of await scope
      .locator("label")
      .filter({ hasText: tag })
      .all())
      await label.locator("input").check();
    await scope.getByLabel("Workspace name").fill("Shop " + tag);
    await click("Save workspace");
    await scope.getByRole("button", { name: "Remove workspace" }).waitFor();
    await click("Overview");
    await click("Compare");
    await scope
      .getByLabel("Saved workspaces")
      .selectOption({ label: "Shop " + tag + " (2)" });
    assert.equal(await scope.locator("input:checked").count(), 2);
    const input = scope.getByLabel("Search all indexed repositories");
    await input.fill("Which services use /orders?");
    await click("Search workspace");
    await scope.getByText("Source-backed answer").waitFor();
    page.once("dialog", (dialog) => dialog.accept("Saved routes"));
    await click("Rename conversation");
    await scope
      .locator("option")
      .filter({ hasText: "Saved routes (1)" })
      .waitFor({ state: "attached" });
    await page.reload();
    await page
      .locator(".row")
      .filter({ hasText: "storefront-" + tag })
      .click();
    await click("Compare");
    await scope
      .getByLabel("Saved workspaces")
      .selectOption({ label: "Shop " + tag + " (2)" });
    await scope
      .getByLabel("Saved conversations")
      .selectOption({ label: "Saved routes (1)" });
    await scope.getByText("Source-backed answer").waitFor();
    await input.fill("Who calls it?");
    await click("Search workspace");
    await scope.getByText("Interpreted as “Who calls GET /orders?”").waitFor();
    await page.screenshot({ path: "docs/persistent-workspace.png" });
    page.once("dialog", (dialog) => dialog.accept());
    await click("Delete conversation");
    await scope
      .getByText("Workspace conversation")
      .waitFor({ state: "hidden" });
    console.log(
      "Profile, saved conversation, reload, follow-up and deletion passed",
    );
    page.once("dialog", (dialog) => dialog.accept());
    await click("Remove workspace");
    await scope
      .getByRole("button", { name: "Remove workspace" })
      .waitFor({ state: "hidden" });
    console.log("Saved selection reopened and removed");
    await scope
      .getByLabel("Search all indexed repositories")
      .fill("Which services use /orders?");
    await click("Search workspace");
    const route = scope.locator("article").filter({ hasText: "GET /orders" });
    await route.getByText(/may call/).waitFor();
    await route.locator("summary").first().click();
    await route.locator("pre").first().waitFor();
    assert.equal(await route.locator("summary").count(), 2);
    await route.scrollIntoViewIfNeeded();
    await page.screenshot({ path: "docs/workspace.png" });
    await scope
      .getByLabel("Search all indexed repositories")
      .fill("Who calls it?");
    const explanation = scope.getByLabel(/Generate explanation/);
    await explanation.check();
    await click("Search workspace");
    await scope
      .getByText("Interpreted as “Who calls GET /orders?”")
      .waitFor({ timeout: 80000 });
    const claim = scope.getByText(/shop\.ts invokes the fetch API/);
    await claim.waitFor();
    await claim.scrollIntoViewIfNeeded();
    await scope.getByText("Workspace conversation").waitFor();
    await page.screenshot({ path: "docs/workspace-followup.png" });
    await explanation.uncheck();
    console.log("Follow-up resolved to the selected route");
    await scope
      .locator("label")
      .filter({ hasText: "orders-" + tag })
      .locator("input")
      .uncheck();
    assert.equal(await route.count(), 0);
    assert.equal(await scope.getByText("Workspace conversation").count(), 0);
    await scope.getByLabel("Search all indexed repositories").fill("orders");
    await click("Search workspace");
    await scope.getByText("Retrieved sources").waitFor();
    assert.equal(
      await scope
        .locator("summary")
        .filter({ hasText: "orders-" + tag })
        .count(),
      0,
    );
    await click("orders-" + tag + " · main");
    const diff = page.locator("pre").filter({ hasText: "+ shop.ts" });
    await diff.waitFor();
    assert.match(await diff.innerText(), /- shop\.py/);
    console.log(
      "Edge repository selection, route, evidence and file comparison passed",
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
