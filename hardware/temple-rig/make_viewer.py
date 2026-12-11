"""生成单文件交互式 3D 查看器（three.js 内联，离线可用）。"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Verta 镜腿调试架 · 3D 结构布局</title>
<style>
  html,body{margin:0;height:100%;overflow:hidden;background:#f2f0eb;
    font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;color:#1b1c1e;}
  #c{position:fixed;inset:0;width:100%;height:100%;display:block;cursor:grab;}
  #c:active{cursor:grabbing;}
  #labels{position:fixed;inset:0;pointer-events:none;}
  .lb{position:absolute;white-space:nowrap;
      background:rgba(255,255,253,.93);border:1px solid rgba(0,0,0,.10);border-radius:9px;
      padding:6px 10px 7px;box-shadow:0 2px 10px rgba(0,0,0,.07);font-size:12px;line-height:1.35;}
  .lb b{display:block;font-size:13px;letter-spacing:.2px;}
  .lb span{color:#6a6b70;font-size:11px;}
  #leads{position:fixed;inset:0;pointer-events:none;}
  #leads line{stroke:#3a3b40;stroke-width:1;opacity:.55;}
  #leads circle{fill:#1b1c1e;}
  .hud{position:fixed;left:26px;top:22px;pointer-events:none;}
  .hud h1{font-size:22px;margin:0 0 6px;font-weight:700;letter-spacing:.5px;}
  .hud p{margin:0;color:#6d6e73;font-size:12.5px;letter-spacing:.2px;}
  .hud .rule{width:74px;height:2px;background:#1b1c1e;margin:12px 0 0;}
  .panel{position:fixed;left:26px;bottom:22px;right:26px;display:flex;gap:18px;
      align-items:center;flex-wrap:wrap;background:rgba(255,255,252,.86);
      border:1px solid rgba(0,0,0,.08);border-radius:14px;padding:12px 16px;
      box-shadow:0 6px 24px rgba(0,0,0,.06);backdrop-filter:blur(8px);}
  .grp{display:flex;align-items:center;gap:8px;font-size:12px;color:#4a4b50;}
  .grp b{font-weight:600;color:#1b1c1e;}
  button{font:inherit;font-size:12px;border:1px solid rgba(0,0,0,.14);background:#fff;
      color:#2a2b2f;border-radius:8px;padding:6px 11px;cursor:pointer;transition:.15s;}
  button:hover{background:#1b1c1e;color:#fff;border-color:#1b1c1e;}
  button.on{background:#1b1c1e;color:#fff;border-color:#1b1c1e;}
  input[type=range]{width:150px;accent-color:#1b1c1e;}
  .hint{position:fixed;right:26px;top:26px;color:#8a8b90;font-size:11.5px;text-align:right;
      line-height:1.7;pointer-events:none;}
  @media (max-width:720px){
    .hud h1{font-size:17px}.hint{display:none}.panel{gap:10px;padding:10px}
    input[type=range]{width:90px}
  }
</style>
</head>
<body>
<canvas id="c"></canvas>
<div id="labels"></div>
<svg id="leads"></svg>
<div class="hud">
  <h1>镜腿三段式结构布局</h1>
  <p>Verta 调试架 v1 · 右镜腿 · 单位 mm · 附加 72g / 全重 84g</p>
  <div class="rule"></div>
</div>
<div class="hint">拖动旋转 · 滚轮缩放 · 右键拖动平移<br>点击部件可高亮</div>
<div class="panel">
  <div class="grp"><b>分解</b><input id="explode" type="range" min="0" max="100" value="0"></div>
  <div class="grp">
    <b>视图</b>
    <button data-view="iso" class="on">等轴测</button>
    <button data-view="side">侧视</button>
    <button data-view="top">俯视</button>
    <button data-view="front">前视</button>
  </div>
  <div class="grp">
    <button id="btn-ghost" class="on">光路参考</button>
    <button id="btn-label" class="on">标注</button>
    <button id="btn-spin">自动旋转</button>
  </div>
  <div class="grp" style="margin-left:auto"><b id="stat">—</b></div>
</div>
<script>__THREE__</script>
<script>
const DATA = __DATA__;
const LABELS = [
  {p:[-37.5,62,2], e:[-10,34,8],  t:'A · OLED 前舱', s:'0.96" 128×64 · 屏朝内', o:[-30,-26]},
  {p:[39.5,75,7], e:[0,40,22],   t:'B · ESP32-S3',  s:'DevKitC-1 63×25.5',      o:[10,-34]},
  {p:[136,80,4],  e:[12,40,-6],  t:'C · 5V 电池',   s:'46×18×14 · 30g 配重',    o:[36,-18]},
  {p:[82,72.6,4], e:[0,0,0],     t:'D · 龙骨 + 扎带', s:'2.6mm 打印件 · 免打孔',  o:[-16,34]},
];
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({canvas, antialias:true, alpha:false});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.outputEncoding = THREE.sRGBEncoding;

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xf2f0eb);

const camera = new THREE.PerspectiveCamera(32, innerWidth/innerHeight, 1, 5000);
camera.up.set(0,0,1);

// 灯光：影棚三点
const hemi = new THREE.HemisphereLight(0xffffff, 0xcfcbc2, 0.85); scene.add(hemi);
const key = new THREE.DirectionalLight(0xfff6e8, 1.05); key.position.set(-260, -180, 420); scene.add(key);
const fill = new THREE.DirectionalLight(0xdfe9ff, 0.42); fill.position.set(300, 260, 160); scene.add(fill);
const rim = new THREE.DirectionalLight(0xffffff, 0.35); rim.position.set(120, -320, 200); scene.add(rim);
scene.add(new THREE.AmbientLight(0xffffff, 0.18));

const root = new THREE.Group(); scene.add(root);
const parts = [];
const box = new THREE.Box3();

DATA.forEach((p, i) => {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(p.v, 3));
  g.setIndex(p.f);
  g.computeVertexNormals();
  const c = new THREE.Color(p.color[0], p.color[1], p.color[2]).convertSRGBToLinear();
  const ghost = p.alpha < 0.9;
  const mat = new THREE.MeshStandardMaterial({
    color: c, roughness: ghost ? 0.25 : 0.62, metalness: 0.12,
    transparent: ghost, opacity: p.alpha, depthWrite: !ghost, side: ghost ? THREE.DoubleSide : THREE.FrontSide
  });
  const m = new THREE.Mesh(g, mat);
  m.userData = {p, base: new THREE.Vector3(...p.explode), home: new THREE.Vector3()};
  root.add(m); parts.push(m);
  const eg = new THREE.EdgesGeometry(g, 32);
  const line = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({
    color: 0x22232a, transparent: true, opacity: ghost ? 0.12 : 0.30}));
  line.userData.ghost = ghost;
  m.add(line);
  g.computeBoundingBox(); box.union(g.boundingBox);
});
const center = box.getCenter(new THREE.Vector3());
const size = box.getSize(new THREE.Vector3());
const radius = size.length() * 0.5;

const target = center.clone();
const home = {theta: Math.PI*0.68, phi: Math.PI*0.34, dist: radius*3.35};
const cam = {...home};
let autoSpin = false, showGhost = false, showLabels = true, explode = 0;

function applyCamera(){
  const sp = Math.sin(cam.phi), cp = Math.cos(cam.phi);
  camera.position.set(
    target.x + cam.dist * sp * Math.cos(cam.theta),
    target.y + cam.dist * sp * Math.sin(cam.theta),
    target.z + cam.dist * cp);
  camera.up.set(0, 0, 1);
  if (cam.phi < 0.06) camera.up.set(0, 1, 0);
  camera.lookAt(target);
  camera.near = Math.max(1, cam.dist*0.02);
  camera.far = cam.dist*8;
  camera.updateProjectionMatrix();
}
applyCamera();

// ---- 交互 ----
let drag = null;
canvas.addEventListener('contextmenu', e => e.preventDefault());
canvas.addEventListener('pointerdown', e => {
  canvas.setPointerCapture(e.pointerId);
  drag = {x:e.clientX, y:e.clientY, x0:e.clientX, y0:e.clientY, btn:e.button, shift:e.shiftKey};
});
canvas.addEventListener('pointermove', e => {
  if(!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  drag.x = e.clientX; drag.y = e.clientY;
  if(drag.btn === 2 || drag.btn === 1 || drag.shift){
    const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0);
    const up = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 1);
    const k = cam.dist * 0.0016;
    target.addScaledVector(right, -dx*k).addScaledVector(up, dy*k);
  } else {
    cam.theta -= dx * 0.008;
    cam.phi = Math.max(0.12, Math.min(Math.PI-0.12, cam.phi - dy*0.008));
  }
  applyCamera();
});
const raycaster = new THREE.Raycaster();
canvas.addEventListener('pointerup', e => {
  if (drag && drag.btn === 0 && Math.hypot(e.clientX-drag.x0, e.clientY-drag.y0) < 5) {
    const v = new THREE.Vector2((e.clientX/innerWidth)*2-1, -(e.clientY/innerHeight)*2+1);
    raycaster.setFromCamera(v, camera);
    const hits = raycaster.intersectObjects(parts.filter(p => p.visible), false);
    parts.forEach(p => { if (p.material.emissive) p.material.emissive.setHex(0x000000); });
    if (hits.length) {
      const o = hits[0].object;
      o.material.emissive = new THREE.Color(0x2f6bff);
      o.material.emissiveIntensity = 0.45;
      stat.textContent = o.userData.p.name;
    }
  }
  drag = null;
});
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  cam.dist = Math.max(radius*0.9, Math.min(radius*7, cam.dist * Math.exp(e.deltaY*0.0012)));
  applyCamera();
}, {passive:false});
// 双指缩放
let pinch = null;
canvas.addEventListener('touchmove', e => {
  if(e.touches.length === 2){
    const d = Math.hypot(e.touches[0].clientX-e.touches[1].clientX,
                         e.touches[0].clientY-e.touches[1].clientY);
    if(pinch) { cam.dist = Math.max(radius*0.9, Math.min(radius*7, cam.dist * pinch/d)); applyCamera(); }
    pinch = d;
  }
}, {passive:true});
canvas.addEventListener('touchend', () => pinch = null);

// ---- UI ----
const slider = document.getElementById('explode');
slider.addEventListener('input', () => {
  explode = slider.value / 100;
  parts.forEach(m => {
    m.position.copy(m.userData.base).multiplyScalar(explode);
  });
});
document.querySelectorAll('[data-view]').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('[data-view]').forEach(x => x.classList.remove('on'));
  b.classList.add('on');
  const v = b.dataset.view;
  const T = {
    iso:   {theta: Math.PI*0.68, phi: Math.PI*0.34},
    side:  {theta: Math.PI*0.5,  phi: Math.PI*0.5},
    top:   {theta: Math.PI,      phi: 0.02},
    front: {theta: Math.PI*1.0,  phi: Math.PI*0.5},
  }[v];
  cam.theta = T.theta; cam.phi = T.phi; cam.dist = radius*3.35;
  target.copy(center); applyCamera();
}));
document.getElementById('btn-ghost').addEventListener('click', e => {
  showGhost = !showGhost; e.currentTarget.classList.toggle('on', showGhost);
  document.getElementById('btn-ghost').classList.toggle('on', showGhost);
  parts.forEach(m => { if(m.userData.p.alpha < 0.9) m.visible = showGhost; });
});
document.getElementById('btn-label').addEventListener('click', e => {
  showLabels = !showLabels; e.currentTarget.classList.toggle('on', showLabels);
  document.getElementById('labels').style.display = showLabels ? '' : 'none';
});
document.getElementById('btn-spin').addEventListener('click', e => {
  autoSpin = !autoSpin; e.currentTarget.classList.toggle('on', autoSpin);
});

// ---- 标签投影 + 避让 + 引线 ----
const SVGNS = 'http://www.w3.org/2000/svg';
const svg = document.getElementById('leads');
const labelEls = LABELS.map(L => {
  const d = document.createElement('div');
  d.className = 'lb';
  d.innerHTML = '<b>' + L.t + '</b><span>' + L.s + '</span>';
  document.getElementById('labels').appendChild(d);
  const line = document.createElementNS(SVGNS, 'line');
  const dot = document.createElementNS(SVGNS, 'circle');
  dot.setAttribute('r', '3.2');
  svg.appendChild(line); svg.appendChild(dot);
  return {el:d, line, dot};
});
const tmp = new THREE.Vector3();
function updateLabels(){
  if(!showLabels) return;
  const sc = new THREE.Vector3(center.x, center.y, center.z).project(camera);
  const cx = (sc.x*0.5+0.5)*innerWidth, cy = (-sc.y*0.5+0.5)*innerHeight;
  const boxes = [];
  LABELS.forEach((L, i) => {
    tmp.set(L.p[0] + L.e[0]*explode, L.p[1] + L.e[1]*explode,
            L.p[2] + L.e[2]*explode).project(camera);
    const ax = (tmp.x*0.5+0.5)*innerWidth, ay = (-tmp.y*0.5+0.5)*innerHeight;
    const el = labelEls[i].el;
    const w = el.offsetWidth || 150, h = el.offsetHeight || 46;
    let dx = ax - cx, dy = ay - cy;
    const len = Math.hypot(dx, dy) || 1;
    dx /= len; dy /= len;
    const px = ax + dx*95 - w/2, py = ay + dy*80 - h/2;
    boxes.push({i, ax, ay, x: px, y: py, w, h, dx, dy,
                vis: tmp.z < 1 && ax > -120 && ax < innerWidth+120});
  });
  for(let pass=0; pass<5; pass++){
    for(let a=0; a<boxes.length; a++){
      for(let b=a+1; b<boxes.length; b++){
        const A = boxes[a], B = boxes[b];
        if(!A.vis || !B.vis) continue;
        const ox = Math.min(A.x+A.w, B.x+B.w) - Math.max(A.x, B.x);
        const oy = Math.min(A.y+A.h, B.y+B.h) - Math.max(A.y, B.y);
        if(ox > 2 && oy > 2){
          const push = Math.min(ox, oy) * 0.5 + 6;
          if(B.dy >= 0) B.y += push; else B.y -= push;
          if(B.dx > 0.4) B.x += push*0.4; else if(B.dx < -0.4) B.x -= push*0.4;
        }
      }
    }
  }
  boxes.forEach(b => {
    const el = labelEls[b.i].el, line = labelEls[b.i].line, dot = labelEls[b.i].dot;
    if(!b.vis){ el.style.display='none'; line.style.display='none'; dot.style.display='none'; return; }
    el.style.display=''; line.style.display=''; dot.style.display='';
    b.x = Math.max(8, Math.min(innerWidth - b.w - 8, b.x));
    b.y = Math.max(8, Math.min(innerHeight - b.h - 84, b.y));
    el.style.left = b.x + 'px'; el.style.top = b.y + 'px';
    const lx = Math.max(b.x, Math.min(b.x + b.w, b.ax));
    const ly = Math.max(b.y, Math.min(b.y + b.h, b.ay));
    line.setAttribute('x1', lx); line.setAttribute('y1', ly);
    line.setAttribute('x2', b.ax); line.setAttribute('y2', b.ay);
    dot.setAttribute('cx', b.ax); dot.setAttribute('cy', b.ay);
  });
}

// ---- 统计 ----
parts.forEach(m => { if(m.userData.p.alpha < 0.9) m.visible = false; });
document.getElementById('btn-ghost').classList.remove('on');
const stat = document.getElementById('stat');
let tris = 0; DATA.forEach(p => tris += p.f.length/3);
stat.textContent = DATA.length + ' 件 · ' + (tris/1000).toFixed(1) + 'k 三角面 · 210mm';

// ---- 循环 ----
function tick(){
  requestAnimationFrame(tick);
  if(autoSpin){ cam.theta += 0.0035; applyCamera(); }
  root.updateMatrixWorld();
  updateLabels();
  renderer.render(scene, camera);
}
addEventListener('resize', () => {
  renderer.setSize(innerWidth, innerHeight);
  camera.aspect = innerWidth/innerHeight; camera.updateProjectionMatrix();
});
tick();
</script>
</body>
</html>
"""


def main():
    with open(os.path.join(OUT, "scene.json")) as fh:
        data = fh.read()
    with open(os.path.join(HERE, "vendor", "three.min.js")) as fh:
        three = fh.read()
    html = TEMPLATE.replace("__THREE__", three).replace("__DATA__", data)
    path = os.path.join(OUT, "viewer.html")
    with open(path, "w") as fh:
        fh.write(html)
    print("viewer:", os.path.relpath(path, HERE), f"{os.path.getsize(path)/1e6:.2f} MB")


if __name__ == "__main__":
    main()
