const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const { chromium } = require('playwright-core');

const chrome = process.env.CHROME_BIN;
const dist = require('node:path').resolve(__dirname, '../webapp/dist');
const initData = 'user=%7B%22id%22%3A7%7D&auth_date=123&hash=synthetic';
const teams = [
  { chat_id: -1001, title: 'Alpha', member_count: 1 },
  { chat_id: -1002, title: 'Beta', member_count: 1 },
];
const firstDay = '2026-12-23';
const slot = { start: '08:00', end: '10:00' };

async function main() {
  const browser = await chromium.launch(chrome ? { executablePath: chrome } : { channel: 'chrome' });
  const errors = [];
  try {
    async function create(handler, telegram = true) {
      const context = await browser.newContext({
        viewport: { width: 320, height: 720 },
        isMobile: true,
        hasTouch: true,
      });
      if (telegram) await context.addInitScript((data) => {
        window.Telegram = { WebApp: {
          initData: data, initDataUnsafe: { user: { language_code: 'en' } },
          ready() {}, expand() {}, onEvent() {}, offEvent() {},
        } };
        window.confirm = () => true;
      }, initData);
      const page = await context.newPage();
      page.setDefaultTimeout(4500);
      page.on('pageerror', (error) => errors.push(error.message));
      await context.route('**/*', async (route) => {
        const path = new URL(route.request().url()).pathname;
        if (path.startsWith('/api/')) {
          assert.equal(route.request().headers().authorization, 'tma ' + initData);
          return handler(route, path);
        }
        if (path === '/' || path.startsWith('/assets/')) {
          const contentType = path.endsWith('.css') ? 'text/css'
            : path.endsWith('.js') ? 'text/javascript' : 'text/html';
          return route.fulfill({
            contentType, body: await fs.readFile(dist + (path === '/' ? '/index.html' : path)),
          });
        }
        return route.fulfill({ body: '' });
      });
      return page;
    }
    const show = (page, text) => page.getByText(text, { exact: true }).waitFor();
    const me = (route) => route.fulfill({ json: { id: 7, name: 'Tester' } });
    const data = (id, slots = [], marked = false) => ({
      team: teams.find((team) => team.chat_id === id),
      members: [{ user_id: 7, name: id === -1001 ? 'Alpha tester' : 'Beta tester' }],
      days: marked ? { [firstDay]: { 7: [{ start: '09:00', end: '12:00' }] } } : {},
      common: {},
      custom_slots: slots,
      window: { start: firstDay, end: '2027-01-21' },
    });
    let missingCalls = 0;
    const missing = await create(() => { missingCalls += 1; }, false);
    await missing.goto('https://meetme.test/');
    await show(missing, 'Откройте приложение через Telegram.');
    assert.equal(missingCalls, 0);
    assert.equal(await missing.locator('.empty-panel').count(), 0);
    console.log('PASS absent Telegram shows a localized error and makes no API call');

    let joinCalls = 0;
    let betaReads = 0;
    let releaseBeta;
    let receiveBeta;
    const betaPending = new Promise((resolve) => { receiveBeta = resolve; });
    const betaHeld = new Promise((resolve) => { releaseBeta = resolve; });
    let slots = [];
    let marked = false;
    let toggles = 0;
    const active = await create(async (route, path) => {
      const method = route.request().method();
      if (path === '/api/me') return me(route);
      if (path === '/api/join') {
        joinCalls += 1;
        assert.deepEqual(route.request().postDataJSON(), { invite_token: 'fake-invite' });
        return route.fulfill({ json: { team_id: -1002 } });
      }
      if (path === '/api/teams') return route.fulfill({ json: teams });
      if (path === '/api/teams/-1002/calendar') {
        betaReads += 1;
        if (betaReads === 1) {
          receiveBeta();
          await betaHeld;
        }
        return route.fulfill({ json: data(-1002) }).catch(() => {});
      }
      if (path === '/api/teams/-1001/calendar') return route.fulfill({ json: data(-1001, slots, marked) });
      if (path === '/api/teams/-1001/custom-slots' && method === 'POST') {
        assert.deepEqual(route.request().postDataJSON(), slot);
        slots = [slot];
        return route.fulfill({ json: { created: true } });
      }
      if (path === '/api/teams/-1001/custom-slots' && method === 'DELETE') {
        const query = new URL(route.request().url()).searchParams;
        assert.equal(query.get('start'), slot.start);
        assert.equal(query.get('end'), slot.end);
        slots = [];
        return route.fulfill({ json: { removed: true } });
      }
      if (path === '/api/teams/-1001/calendar/' + firstDay + '/availability') {
        const operation = route.request().postDataJSON();
        if (operation.start === slot.start) return route.fulfill({ status: 502, body: '<html>gateway</html>' });
        toggles += 1;
        marked = operation.available;
        return route.fulfill({ json: { available: marked } });
      }
      if (path === '/api/teams/-1001/membership') {
        assert.equal(method, 'DELETE');
        return route.fulfill({ json: { left: true } });
      }
      throw new Error('Unexpected mocked route: ' + method + ' ' + path);
    });
    await active.goto('https://meetme.test/?invite=fake-invite&from=group#section');
    await betaPending;
    assert.equal(await active.locator('select').inputValue(), '-1002');
    assert.equal(active.url(), 'https://meetme.test/?from=group#section');
    assert.equal(joinCalls, 1);
    await active.locator('select').selectOption('-1001');
    await show(active, 'Alpha tester');
    releaseBeta();
    assert.equal(await active.getByText('Beta tester', { exact: true }).count(), 0);
    assert.equal(await active.evaluate(() => document.documentElement.scrollWidth), 320);
    const form = await active.locator('.time-inputs').boundingBox();
    const addButton = await active.getByRole('button', { name: 'Add', exact: true }).boundingBox();
    assert.ok(addButton.x + addButton.width <= form.x + form.width + 0.1);
    console.log('PASS invite selects intended group once, preserves query and hash, stale group response excluded, 320px layout fits');

    const defaultSlot = active.getByRole('button', { name: '09:00–12:00' });
    await defaultSlot.evaluate(button => { button.click(); button.click(); });
    await active.locator('.slot-selected').first().waitFor();
    assert.equal(toggles, 1);
    await active.locator('input[name=start]').fill(slot.start);
    await active.locator('input[name=end]').fill(slot.end);
    await active.getByRole('button', { name: 'Add', exact: true }).click();
    await show(active, 'Request failed. (502)');
    await active.getByRole('button', { name: 'Remove 08:00–10:00' }).click();
    await active.getByRole('button', { name: 'Remove 08:00–10:00' }).waitFor({ state: 'detached' });
    await active.getByRole('button', { name: 'Common time', exact: true }).click();
    await show(active, 'There is no shared availability yet.');
    await active.getByRole('button', { name: 'Members', exact: true }).click();
    await active.getByRole('button', { name: 'Leave group' }).click();
    await active.locator('.people-list').getByText('Beta tester').waitFor();
    assert.equal(await active.locator('select').inputValue(), '-1002');
    console.log('PASS serialized toggle, partial custom-slot mutation refreshed after HTML 502, removal, empty common time and leave');

    let profileRequests = 0;
    let calendarRequests = 0;
    const retry = await create(async (route, path) => {
      if (path === '/api/me') {
        profileRequests += 1;
        if (profileRequests === 1) return route.fulfill({ body: '<html>gateway</html>' });
        return me(route);
      }
      if (path === '/api/join') return route.fulfill({ status: 404, json: { detail: 'This group invitation is invalid.' } });
      if (path === '/api/teams') return route.fulfill({ json: [teams[0]] });
      if (path.endsWith('/calendar')) {
        calendarRequests += 1;
        if (calendarRequests === 1) return route.abort('failed');
        return route.fulfill({ json: data(-1001) });
      }
    });
    await retry.goto('https://meetme.test/?invite=old');
    await show(retry, 'The server returned an invalid response.');
    await retry.getByRole('button', { name: 'Retry' }).click();
    await show(retry, 'This group invitation is invalid.');
    assert.equal(retry.url(), 'https://meetme.test/');
    await show(retry, 'Could not reach the server. Check your connection.');
    await retry.getByRole('button', { name: 'Retry' }).click();
    await show(retry, 'Alpha tester');
    await retry.getByRole('button', { name: 'Language' }).click();
    await show(retry, 'Ссылка-приглашение недействительна или отозвана.');
    console.log('PASS invalid HTML response, invalid invite, network failure, retries and language switching');

    const empty = await create((route, path) => path === '/api/me' ? me(route) : route.fulfill({ json: [] }));
    await empty.goto('https://meetme.test/');
    await show(empty, 'No groups yet. Open the app using an invitation link from a group.');
    assert.deepEqual(errors, []);
    console.log('PASS empty team list and no runtime exceptions');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
