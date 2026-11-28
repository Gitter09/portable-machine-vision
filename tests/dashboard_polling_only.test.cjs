// Run every existing dashboard contract against the isolated production snapshot.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const root = 'candidates/dashboard-polling-only/frontend/';
const contracts = fs.readFileSync('tests/dashboard.test.cjs', 'utf8')
  .replaceAll('frontend/', root);
new Function('require', contracts + `
 test('successful live ticks await completion before scheduling a zero-delay successor', async () => {
   const timers = [];
   const {run} = app({setTimeout: (fn, delay) => timers.push({fn, delay})});
   timers.length = 0;
   run("source='live';globalThis.releaseTick=null;liveTick=()=>new Promise(resolve=>{releaseTick=resolve})");
   const pending = run('tick()');
   assert.equal(timers.length, 0);
   run('failures=0;releaseTick()');
   await pending;
   assert.equal(timers.length, 1);
   assert.equal(timers[0].delay, 0);
   assert.equal(timers[0].fn.name, 'tick');
 });
`)(require);

test('only successful reads lose their delay; all failure backoffs remain identical', () => {
  const candidate = {};
  const production = {};
  vm.runInNewContext(fs.readFileSync(root + 'recovery.js', 'utf8'), candidate);
  vm.runInNewContext(fs.readFileSync('frontend/recovery.js', 'utf8'), production);
  assert.equal(candidate.VisionRecovery.retryDelay(0), 0);
  assert.equal(production.VisionRecovery.retryDelay(0), 0);
  for (let failures = 1; failures <= 100; failures++) {
    assert.equal(candidate.VisionRecovery.retryDelay(failures), production.VisionRecovery.retryDelay(failures));
  }
});

test('candidate is production frontend with only the declared polling and isolation changes', () => {
  for (const name of ['app.js', 'index.html', 'menu.js', 'style.css']) {
    assert.equal(fs.readFileSync(root + name, 'utf8'), fs.readFileSync('frontend/' + name, 'utf8'));
  }
  assert.equal(fs.readFileSync(root + 'recovery.js', 'utf8'), fs.readFileSync('frontend/recovery.js', 'utf8'));
  assert.equal(fs.readFileSync(root + 'serve.py', 'utf8')
    .replace('default=8093', 'default=8088')
    .replace("default=ROOT.parents[2]/'local/runs'", "default=ROOT.parent/'local/runs'"),
    fs.readFileSync('frontend/serve.py', 'utf8'));
});
