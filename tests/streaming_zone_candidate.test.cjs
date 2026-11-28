const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '../candidates/region-lighting-v3/frontend');

function dashboard(result) {
  const elements = new Map(), timers = [], requests = [];
  function element() {
    return {hidden: false, textContent: '', children: [], width: 1280, height: 720,
      append(...items) {this.children.push(...items)}, replaceChildren(...items) {this.children = items},
      setAttribute(name, value) {this[name] = value}, getAttribute(name) {return this[name] || null},
      removeAttribute(name) {delete this[name]}, getContext() {return new Proxy({canvas: this},
        {get: (o, k) => k in o ? o[k] : k === 'measureText' ? () => ({width: 100}) : () => {}})}};
  }
  const get = id => {if (!elements.has(id)) elements.set(id, element()); return elements.get(id)};
  const sandbox = {document: {getElementById: get, createElement: element}, Date, console,
    AbortSignal, AbortController, setTimeout(fn, delay) {timers.push({fn, delay})}, clearTimeout() {},
    Image: class {set src(_) {throw Error('per-frame JPEG downloads must not be used')}},
    fetch: async url => {requests.push(url); return {ok: true, json: async () => url.includes('inspection.json') ? result :
      {receiver_id: 'offline', decoded_frames: 100, decoded_arrival_fps: 30}}}};
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(root, 'recovery.js'), 'utf8'), sandbox);
  vm.runInContext(fs.readFileSync(path.join(root, 'app.js'), 'utf8'), sandbox);
  return {get, timers, requests, run: code => vm.runInContext(code, sandbox)};
}
function result() {return {state: 'matched', sequence: 1, receiver_id: 'offline', received_unix: Date.now()/1000,
  image_url: '/frames/'+'a'.repeat(64)+'.jpg', frame_sha256: 'a'.repeat(64), processing_ms: 60,
  crop_status: 'located', detections: [], metrics: {model_calls_per_second: 15.2}}}

test('main inspection uses persistent streaming, no sequential JPEG downloads', async () => {
  const d = dashboard(result()); d.run("source='live'"); await d.run('liveTick()');
  assert.match(d.get('inspectionStream').src, /\/bridge\/inspection.mjpg\?receiver_id=offline/);
  assert.equal(d.get('inspectionStream').hidden, false);
  assert.equal(d.get('scene').hidden, true);
  assert.equal(d.get('aiRate').textContent, '15.2');
  assert.ok(!d.requests.some(url => url.includes('/frames/')));
  const stream = d.get('inspectionStream').src;
  await d.run('liveTick()');
  assert.equal(d.get('inspectionStream').src, stream);
});

test('successful reads have zero fixed guard, only one awaited read per tick', async () => {
  const d = dashboard(result()); d.run("source='live'"); d.timers.length = 0;
  await d.run('tick()');
  assert.equal(d.timers.at(-1).delay, 0);
  assert.equal(d.requests.filter(url => url.includes('inspection.json')).length, 1);
});

test('failed reads retain bounded backoff and hide stream', async () => {
  const d = dashboard(result()); d.run("source='live'; fetch=async()=>{throw Error('offline')}");
  await d.run('tick()');
  assert.ok(d.timers.at(-1).delay >= 150);
  assert.equal(d.get('inspectionStream').hidden, true);
  assert.equal(d.get('aiRate').textContent, '—');
});

test('stale metadata removes the stream, not just the boxes', async () => {
  const r = result(), d = dashboard(r); d.run("source='live'"); await d.run('liveTick()');
  r.received_unix -= 2;
  await d.run('liveTick()');
  assert.equal(d.get('inspectionStream').hidden, true);
  assert.equal(d.get('inspectionStream').getAttribute('src'), null);
  assert.equal(d.get('empty').hidden, false);
});

test('receiver change tears down the previous stream', async () => {
  const r = result(), d = dashboard(r); d.run("source='live'"); await d.run('liveTick()');
  r.receiver_id = 'new'; r.sequence++;
  await d.run('liveTick()');
  assert.match(d.get('inspectionStream').src, /receiver_id=new$/);
});

test('stream error clears findings and retries without a reconnect storm', async () => {
  const d = dashboard(result()); d.run("source='live'"); await d.run('liveTick()');
  d.get('inspectionStream').onerror();
  assert.equal(d.get('inspectionStream').hidden, true);
  assert.equal(d.get('empty').hidden, false);
  await d.run('liveTick()');
  assert.equal(d.get('inspectionStream').getAttribute('src'), null);
});

test('switching to simulation releases stream and restores canvas', async () => {
  const d = dashboard(result()); d.run("source='live'"); await d.run('liveTick()');
  d.get('source').onchange({target: {value: 'mock'}});
  assert.equal(d.get('inspectionStream').getAttribute('src'), null);
  assert.equal(d.get('scene').hidden, false);
});

test('zone states never become presence verdicts', () => {
  const d = dashboard(result());
  d.run("source='live'; renderStatus({state:'matched',sequence:10,crop_status:'outside_region',detections:[]})");
  assert.match(d.get('frame').textContent, /Outside inspection region/);
  assert.equal(d.get('detections').children[0].children[1].children[0].textContent, 'Unknown');
});
