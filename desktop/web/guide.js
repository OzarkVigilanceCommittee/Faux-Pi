import * as T from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { RoomEnvironment } from './vendor/RoomEnvironment.js';
import { board, stlink, jumper, headerStrip, meter, probe, dryer, pinPos, J25, WIRE } from './model.js';

const $ = id => document.getElementById(id), V = (x, y, z) => new T.Vector3(x, y, z);
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const canvas = $('c'); let r, no3d = false;
try { r = new T.WebGLRenderer({ canvas, antialias: true, alpha: true }); }
catch (e) {                                                                  // no working graphics (a virtual machine, a broken driver): the written steps still have to work
  console.error(e); no3d = true; r = { setPixelRatio() {}, setSize() {}, render() {}, shadowMap: {}, info: { render: {} } };
  const n = document.createElement('p'); n.id = 'flat'; n.textContent = 'This computer can’t show the 3D picture. The written steps still work.'; document.body.append(n); $('tags').style.display = $('lead').style.display = 'none';
}
r.setPixelRatio(Math.min(devicePixelRatio, 2)); r.shadowMap.enabled = true; r.shadowMap.type = T.PCFShadowMap; r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = .86;
const scene = new T.Scene(), cam = new T.PerspectiveCamera(36, 1, 1, 6000), ctl = new OrbitControls(cam, canvas);
if (!no3d) scene.environment = new T.PMREMGenerator(r).fromScene(new RoomEnvironment(), .04).texture; scene.environmentIntensity = .42;
const sun = new T.DirectionalLight(0xfff1dc, 2.6); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -.0004; sun.shadow.normalBias = .5; scene.add(sun, sun.target);
ctl.enableDamping = !calm; ctl.dampingFactor = .12; ctl.minDistance = 35; ctl.maxDistance = 1500; ctl.maxPolarAngle = 1.5;

// ---- the parts
const dry = dryer(), bd = board(), st = stlink(), strip = headerStrip(), mt = meter();
{ const t = strip.children.slice(), k = new T.Group(); k.add(...t); t.forEach(o => o.position.z += 15.8); k.position.z = -15.8; k.rotation.x = .13; strip.add(k); }
dry.position.y = 22; scene.add(dry, bd, strip, st, mt);
const own = new Map(); dry.traverse(o => { if (o.material) { if (!own.has(o.material)) own.set(o.material, o.material.clone()); o.material = own.get(o.material); } });
const ST = V(-24, -5, 78); st.position.copy(ST);
const pin = n => pinPos(n).add(ST), hole = n => { const p = J25.find(p => p.n === n); return V(p.x, 0, p.z); };
const LINKS = [['GND', 6, 'black', 30, 2], ['SWCLK', 2, 'green', 40, -12], ['SWDIO', 4, 'white', 48, -4], ['3.3V', 8, 'red', 57, 13]];
const HOLES = { GND: 'GND', SWCLK: 'CLK', SWDIO: 'DIO', '3.3V': 'VCC' };
const W = window.chrome?.webview, PC = !!W;                                          // the Windows app shows this page in its window too
const pc = t => PC ? t.replace(/<p>[^<]*macOS[^<]*<\/p>/g, '').replace(/\bMac\b/g, 'PC') : t;
const host = m => PC ? W.postMessage({ guide: m }) : window.webkit?.messageHandlers?.guide?.postMessage(m);
let solder = false;                                                          // how the wires meet J25: jumpers on a pin strip, or soldered in
const sets = [false, true].map(sd => LINKS.map(([n, p, c, lift, side]) => { const w = jumper(pin(p), hole(HOLES[n]), WIRE[c], lift, side, sd); scene.add(w); return w; }));
mt.position.set(88, -5, 62); mt.rotation.y = -.25; mt.scale.setScalar(.72);
const jack = x => V(x, 21, 42).multiplyScalar(.72).applyEuler(mt.rotation).add(mt.position);
const probes = new T.Group(); probes.add(probe(pin(8).add(V(1, 0, 0)), V(1, .55, .5), 0xd8231d, jack(13)), probe(pin(6).add(V(1, 0, 0)), V(1, .8, -.5), 0x1b1b1d, jack(-13))); scene.add(probes);
const table = new T.Mesh(new T.PlaneGeometry(5000, 5000), new T.ShadowMaterial({ opacity: .2 })); table.rotation.x = -Math.PI / 2; table.receiveShadow = true; scene.add(table);

// ---- what each part is, for a click
const NAME = {
  board: ['The control board', 'Marked Dryer_Pro_V14. Don’t unplug any of its cables.'], J25: ['J25: where the ST-Link goes', 'Five holes, left to right: RST, GND, CLK, DIO, VCC. VCC has the square pad.'],
  J26: ['J26', 'Three holes: TX, RX, GND. It’s the optional log and update port. The ST-Link never goes here.'],
  mains: ['Wall power screws', 'These carry wall voltage when the dryer is plugged in. That’s why the cord stays out of the wall.'],
  triac: ['Heater switch', 'Turns one heater on and off. Wall-power side: don’t touch.'], opto: ['Isolator', 'Passes the heater signal across from the low-voltage side.'], fuse: ['Fuse', 'Part of the wall-power input.'], psu: ['Power supply', 'Makes low voltage from wall power. Don’t touch.'],
  cap: ['Capacitor', 'Can hold a charge for a while after unplugging. Don’t touch.'], mcu: ['The dryer’s chip', 'A GD32F303. This is what gets the new firmware.'], fan: ['FAN1', 'Fan plug. J25 is just below it. Leave it plugged in.'], ntc: ['Sensor plugs', 'Leave them plugged in.'],
  lcd: ['Display plug', 'The grey ribbon to the screen goes here. Leave it plugged in.'], screw: ['Board screw', 'Leave it in. The board stays where it is.'], tray: ['Board tray', 'The board stays in here.'],
  stlink: ['ST-Link V2', 'The USB stick that writes the firmware. Always go by the chart printed on yours.'], usb: ['USB plug', 'Goes into the Mac last.'], stheader: ['ST-Link pins', 'The slot in the middle is on the label side.'], led: ['Light', 'Comes on when the stick has power.'],
  solder: ['Solder joint', 'One wire in one hole. The solder must not touch the hole next to it.'], fan2: ['FAN2', 'The other fan’s plug. Leave it plugged in.'],
  wire: ['Jumper wire', 'Your colors may differ. Go by the labels.'], strip: ['Pin strip', 'Five pins, pushed in slightly tilted. No soldering.'], meter: ['Multimeter', 'Set to DC volts, the V with a straight line.'], probe: ['Meter probe', 'Red on 3.3V, black on GND.'],
  panel: ['Bottom of the dryer', 'The dryer is lying upside down.'], foot: ['Rubber foot', 'Glued on. Two case screws are hidden under each one.'], vent: ['Air vent', ''], casescrew: ['Case screw', 'Four in total, two under each foot.'], case: ['Dryer case', 'Simplified in this drawing.'], plug: ['Power plug', 'Out of the wall the whole time.'],
};
const PINNAME = [, 'RST', 'SWCLK', 'SWIM', 'SWDIO', 'GND', 'GND', '3.3V', '3.3V', '5.0V', '5.0V'];

// ---- the steps
const choice = (o, id) => `<div class="way" id="${id}" role="group">${o.map(([t, on]) => `<button aria-pressed="${on}">${t}</button>`).join('')}</div>`;
const wl = (c, a, b) => `<div class="wire"><i style="background:${c}"></i><b>${a}</b><span>to ${b}</span></div>`;
const CLOSED = { feet: 0, screws: 0, open: 0, dry: 1, bench: 0, mains: 0, meter: 0, strip: 0, w: [0, 0, 0, 0], led: 0 };
const BENCH = { ...CLOSED, feet: 1, screws: 1, open: 1, dry: 0, bench: 1 };
const J = V(24, 0, -14), P3 = () => pin(5).add(V(3, 0, 0));
const STEPS = [
  { id: 'unplug', t: 'Unplug the dryer', s: CLOSED, c: [V(420, 620, 900), V(130, -40, 30)], tags: [['Out of the wall', () => V(405, -78, 40), 'hot', 0, -52]],
    b: '<p>Pull the plug out of the wall. Take out any filament and lay the dryer upside down on a towel.</p><div class="warn"><b>It stays unplugged</b> until the case is closed again. Flashing never uses wall power.</div>' },
  { id: 'feet', t: 'Peel off the two rubber feet', s: { ...CLOSED, feet: 1 }, c: [V(110, 760, 620), V(20, 10, 10)], tags: [['Foot', () => V(-233, 92, -4), '', 0, -34], ['Foot', () => V(233, 92, -4), '', 0, -34]],
    b: '<p>Warm each strip with a hair dryer, then peel slowly from one end. Park them sticky side up.</p><p>If the tape tears, 3M 300LSE double-sided tape replaces it.</p>' },
  { id: 'screws', t: 'Take out the 4 screws', s: { ...CLOSED, feet: 1, screws: 1 }, c: [V(-50, 640, 640), V(20, 20, 10)], tags: [[-1, -92], [-1, 84], [1, -92], [1, 84]].map(([a, z]) => ['Screw', () => V(a * 158, 96, z), '', 0, -24]),
    b: '<p>There are two under each foot. Use a Phillips screwdriver.</p>' },
  { id: 'open', t: 'Open it until you see the board', s: { ...CLOSED, feet: 1, screws: 1, open: 1 }, c: [V(50, 400, 300), V(-6, 0, 0)], tags: [['Control board', () => V(10, 2, -38), 'go', 40, -70]],
    b: '<p>Open the case gently. The board is black and marked <b>Dryer_Pro_V14</b>.</p><p>Don’t pull on the cables, and don’t unplug anything from the board.</p>' },
  { id: 'mains', t: 'Know which side to leave alone', s: { ...BENCH, bench: 0, mains: 1 }, c: [V(-4, 190, 120), V(-2, 0, 0)], tags: [['Wall power: hands off', () => V(-41, 11, -23), 'hot', -30, -84], ['Work here', () => V(24.6, 1, -17), 'go', 34, -112]],
    b: '<p>The left side, with the green screw blocks, carries wall power when the dryer is plugged in. Keep fingers and tools away from it.</p><p>You’ll only touch a small row of holes on the right.</p>' },
  { id: 'j25', t: 'Find J25', s: { ...BENCH, bench: 0 }, c: [V(22, 62, 22), V(21, 0, -13)], tags: [['J25: this row', () => V(24.6, 0, -17.3), 'go', 0, -92], ['VCC is the square one', () => V(29.66, 0, -15), '', 96, 58], ['J26: not for the ST-Link', () => V(14.2, 0, -9.2), 'hot', -30, 62]],
    b: '<p>J25 is a row of <b>five</b> holes just below the fan plug. With the square hole on the right, it reads:</p><p><b>RST · GND · CLK · DIO · VCC</b></p><p>The three holes to its left are J26. They aren’t for the ST-Link.</p>' },
  { id: 'measure', t: 'Measure the ST-Link first', s: { ...BENCH, meter: 1, led: 1 }, c: [V(95, 190, 225), V(28, 4, 62)], tags: [['Red on 3.3V', () => pin(8), '', -20, 74], ['Black on GND', () => pin(6), '', -46, -92]],
    b: '<p>Do this <b>before</b> anything touches the dryer.</p><ul><li>Plug only the ST-Link into the Mac.</li><li>Set the meter to DC volts (the V with a straight line).</li><li>Black probe on GND, red probe on 3.3V.</li></ul><div class="warn"><b>It must read 3.0 to 3.6 V.</b> Some copies put out more and would destroy the dryer’s chip. If yours does, don’t use it.</div><p>Then unplug the ST-Link from the Mac again.</p>' },
  { id: 'pins', t: 'Read the chart on your stick', s: BENCH, c: [V(78, 66, 112), V(-2, 2, 78)], tags: () => [['2 SWCLK', () => pin(2), 'go', 150, -84], ['4 SWDIO', () => pin(4), 'go', 168, -34], ['6 GND', () => pin(6), 'go', 164, 16], ['8 3.3V', () => pin(8), 'go', 150, 64], ['10 5V: never', () => pin(10), 'hot', 96, 116]],
    b: () => `<p>This is the common blue ST-Link. You’ll use ${'four pins: <b>3.3V, SWDIO, SWCLK and GND</b>'}.</p>` + '<div class="warn"><b>The 5V pins sit right next to 3.3V.</b> One slip there destroys the dryer’s chip for good.</div>' + '<p>Copies differ. If the chart on yours doesn’t match, follow yours.</p>' },
  { id: 'strip', t: 'Choose how to hold the J25 wires', way: true, s: { ...BENCH, strip: 1 }, c: [V(56, 34, 24), V(23, 3, -14)], tags: () => solder ? [['One wire per hole', () => V(24.6, .4, -15.8), 'go', 0, -92]] : [['Tilted a little', () => V(24.6, 10.5, -14.4), 'go', 0, -78]],
    b: () => solder ? '<p>Solder <b>separate wires</b>, one into each hole: ' + 'GND, CLK, DIO and VCC. Leave RST empty.' + '</p><p>Do it with the ST-Link unplugged. Check that no solder touches the hole next to it.</p><p>It holds better, but you’ll have to take the wires off again before you close the case.</p>'
      : '<p>Push a strip of 5 pins into J25, tilted slightly so the pins press against the sides of the holes. No soldering.</p><p>Then push <b>' + 'four' + ' separate wires</b> onto the pins, one at a time. It only has to hold for about 30 seconds.</p>' },
  ...[['gnd', 'Black: GND to GND', 0, 'Pin 6 (or 5) on most sticks. It goes to the second hole from the left. GND is the board’s ground, never N on the green blocks.'], ['clk', 'Green: SWCLK to CLK', 1, 'Pin 2 on most sticks. It goes to the middle hole.'], ['dio', 'White: SWDIO to DIO', 2, 'Pin 4 on most sticks. It goes to the fourth hole.'], ['vcc', 'Red: 3.3V to VCC', 3, 'Pin 8 (or 7) on most sticks. It goes to the square hole on the right.']].map(([id, t, i, b]) => ({
    id, t, way: true, s: { ...BENCH, strip: 1, w: [0, 1, 2, 3].map(k => k <= i ? 1 : 0) }, c: [V(128, 122, 190), V(16, 8, 34)],
    tags: [[`${LINKS[i][0]}, pin ${LINKS[i][1]}`, () => pin(LINKS[i][1]).add(V(-3, 0, 0)), 'go', -30, -88], [`${HOLES[LINKS[i][0]]} on J25`, () => hole(HOLES[LINKS[i][0]]).add(V(0, 4, 0)), 'go', 104, -54]],
    b: `<p>${b}</p>` + (i === 3 ? '<div class="warn"><b>Look twice at the red wire.</b> It must be on 3.3V. The 5V pin is right beside it.</div>' : '<p>Your wire colors may differ. Go by the labels.</p>') })),
  { id: 'check', way: true, t: 'Check the J25 end', s: () => ({ ...BENCH, strip: 1, w: [1, 1, 1, 1] }), c: [V(-16, 46, 34), V(21, 5, -14)],
    tags: () => { const y = solder ? 1 : 5, e = solder ? 0 : 8; return [['RST: empty', () => hole('RST').add(V(0, e, 0)), '', -120, -60], ['GND', () => hole('GND').add(V(0, y, 1)), 'go', -96, 34], ['CLK', () => hole('CLK').add(V(0, y, 1)), 'go', -52, 88], ['DIO', () => hole('DIO').add(V(0, y, 1)), 'go', 24, 112], ['VCC', () => hole('VCC').add(V(0, y, 1)), 'go', 104, 92]]; },
    b: () => `<p>${'Four separate wires, each in its own place. RST is empty.'}</p>` + wl('#1b1b1d', 'GND', 'GND') + wl('#0c7a5b', 'SWCLK', 'CLK') + wl('#f4f1ea', 'SWDIO', 'DIO') + wl('#d8231d', '3.3V', 'VCC (square)') },
  { id: 'check5v', t: 'Check the ST-Link end', s: () => ({ ...BENCH, strip: 1, w: [1, 1, 1, 1] }), c: [V(62, 84, 128), V(6, 2, 80)],
    tags: () => [['SWCLK', () => pin(2).add(V(8, 1, 0)), 'go', 96, -84], ['SWDIO', () => pin(4).add(V(8, 1, 0)), 'go', 150, -52], ['GND', () => pin(6).add(V(8, 1, 0)), 'go', 176, 76], ['3.3V', () => pin(8).add(V(8, 0, 1)), 'go', 90, 112], ['5V: must be empty', () => pin(10), 'hot', -60, 100]],
    b: '<p>Find 3.3V on your stick’s own chart and follow the red wire to it.</p><div class="warn"><b>Nothing is on 5V.</b> If red is one pin over, the dryer’s chip is destroyed the moment you plug in.</div>' },
  { id: 'plug', t: 'Plug the ST-Link into the Mac last', s: () => ({ ...BENCH, strip: 1, w: [1, 1, 1, 1], led: 1 }), c: [V(-90, 120, 225), V(-6, 4, 44)], tags: [['Into the Mac', () => ST.clone().add(V(-38, 5, 0)), 'go', -20, 62]],
    b: () => '<p>Use a port on the Mac itself, not a hub or dongle. The stick’s light comes on.</p>' + '<p>The dryer’s screen stays dark. That’s normal.</p>' + '<p>Close this guide to test the connection.</p>', done: true },
];

const val = x => typeof x === 'function' ? x() : x;

// ---- moving between steps
const cur = { feet: 0, screws: 0, open: 0, dry: 1, bench: 0, mains: 0, meter: 0, strip: 0, w0: 0, w1: 0, w2: 0, w3: 0, led: 0 };
const flat = s => { const o = { ...s }; delete o.w; s.w.forEach((v, i) => o['w' + i] = v); return o; };
let soldered = false, step = 0, anim = null, dirty = 3, tags = [];
const ease = t => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2, seg = (v, a, b) => Math.min(1, Math.max(0, (v - a) / (b - a)));
function apply() {
  const { panel, feet, screws, body, cav, plug } = dry.userData, s = cur;
  feet.forEach((f, i) => { f.position.y = 11.2 + 55 * s.feet; f.position.x = (i ? 1 : -1) * (158 + 75 * s.feet); f.rotation.z = (i ? -1 : 1) * .25 * s.feet; f.visible = s.open < .5; });
  screws.forEach(c => { c.position.y = 12.2 - 2 + 62 * s.screws; c.visible = s.open < .5; });
  panel.position.y = -4 + 120 * ease(s.open); panel.position.z = -330 * ease(s.open); panel.rotation.x = -1.1 * ease(s.open);
  dry.visible = s.dry > .01; for (const m of own.values()) { m.opacity = s.dry; m.transparent = s.dry < .999; } dry.traverse(o => { if (o.isMesh) o.castShadow = s.dry > .6; });
  bd.visible = s.open > .02 || s.dry < .9;
  const b = ease(s.bench); st.visible = b > .01; st.position.set(ST.x - 160 * (1 - b), ST.y, ST.z + 50 * (1 - b));
  const m = ease(s.meter); mt.visible = m > .01; mt.position.x = 88 + 170 * (1 - m); probes.visible = s.meter > .9; mt.userData.show(s.meter > .97 ? '3.30' : '0.00');
  strip.visible = s.strip > .01 && !soldered; strip.position.y = 34 * (1 - ease(s.strip));
  sets.forEach((ws, k) => ws.forEach((w, i) => { w.visible = (k === 1) === soldered; w.userData.grow(s['w' + i]); })); st.userData.led.material.emissiveIntensity = 2.4 * s.led;
  bd.userData.mains.material.opacity = .34 * s.mains; bd.userData.mains.visible = s.mains > .01;
  table.position.y = -80 * s.dry - 6.2; const big = s.dry > .3; const c = big ? 420 : 170; Object.assign(sun.shadow.camera, { left: -c, right: c, top: c, bottom: -c, near: 10, far: 1800 }); sun.shadow.camera.updateProjectionMatrix(); sun.position.set(-240, 520, 260).multiplyScalar(big ? 1.4 : .8);
}
// Keep the subject clear of the text card: shift the picture right (wide) or up (narrow).
function frame() {
  const w = innerWidth, h = innerHeight; r.setSize(w, h); cam.aspect = w / h; const wide = w > 760;
  cam.fov = wide ? 36 : 46; cam.setViewOffset(w, h, wide ? -Math.min(195, w * .17) : 0, wide ? 0 : h * .24, w, h); cam.updateProjectionMatrix(); dirty = 3;
}
function go(i, instant) {
  step = Math.max(0, Math.min(STEPS.length - 1, i)); const s = STEPS[step], to = flat(val(s.s)), cc = val(s.c); soldered = solder;
  $('count').textContent = `Step ${step + 1} of ${STEPS.length}`; $('title').textContent = pc(s.t); $('body').innerHTML = (s.way ? choice([['Pin strip', !solder], ['Soldered wires', solder]], 'way') : '') + pc(val(s.b));
  document.querySelectorAll('#way button').forEach((b, k) => b.onclick = () => { solder = !!k; go(step, true); });
$('card').scrollTop = 0; $('bar').firstElementChild.style.width = `${(step + 1) / STEPS.length * 100}%`;
  $('back').disabled = !step; $('next').textContent = s.done ? 'Done' : 'Next'; $('info').style.display = 'none';
  $('tags').innerHTML = ''; $('lead').innerHTML = ''; tags = val(s.tags).map(([t, f, k, dx = 0, dy = 0]) => { const e = document.createElement('div'); e.className = 'tag ' + (k || ''); e.textContent = pc(t); e.style.opacity = 0; $('tags').append(e); const l = document.createElementNS('http://www.w3.org/2000/svg', 'g'); l.setAttribute('class', k || ''); l.innerHTML = '<line/><circle r="4"/>'; $('lead').append(l); return { e, l, dx, dy, p: f() }; });
  for (const n in st.userData.pins) { const m = st.userData.pins[n].material, bad = n > 8 && ['pins', 'vcc', 'check5v'].includes(s.id), good = s.id === 'pins' && ['2', '4', '6', '8'].includes(n); m.emissive.set(bad ? 0xff2a14 : good ? 0x1f9d55 : 0); m.emissiveIntensity = bad || good ? .8 : 0; }
  const near = innerWidth <= 760 ? 1.25 : 1, dst = cc[1].clone().add(cc[0].clone().sub(cc[1]).multiplyScalar(near));
  anim = { t0: performance.now(), ms: instant || calm ? 1 : 1150, from: { ...cur }, to, p0: cam.position.clone(), p1: dst, q0: ctl.target.clone(), q1: cc[1] };
  host({ step, id: s.id }); dirty = 3;
}
function tick(now) {
  requestAnimationFrame(tick);
  if (anim) {
    const t = Math.min(1, (now - anim.t0) / anim.ms), e = ease(Math.max(0, t));
    for (const k in cur) { const a = anim.from[k], b = anim.to[k]; cur[k] = k === 'dry' && b < a ? a + (b - a) * seg(t, .1, .6) : a + (b - a) * (k[0] === 'w' ? t : e); }
    cam.position.lerpVectors(anim.p0, anim.p1, e); ctl.target.lerpVectors(anim.q0, anim.q1, e); if (t >= 1) anim = null; apply(); dirty = 3;
  }
  if (ctl.update()) dirty = 2; if (dirty <= 0) return; dirty--;
  r.render(scene, cam); const w = innerWidth, h = innerHeight, p = new T.Vector3();
  for (const g of tags) { p.copy(g.p).project(cam); const x = (p.x + 1) / 2 * w, y = (1 - p.y) / 2 * h, hw = g.e.offsetWidth / 2 + 8, card = $('card').getBoundingClientRect();
    let tx = Math.min(w - hw, Math.max(hw, x + g.dx)), ty = Math.min(h - 22, Math.max(22, y + g.dy)); if (tx - hw < card.right && ty + 18 > card.top) tx = card.right + hw;
    g.e.style.transform = `translate(${tx}px,${ty}px) translate(-50%,-50%)`; g.e.style.opacity = g.l.style.opacity = anim ? 0 : 1;
    const [a, c] = g.l.children; for (const [k, v] of [['x1', x], ['y1', y], ['x2', tx], ['y2', ty]]) a.setAttribute(k, v); c.setAttribute('cx', x); c.setAttribute('cy', y); }
}
const ray = new T.Raycaster(); let down;
canvas.addEventListener('pointerdown', e => down = [e.clientX, e.clientY]);
canvas.addEventListener('pointerup', e => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
  ray.setFromCamera(new T.Vector2(e.clientX / innerWidth * 2 - 1, 1 - e.clientY / innerHeight * 2), cam);
  const seen = o => { for (; o; o = o.parent) if (!o.visible) return false; return true; };
  const hit = ray.intersectObjects(scene.children, true).find(h => h.object.userData.part && seen(h.object)), k = hit?.object.userData.part, box = $('info'); if (!k) { box.style.display = 'none'; return; }
  const n = +(k.match(/^pin(\d+)/)?.[1] || 0), [a, b] = n ? [`Pin ${n}: ${PINNAME[n]}`, n > 8 ? 'Never connect this one. It destroys the dryer’s chip.' : [2, 4, 5, 6, 7, 8].includes(n) ? 'One of the pins you can use.' : 'Not used.'] : NAME[k];
  box.innerHTML = ''; const t = document.createElement('b'); t.textContent = a; box.append(t, pc(b)); box.style.display = 'block';
});
$('back').onclick = () => go(step - 1);
$('next').onclick = () => STEPS[step].done ? host({ done: true }) : go(step + 1);
addEventListener('keydown', e => { if (e.key === 'ArrowRight' && !STEPS[step].done) go(step + 1); if (e.key === 'ArrowLeft') go(step - 1); });
addEventListener('resize', frame); matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => dirty = 3);
window.guide = { go: k => go(typeof k === 'string' ? Math.max(0, STEPS.findIndex(s => s.id === k)) : k), get steps() { return STEPS.map(s => s.id); }, solder: v => { solder = v; go(step, true); }, info: () => ({ step, calls: r.info.render.calls, tris: r.info.render.triangles, busy: !!anim }) };
frame(); const h = location.hash.slice(1); go(Math.max(0, STEPS.findIndex(s => s.id === h)), true); requestAnimationFrame(tick);
