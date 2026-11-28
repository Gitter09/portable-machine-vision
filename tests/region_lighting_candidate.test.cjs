const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '../candidates/region-lighting-v1');
const view = require(path.join(root, 'candidate_view.js'));

test('fresh exact-frame results only; stale/future/unmatched fail closed', () => {
  const r = {state:'matched', received_unix:10};
  assert.equal(view.fresh(r, 10200), true);
  assert.equal(view.fresh(r, 10600), false);
  assert.equal(view.fresh(r, 9800), false);
  assert.equal(view.fresh({...r,state:'unmatched'},10200), false);
});

test('browser rate counts rendered updates, not model throughput', () => {
  assert.equal(view.rate([1000,1100,1200],1200), 10);
  assert.equal(view.rate([1000],7000), 0);
  assert.equal(view.rate([],7000), 0);
});

test('explicit independent rate labels and absent board telemetry', () => {
  const label = view.metricText({decoded_arrival_fps:30,metadata_results_per_second:18,
    board_metrics:{model_calls_per_second:11}},5.8);
  assert.match(label,/Camera: 30.0 FPS/);
  assert.match(label,/Board model calls: 11.0/);
  assert.match(label,/Receiver results: 18.0/);
  assert.match(label,/Browser updates: 5.8/);
  assert.match(view.metricText({},0),/Board model calls: unavailable/);
});

test('summit candidate uses board rate and removes150ms success delay, not live files', () => {
  const app=fs.readFileSync(path.join(root,'frontend/app.js'),'utf8');
  const live=fs.readFileSync(path.resolve(__dirname,'../frontend/app.js'),'utf8');
  assert.match(app,/r\.metrics\.model_calls_per_second\.toFixed/);
  assert.match(app,/failures \? recovery.retryDelay\(failures\) : 25/);
  assert.doesNotMatch(live,/r\.metrics\.model_calls_per_second\.toFixed/);
});

test('candidate viewer has independent stale watchdog, clears during hung requests', async () => {
  const elements=Object.fromEntries(['canvas','status','info','metrics'].map(id=>[id,{textContent:''}]));
  let clears=0, watchdog, timeout;
  elements.canvas.getContext=()=>({clearRect(){clears++;}});
  elements.canvas.width=1280;elements.canvas.height=720;
  let now=10000;
  class FakeDate extends Date {static now(){return now;}}
  const context={document:{getElementById:id=>elements[id]}, Date:FakeDate, AbortSignal:{timeout(){}},
    setInterval(fn){watchdog=fn;},setTimeout(fn){timeout=fn;},clearTimeout(){},
    fetch:async()=>({ok:true,json:async()=>({state:'matched',received_unix:10,sequence:1,image_url:'/image'})}),
    Image:class {set src(value){ /* Image download intentionally never completes. */ }}};
  vm.runInNewContext(fs.readFileSync(path.join(root,'candidate_view.js'),'utf8'),context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(typeof watchdog,'function');
  now=10600;watchdog();
  assert.ok(clears>0);
  assert.match(elements.status.textContent,/Stale/);
});
