import AxeBuilder from '@axe-core/playwright';
import { DAY_SEEN_KEY, expect, panel, test } from './fixtures';

test('the first look of a day opens the plan of the day, the next one the tree', async ({
  browser,
  orbit,
}) => {
  const page = await browser.newPage();
  await page.goto(orbit.url);
  await expect(page).toHaveURL(/screen=day/);
  await expect(page.getByRole('heading', { name: /^План на / })).toBeVisible();
  await expect(page.getByRole('region', { name: 'С чего начать' })).toContainText(
    'LAG/LEAD for retention',
  );
  await expect(page.getByRole('region', { name: 'Горит' })).toContainText('Window functions');
  expect(await page.evaluate((key) => localStorage.getItem(key), DAY_SEEN_KEY)).toMatch(
    /^"\d{4}-\d{2}-\d{2}"$/,
  );

  await page.goto(orbit.url);
  await expect(page.getByRole('treegrid')).toBeVisible();
  await expect(page).not.toHaveURL(/screen=day/);
  await page.close();
});

test('a link to a row is opened as asked, not replaced by the day', async ({ browser, orbit }) => {
  const page = await browser.newPage();
  await page.goto(`${orbit.url}/?screen=timeline`);
  await expect(page).toHaveURL(/screen=timeline/);
  await page.close();
});

test('the day opens by its tab and by D, a row of it opens the panel', async ({ page, orbit }) => {
  await page.getByRole('link', { name: 'День' }).click();
  const start = page.getByRole('region', { name: 'С чего начать' });
  await start.getByRole('button', { name: 'LAG/LEAD for retention' }).click();
  await expect(panel(page)).toContainText('LAG/LEAD for retention');
  await page.keyboard.press('Escape');

  await expect(page.getByRole('region', { name: 'Ждет тебя' })).toContainText(
    'Book a mock interview slot',
  );
  await expect(page.getByRole('region', { name: 'Можно поручить Claude' })).toContainText(
    'Gaps and islands',
  );
  await page.locator('body').press('d');
  await expect(page).not.toHaveURL(/screen=day/);
  await page.locator('body').press('d');
  await expect(page).toHaveURL(/screen=day/);

  const call = orbit.cli(
    'task',
    'add',
    'coffee-dashboard',
    'Call the bakery',
    '--status',
    'planned',
  );
  orbit.cli('set', 'task', String(call.id), '--assignee', 'owner');
  await expect(page.getByRole('region', { name: 'Ждет тебя' })).toContainText('Call the bakery');

  const axe = await new AxeBuilder({ page }).analyze();
  expect(axe.violations).toEqual([]);
});
