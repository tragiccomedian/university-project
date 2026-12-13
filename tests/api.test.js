const { test } = require('node:test');
const assert = require('node:assert/strict');

global.window = {};
global.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
require('../static/js/api.js');
const api = window.api;

test('notes combine personal and workspace pages and respect filters', async (t) => {
  t.mock.method(api, 'request', async (url) => {
    const params = new URL(url, 'http://localhost').searchParams;
    const team = params.has('workspace_id');
    const first = params.get('offset') === '0';
    const id = team ? 2 : first ? 3 : 1;
    return { items: [{ id, updated_at: `2026-01-0${id}` }], has_next: !team && first };
  });
  const ids = async (filter) => (await api.getNotes('team', filter)).map(n => n.id);
  assert.deepEqual(await ids(null), [3, 2, 1]);
  assert.deepEqual(await ids(true), [3, 1]);
  assert.deepEqual(await ids(false), [2]);
});

test('parallel requests share one token rotation and retry', async (t) => {
  api.setAuth('old', 'refresh', { id: 'alice' });
  let rotations = 0;
  t.mock.method(global, 'fetch', async (url, options) => {
    if (url.endsWith('/auth/refresh')) {
      rotations++;
      return Response.json({ access_token: 'new', refresh_token: 'next' });
    }
    return options.headers.Authorization === 'Bearer new'
      ? Response.json('ok') : Response.json({}, { status: 401 });
  });
  assert.deepEqual(await Promise.all([api.getMe(), api.getWorkspaces()]), ['ok', 'ok']);
  assert.equal(rotations, 1);
  assert.equal(api.refreshToken, 'next');
});
