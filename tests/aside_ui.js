// Only with a fictional hub and a stub Aside CLI in its HOME.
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
  await one("#q").fill("deploy-pipeline");
  await wait("#list button.item");
  await click(".aside-search");
  await wait(".aside-hit");
  await click("#list button.item");
  await click("#reader .aside-share");
  await click(".aside-dialog .aside-allow");
  await one(".aside-dialog").waitFor({state:"detached",timeout:3500});
  await click('[data-view="agents"]');
  await click("#aside-manage");
  await click(".aside-revoke");
  await wait("#aside-shares > p");
  return "Public session, explicit search, share and revoke passed";
}
