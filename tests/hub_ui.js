// Optional browser regression on the fictional home from docs/demo/make_demo_home.py.
// Call exerciseHub(page) with a Playwright-compatible page open on that hub. The
// demo includes deploy-pipeline.md and handoffs. No permissions or changes are submitted.
async function exerciseHub(page) {
  const loc = selector => page.locator(selector);
  const click = selector => loc(selector).click({timeout:3500});
  const visible = selector => loc(selector).waitFor({state:"visible", timeout:3500});
  const assert = (ok, label) => { if (!ok) throw Error(label); };
  const routes = ["apercu","direct","activite","fils","relais","memoires","qualite","reseau","agents"];
  const close = async () => {
    await click(".before-dialog .dismiss");
    await loc(".before-dialog").waitFor({state:"detached", timeout:2000});
  };
  await visible("#before-acting");
  for (const width of [1280, 360]) {
    await page.setViewportSize({width, height:740});
    for (const view of routes) {
      if (width < 821) await loc("#view-select").selectOption(view,{timeout:2500});
      else await click(".tabs [data-view=" + view + "]");
      await visible("#view-" + view);
      await click("#before-acting");
      await visible(".before-dialog .choice-list");
      const rect = await loc(".before-dialog").boundingBox();
      assert(rect && rect.x >= 0 && rect.x + rect.width <= width, "Clipped picker on " + view);
      await close();
      await visible("#view-" + view);
    }
  }
  await loc("#view-select").selectOption("relais");
  await click(".note-check[aria-label$='acme-api']");
  const folder = await loc(".choice-search select").inputValue();
  assert(folder && (await loc(".choice-source").allTextContents()).every(s => s.startsWith("acme-api · ")),
         "Handoff should select only its own project");
  const search = loc(".choice-search input");
  await search.fill("zzzz-missing");
  assert(!await loc(".choice").count(), "Stale choices left after filtering");
  await click(".choice-list .ghost");
  assert(!await search.inputValue() && !await loc(".choice-search select").inputValue(), "Reset filters");
  await search.fill("deploy-pipeline.md");
  await click(".choice");
  await click(".check-uses input[value=modify]");
  await loc(".target-field input").fill("production");
  await click(".before-dialog .ctl-apply");
  await visible(".check-result");
  await loc(".target-field input").fill("staging");
  assert(!await loc(".check-result").count(), "Target changed while a previous result remained");
  await click(".check-uses input[value=explain]");
  assert(!await loc(".target-field input").isVisible(), "Explanation requires no target");
  await click(".before-dialog .ctl-apply");
  await visible(".check-result");
  await click(".check-summary button");
  assert(!await loc(".check-result").count(), "Old result carried over to new selection");
  await close();
  await visible("#view-relais");
  await loc("#q").fill("deploy-pipeline");
  await loc("#list button.item").first().waitFor({state:"visible",timeout:6000});
  await loc("#list button.item").first().click({timeout:6000});
  await visible("#reader .check-button");
  for (const trigger of ["#before-acting", "#reader .check-button"]) {
    await click(trigger);
    await visible(".chosen-memory");
    assert((await loc(".chosen-memory").innerText()).includes("deploy-pipeline.md"), "Wrong memory");
    await close();
  }
  return "18 route checks, project handoff, filtering, target, reset and both reader buttons passed";
}
