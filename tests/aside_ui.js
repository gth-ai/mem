// Only with a fictional hub and a stub Aside CLI in its HOME. The deploy-pipeline
// fixture must have a plain HTTPS source and a body matching the stub tab.
async function exerciseAside(page) {
  const one = selector => page.locator(selector).first();
  const wait = selector => one(selector).waitFor({state:"visible",timeout:5500});
  const click = async selector => {
    await wait(selector);
    await one(selector).click({moveBeforeClick:false, delay:0, waitAfter:false});
  };
  await page.setViewportSize({width:1200, height:800});
  await click('[data-view="direct"]');
  await click("#aside-load");
  await wait("#aside-sessions .aside-row");
  if (await page.locator("#aside-sessions .aside-row").count() !== 1) throw Error("private session");
  await click(".aside-resume");
  await one(".aside-dialog textarea").fill("Check the fictional documentation");
  await click(".aside-preview");
  await wait(".aside-confirm");
  if (!(await one(".aside-dialog strong").innerText()).includes("demo123")) throw Error("wrong target");
  await click(".aside-confirm");
  await page.getByText("Commande reçue par Aside.").waitFor({state:"visible",timeout:5000});
  await click(".aside-dialog .dismiss");
  await one("#q").fill("deploy-pipeline");
  await wait("#list button.item");
  await click(".aside-search");
  await wait(".aside-hit");
  await click("#list button.item");
  {
    await click("#reader .aside-web");
    await click(".aside-compare");
    await wait(".aside-dialog details");
    if (!(await one(".aside-dialog [aria-live]").innerText()).includes("Extrait retrouvé")) throw Error("missing proof");
    await click(".aside-dialog .dismiss");
  }
  await click("#reader .aside-share");
  await click(".aside-dialog .aside-allow");
  await one(".aside-dialog").waitFor({state:"detached",timeout:3500});
  await click('[data-view="agents"]');
  await click("#aside-probe");
  await wait("#aside-status p");
  if (!(await one("#aside-status").innerText()).includes("lecture MCP")) throw Error("MCP probe failed");
  await click("#aside-manage");
  await click(".aside-revoke");
  await wait("#aside-shares > p");
  return "Public session, explicit search, share and revoke passed";
}
