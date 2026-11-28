const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root=path.resolve(__dirname,'../candidates/region-lighting-v2/frontend');

function dashboard(result) {
  const elements=new Map(),rectangles=[];
  function element(){
    return {hidden:false,textContent:'',children:[],width:1280,height:720,
      append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items},
      setAttribute(name,value){this[name]=value},getAttribute(name){return this[name]||null},
      removeAttribute(name){delete this[name]},getContext(){return new Proxy({canvas:this},
        {get:(o,k)=>k in o?o[k]:k==='measureText'?()=>({width:100}):k==='strokeRect'?(...args)=>rectangles.push(args):()=>{}})}};
  }
  const get=id=>{if(!elements.has(id))elements.set(id,element());return elements.get(id)};
  const sandbox={document:{getElementById:get,createElement:element},Date,console,
    AbortSignal,AbortController,setTimeout(){},clearTimeout(){},
    Image:class{set src(value){this.value=value;if(value)queueMicrotask(()=>this.onload?.())}},
    fetch:async url=>({ok:true,json:async()=>url.includes('inspection.json')?result:
      {receiver_id:'offline',decoded_frames:100,decoded_arrival_fps:30}})};
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(root,'recovery.js'),'utf8'),sandbox);
  vm.runInContext(fs.readFileSync(path.join(root,'app.js'),'utf8'),sandbox);
  return {get,rectangles,run:code=>vm.runInContext(code,sandbox)};
}
function result(){return {state:'matched',sequence:1,receiver_id:'offline',received_unix:Date.now()/1000,
  image_url:'/frames/'+'a'.repeat(64)+'.jpg',frame_sha256:'a'.repeat(64),processing_ms:60,
  crop_status:'located',detections:[],metrics:{model_calls_per_second:15.2},
  pose:{entry_xyxy:[360,25,1000,300],exit_xyxy:[320,0,1040,335]}}}

test('headline uses actual board calls, not one rendered browser sample',async()=>{
  const d=dashboard(result());d.run("source='live'");await d.run('liveTick()');
  assert.equal(d.get('aiRate').textContent,'15.2');
  assert.ok(d.rectangles.some(r=>r[0]===360&&r[1]===25&&r[2]===640&&r[3]===275));
});

test('missing board telemetry is unavailable, never substituted with browser throughput',async()=>{
  const r=result();delete r.metrics;
  const d=dashboard(r);d.run("source='live'");await d.run('liveTick()');
  assert.equal(d.get('aiRate').textContent,'—');
});

test('outside region is explicit and never a presence verdict',()=>{
  const d=dashboard(result());d.run("source='live'; renderStatus({state:'matched',sequence:10,crop_status:'outside_region',detections:[]})");
  assert.match(d.get('frame').textContent,/Outside inspection region/);
  assert.equal(d.get('detections').children[0].children[1].children[0].textContent,'Unknown');
});

test('stale metadata cannot keep a model rate or component overlay visible',async()=>{
  const r=result();r.received_unix-=2;
  const d=dashboard(r);d.run("source='live'");await d.run('liveTick()');
  assert.equal(d.get('aiRate').textContent,'—');
  assert.equal(d.get('empty').hidden,false);
});

test('region boxes are on the exact inspected canvas only',()=>{
  const app=fs.readFileSync(path.join(root,'app.js'),'utf8');
  assert.match(app,/ctx.drawImage\(image, 0, 0, 1280, 720\);\s+drawInspectionRegion\(r.pose\);/);
  assert.doesNotMatch(app,/drawInspectionRegion\(.*live/);
  assert.match(fs.readFileSync(path.join(root,'serve.py'),'utf8'),/default=8090/);
});
