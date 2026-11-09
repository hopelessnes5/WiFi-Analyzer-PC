const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'web', 'app.js'), 'utf8');
const start = source.indexOf("const GITHUB_PAGES_ORIGIN='https://hopelessnes5.github.io';");
const end = source.indexOf('\nconst PAGES =', start);
assert.notEqual(start, -1, 'GitHub Pages detection block exists');
assert.notEqual(end, -1, 'GitHub Pages detection block has a clear boundary');
const detectionBlock = source.slice(start, end);

function evaluateLocation(origin, pathname) {
  const context = { location: { origin, pathname } };
  return vm.runInNewContext(`${detectionBlock}\n({isGitHubPages, API_BASE, apiUrl})`, context);
}

test('Pages project root uses loopback API', () => {
  const result = evaluateLocation('https://hopelessnes5.github.io', '/WiFi-Analyzer-PC/');
  assert.equal(result.isGitHubPages, true);
  assert.equal(result.API_BASE, 'http://127.0.0.1:8765');
  assert.equal(result.apiUrl('/api/snapshot'), 'http://127.0.0.1:8765/api/snapshot');
});

test('Pages explicit index.html uses loopback API', () => {
  const result = evaluateLocation('https://hopelessnes5.github.io', '/WiFi-Analyzer-PC/index.html');
  assert.equal(result.isGitHubPages, true);
  assert.equal(result.apiUrl('/api/device-db/import'), 'http://127.0.0.1:8765/api/device-db/import');
});

test('other origins and paths retain same-origin API behavior', () => {
  for (const [origin, pathname] of [
    ['http://127.0.0.1:8765', '/'],
    ['https://hopelessnes5.github.io', '/'],
    ['https://hopelessnes5.github.io', '/WiFi-Analyzer-PC'],
    ['https://hopelessnes5.github.io', '/WiFi-Analyzer-PC/other.html'],
    ['https://example.com', '/WiFi-Analyzer-PC/'],
  ]) {
    const result = evaluateLocation(origin, pathname);
    assert.equal(result.isGitHubPages, false, `${origin}${pathname}`);
    assert.equal(result.API_BASE, '');
    assert.equal(result.apiUrl('/api/snapshot'), '/api/snapshot');
  }
});
