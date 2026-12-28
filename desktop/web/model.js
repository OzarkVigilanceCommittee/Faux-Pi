// The dryer, its board (Dryer_Pro_V14) and an ST-Link V2, in millimetres.
// Board positions come from the kit's photos, scaled by J25's 2.54 mm hole spacing.
import * as T from 'three';
export const WIRE = { red: 0xd8231d, white: 0xf4f1ea, green: 0x0c7a5b, black: 0x1b1b1d, orange: 0xf08a1d, grey: 0x8b9096 };
export const PAD5 = { x: 27.1, z: -27.8 };                                    // measured from J25 in the photo: 12 mm above the DIO hole
const mats = {};
export const mat = (c, r = .6, m = 0, o = {}) => mats[[c, r, m, JSON.stringify(o)]] ??= new T.MeshStandardMaterial({ color: c, roughness: r, metalness: m, ...o });
const add = (g, geo, m, x = 0, y = 0, z = 0, name) => { const o = new T.Mesh(geo, m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; if (name) o.userData.part = name; g.add(o); return o; };
const box = (g, w, h, d, m, x, y, z, n) => add(g, new T.BoxGeometry(w, h, d), m, x, y + h / 2, z, n);
const cyl = (g, r, h, m, x, y, z, n, s = 32) => add(g, new T.CylinderGeometry(r, r, h, s), m, x, y + h / 2, z, n);
export function slab(w, h, d, r, bevel = 1.2, cut) {
  const s = new T.Shape(), x = w / 2, z = d / 2; r = Math.min(r, x - .01, z - .01);
  s.moveTo(-x + r, -z); s.lineTo(x - r, -z); s.absarc(x - r, -z + r, r, -Math.PI / 2, 0); s.lineTo(x, z - r); s.absarc(x - r, z - r, r, 0, Math.PI / 2);
  s.lineTo(-x + r, z); s.absarc(-x + r, z - r, r, Math.PI / 2, Math.PI); s.lineTo(-x, -z + r); s.absarc(-x + r, -z + r, r, Math.PI, Math.PI * 1.5);
  if (cut) { const [a, b] = [cut[0] / 2, cut[1] / 2], p = new T.Path(); p.moveTo(-a, -b); p.lineTo(-a, b); p.lineTo(a, b); p.lineTo(a, -b); p.closePath(); s.holes.push(p); }
  const g = new T.ExtrudeGeometry(s, { depth: h - 2 * bevel, bevelEnabled: bevel > 0, bevelSize: bevel, bevelThickness: bevel, bevelOffset: -bevel, bevelSegments: 3, curveSegments: 14 });
  g.rotateX(-Math.PI / 2); g.translate(0, bevel, 0); return g;              // sits on y = 0
}
function canvasTex(w, h, draw) {
  const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 8; return t;
}
const PX = 16;                                                             // texture pixels per mm
export const J25 = ['RST', 'GND', 'CLK', 'DIO', 'VCC'].map((n, i) => ({ n, x: 19.5 + 2.54 * i, z: -15.8 }));
export const J26 = ['TX', 'RX', 'GND'].map((n, i) => ({ n, x: 14.2, z: -15.8 + 2.54 * i }));

export function board() {
  const g = new T.Group(), W = 102, D = 84;
  const tex = canvasTex(W * PX, D * PX, (c, w, h) => {
    c.fillStyle = '#17191b'; c.fillRect(0, 0, w, h);
    c.strokeStyle = 'rgba(255,255,255,.035)'; c.lineWidth = 5;              // faint copper under the mask
    for (let i = 0; i < 46; i++) { const y = (i * 53) % h, x = (i * 331) % w; c.beginPath(); c.moveTo(x, y); c.lineTo(x + 150, y); c.lineTo(x + 210, y + 60); c.stroke(); }
    c.fillStyle = c.strokeStyle = '#ece7da'; const X = x => (x + W / 2) * PX, Z = z => (z + D / 2) * PX;
    const text = (s, x, z, mm, rot = 0, f = 600) => { c.save(); c.translate(X(x), Z(z)); c.rotate(rot); c.font = `${f} ${mm * PX}px Menlo, monospace`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(s, 0, 0); c.restore(); };
    const rect = (x, z, ww, dd, l = .22) => { c.lineWidth = l * PX; c.strokeRect(X(x - ww / 2), Z(z - dd / 2), ww * PX, dd * PX); };
    c.save(); c.font = `900 ${3.1 * PX}px "Arial Black", Helvetica`; c.textAlign = 'center'; c.fillText('CREALITY', X(-18.5), Z(-37)); c.restore();
    text('Dryer_Pro_V14', -18.5, -35, 1.9); text('94V-0', 9, -39, 1.9); text('E469747', 9, -36.8, 1.3);
    text('PTC1', -33.2, -25, 2.1, Math.PI / 2); text('PTC2', -32.2, -8, 2.1, Math.PI / 2); text('FAN1', 28, -31.5, 2); text('THM1', 47, -33.5, 1.5); text('NTC1', 39.5, -33.5, 1.5); text('FAN2', 28, 33.2, 2); text('THM2', 47, 33.8, 1.5); text('NTC2', 39.5, 33.8, 1.5); text('LCD', 45.7, -8, 2.2, Math.PI / 2);
    // J25: outline, a box round the square VCC pad, names above it
    rect(24.58, -15.8, 13.4, 2.9); c.beginPath(); c.moveTo(X(28.4), Z(-17.25)); c.lineTo(X(28.4), Z(-14.35)); c.stroke();
    for (const p of J25) text(p.n, p.x, -19.6, 1.55, Math.PI / 2, 700);
    text('J25', 30, -13.2, 1.5);
    rect(14.2, -13.26, 2.9, 8.2); J26.forEach(p => text(p.n, p.x - 3.3, p.z, 1.45, 0, 700)); text('J26', 14.2, -18.9, 1.4);
    [[-23.7, -26.6, 17, 11], [-21.7, -7.8, 17, 11], [25, -3.7, 10.6, 10.6], [3, 14, 9, 5], [-23.4, 11.6, 6, 11]].forEach(r => rect(...r));
  });
  const bd = add(g, new T.BoxGeometry(W, 1.6, D), [mat(0x101213), mat(0x101213), new T.MeshStandardMaterial({ map: tex, roughness: .55 }), mat(0x101213), mat(0x101213), mat(0x101213)], 0, -.8, 0, 'board');
  const metal = mat(0xc9c9c4, .3, .9), gold = mat(0xd8b56a, .35, .85), blk = mat(0x1d1e20, .5), white = mat(0xefe9dc, .55), hole = mat(0x050505, 1);
  const ring = (x, z, sq, n) => { if (sq) box(g, 1.75, .06, 1.75, gold, x, 0, z, n); else cyl(g, .9, .06, gold, x, 0, z, n); cyl(g, .5, .08, hole, x, 0, z, n, 20); };
  J25.forEach(p => ring(p.x, p.z, p.n === 'VCC', 'J25')); J26.forEach((p, i) => ring(p.x, p.z, i === 0, 'J26'));
  // mains side
  for (const [x, z, n] of [[-42, -23, 'mains'], [-41, -8, 'mains'], [-39, 14.5, 'mains']]) {
    const gr = mat(0x3f8f55, .55); box(g, 9, 9, 10.4, gr, x, 0, z, n); box(g, 5, 2, 10.4, gr, x + 1.4, 9, z, n);
    for (const s of [-2.6, 2.6]) { cyl(g, 1.75, .5, metal, x - 2, 9, z + s, n); box(g, 2.8, .1, .5, hole, x - 2, 9.5, z + s, n); }
  }
  for (const [x, z] of [[-23.7, -26.6], [-21.7, -7.8]]) { box(g, 9.5, 4.4, 9.8, blk, x + 1, .2, z, 'triac'); box(g, 3, 1.4, 9.8, metal, x + 7, .2, z, 'triac'); for (const s of [-2.6, 0, 2.6]) box(g, 4, .8, 1, metal, x - 5.2, .1, z + s, 'triac'); }
  for (const [x, z] of [[-2, -27], [-1.3, -9]]) { box(g, 6.4, 3.4, 8.6, blk, x, .3, z, 'opto'); for (const s of [-2.6, 0, 2.6]) { box(g, 9.4, .5, 1, metal, x, .3, z + s, 'opto'); } }
  box(g, 8, 6, 4.6, blk, -32, 0, 2.6, 'fuse');
  const film = add(g, slab(12, 9, 8, .8, .5), mat(0xe9b90f, .4), -25, 0, 27, 'psu');
  const vr = cyl(g, 4.6, 2.6, mat(0xd98a1c, .45), -23.4, 5, 11.6, 'psu'); vr.rotation.set(0, 0, Math.PI / 2); vr.position.y = 5.4;
  const res = cyl(g, 1.9, 9, mat(0xa39a94, .5), 0, 0, 0, 'psu'); res.position.set(-17.6, 3, 19.5); res.rotation.set(Math.PI / 2, 0, -.45);
  const big = new T.Group(); cyl(big, 6.2, 17, mat(0x202227, .4), 0, 0, 0, 'cap'); cyl(big, 5.4, .2, metal, 0, 17, 0, 'cap'); big.position.set(-6, 6.4, 14.5); big.rotation.x = Math.PI / 2; g.add(big);
  const disc = cyl(g, 4, 2.6, mat(0x1d66c9, .4), 0, 0, 0, 'psu'); disc.position.set(3, 4, 14); disc.rotation.x = Math.PI / 2;
  const can = (x, z, r, h) => { box(g, r * 2.1, .8, r * 2.1, blk, x, 0, z, 'cap'); cyl(g, r, h, mat(0xb9bbbd, .35, .6), x, .8, z, 'cap'); };
  can(12, 25, 4.6, 9); can(32, 18, 2.6, 6); can(22.4, 17, 3, 9);
  box(g, 5, 3, 5, mat(0x8c8a86, .6), 14.5, 0, 14.5, 'psu'); box(g, 7.5, 4.5, 7.5, mat(0x55534f, .7), -16.5, 0, 34, 'psu'); box(g, 26, 1.4, 8, mat(0x0d5a3b, .5), 3, 1, 36, 'psu'); box(g, 9, 3.5, 5.5, blk, 9, 2.4, 36, 'psu'); box(g, 6, 3.5, 5.5, blk, -3, 2.4, 36, 'psu');
  // chip
  add(g, slab(7, 1.4, 7, .3, .12), blk, 25, .15, -3.7, 'mcu'); cyl(g, .35, .02, mat(0x55585c), 22.4, 1.55, -1.1, 'mcu');
  const leg = new T.InstancedMesh(new T.BoxGeometry(.24, .25, 1.1), metal, 48), M = new T.Matrix4(), Q = new T.Quaternion(), Y = new T.Vector3(0, 1, 0);
  for (let s = 0, k = 0; s < 4; s++) for (let i = 0; i < 12; i++, k++) { const v = new T.Vector3((i - 5.5) * .5, .2, 4).applyAxisAngle(Y, s * Math.PI / 2); M.compose(new T.Vector3(25 + v.x, .2, -3.7 + v.z), Q.setFromAxisAngle(Y, s * Math.PI / 2), new T.Vector3(1, 1, 1)); leg.setMatrixAt(k, M); }
  leg.userData.part = 'mcu'; g.add(leg);
  // connectors
  for (const [x, w] of [[28.3, 9], [39.5, 7], [47, 6]]) { box(g, w, 6, 5.4, white, x, 0, -38.6, x < 30 ? 'fan' : 'ntc'); box(g, w - 2, .3, 3.2, mat(0x8d877b), x, 6, -38.4, x < 30 ? 'fan' : 'ntc'); }
  for (const [x, w] of [[28.3, 9], [39.5, 7], [47, 6]]) { box(g, w, 6, 5.4, white, x, 0, 38.8, x < 30 ? 'fan2' : 'ntc'); box(g, w - 2, .3, 3.2, mat(0x8d877b), x, 6, 38.6, x < 30 ? 'fan2' : 'ntc'); }
  box(g, 20, 11, 9, mat(0x1b1b1c, .55), 3, 3.4, 44.5, 'psu');
  box(g, 7.4, 8, 17, blk, 45.6, 0, 3, 'lcd'); box(g, 4.4, 3.5, 13.6, mat(0x111213), 45.6, 8, 3, 'lcd');
  // small parts, placed the same every time
  const sm = [], R = (x0, z0, nx, nz, dx, dz) => { for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) sm.push([x0 + i * dx, z0 + j * dz]); };
  R(-13.5, -31, 2, 2, 3.9, 8); R(-12.5, -13, 2, 2, 3.9, 8); R(34.5, -7, 2, 9, 3.4, 2.2); R(17, -8, 1, 4, 1, 2.1); R(5, -30, 2, 2, 3, 3.4); R(5, -11.5, 1, 3, 1, 3); R(35, -17, 3, 3, 2.4, 2.2); R(37, 17, 2, 4, 3, 2.3); R(20.5, 25, 5, 2, 3.1, 3);
  const sb = new T.InstancedMesh(new T.BoxGeometry(1.7, .6, .9), mat(0x3d3a37, .6), sm.length), se = new T.InstancedMesh(new T.BoxGeometry(2.2, .45, .85), metal, sm.length);
  sm.forEach(([x, z], i) => { M.makeTranslation(x, .35, z); sb.setMatrixAt(i, M); M.makeTranslation(x, .28, z); se.setMatrixAt(i, M); }); g.add(se, sb);
  for (const [x, z] of [[-47.8, -37.5], [-39, 38.5], [48.4, -30.5], [47.6, 27]]) { cyl(g, 2.9, 2.4, mat(0x26272a, .4, .4), x, 0, z, 'screw'); cyl(g, 1.3, .1, hole, x, 2.4, z, 'screw', 6); }
  // the unfitted diode spot under FAN1
  for (const s of [0, 1]) box(g, 1.3, .08, 1.7, metal, PAD5.x + s * 2.7, 0, PAD5.z, 'board');
  // black tray the board sits in
  const tray = mat(0x232427, .75); box(g, 112, 2, 94, tray, 0, -6, 0, 'tray'); for (const s of [-1, 1]) { box(g, 112, 9, 2.4, tray, 0, -6, s * 45.8, 'tray'); }
  const over = add(g, new T.BoxGeometry(26, .3, 62), new T.MeshBasicMaterial({ color: 0xff3b1f, transparent: true, opacity: 0, depthWrite: false }), -38, 13, -4); over.castShadow = over.receiveShadow = false; over.renderOrder = 5; g.userData.mains = over;
  return g;
}

/** ST-Link V2 clone lying flat, label up, pins pointing to +X. Odd pins are the upper row; 1/2 are at the far end (-Z). */
export const PIN = { RST: [1], SWCLK: [2], SWIM: [3], SWDIO: [4], GND: [6, 5], '3.3V': [8, 7], '5.0V': [10, 9] };
export const pinPos = n => new T.Vector3(35, n % 2 ? 6.6 : 4.06, (Math.ceil(n / 2) - 3) * 2.54);
export function stlink() {
  const g = new T.Group(), blue = mat(0x1a3fae, .38, .25), metal = mat(0xcfd0cf, .25, .95), blk = mat(0x141516, .6);
  const L = 48, W = 20, H = 9.5;
  add(g, slab(L, H, W, 2, .9), blue, 0, 0, 0, 'stlink');
  const tex = canvasTex(1536, 640, (c, w, h) => {
    c.clearRect(0, 0, w, h); c.fillStyle = c.strokeStyle = '#fff'; c.textBaseline = 'middle';
    c.font = 'italic 900 150px Helvetica'; c.fillText('ST', 70, 150); c.font = '700 104px Helvetica'; c.fillText('ST-LINK V2', 70, 330); c.font = '600 72px Helvetica'; c.fillText('STM8 & STM32', 70, 455);
    const rows = [['RST', 1, 2, 'SWCLK'], ['SWIM', 3, 4, 'SWDIO'], ['GND', 5, 6, 'GND'], ['3.3V', 7, 8, '3.3V'], ['5.0V', 9, 10, '5.0V']];
    c.lineWidth = 7; c.strokeRect(1010, 62, 176, 516); c.font = '700 58px Helvetica';
    rows.forEach(([a, i, j, b], k) => { const y = 114 + k * 103; c.textAlign = 'right'; c.fillText(a, 992, y); c.textAlign = 'left'; c.fillText(b, 1204, y); c.textAlign = 'center';
      for (const [n, x] of [[i, 1054], [j, 1142]]) { c.beginPath(); c.arc(x, y, 37, 0, 7); c.lineWidth = 5; c.stroke(); c.font = '700 46px Helvetica'; c.fillText(n, x, y + 2); c.font = '700 58px Helvetica'; } });
  });
  const lab = add(g, new T.PlaneGeometry(45, 18.75), new T.MeshStandardMaterial({ map: tex, transparent: true, roughness: .5 }), 0, H + .03, 0, 'stlink'); lab.rotation.x = -Math.PI / 2; lab.castShadow = false;
  box(g, 15, 4.5, 12, metal, -31, 2.5, 0, 'usb'); box(g, .2, 2.6, 10.4, blk, -38.55, 3.5, 0, 'usb');
  // open shroud with the key slot on the label side
  const x = 29, s = 11; box(g, 1.2, 9.4, 21, blk, 24.4, .3, 0, 'stheader');
  box(g, s, 1.2, 21, blk, x, .3, 0, 'stheader'); for (const e of [-1, 1]) { box(g, s, 9.4, 1.4, blk, x, .3, e * 9.8, 'stheader'); box(g, s, 1.2, 8.2, blk, x, 8.5, e * 6.4, 'stheader'); }
  g.userData.pins = {};
  for (let n = 1; n <= 10; n++) { const p = pinPos(n), m = new T.MeshStandardMaterial({ color: 0xd8b56a, roughness: .3, metalness: .85 }); g.userData.pins[n] = add(g, new T.BoxGeometry(9, .64, .64), m, 29.5, p.y, p.z, 'pin' + n); }
  const led = cyl(g, 1, .3, new T.MeshStandardMaterial({ color: 0x5b1512, emissive: 0xff2a14, emissiveIntensity: 0 }), -21, H - .1, 6.5, 'led'); g.userData.led = led;
  return g;
}

/** A jumper wire with a housing at each end. from: ST-Link pin (points +X). to: J25 hole (points up). */
export function jumper(from, to, color, lift, side, solder = false) {
  const g = new T.Group(), hm = mat(0x17181a, .6), c = mat(color, .45);
  const a = from.clone().add(new T.Vector3(11, 0, 0)), b = to.clone().add(new T.Vector3(0, solder ? .6 : 20, 0));
  const h1 = add(g, new T.BoxGeometry(14, 2.15, 2.15), hm, from.x + 4, from.y, from.z, 'wire'), h2 = solder ? new T.Group() : add(g, new T.BoxGeometry(2.2, 14, 2.3), hm, to.x, to.y + 10.5, to.z, 'wire');
  if (solder) { const m = mat(0xc9ccd0, .22, .95), blob = add(h2, new T.SphereGeometry(1.05, 20, 12), m, to.x, .05, to.z, 'solder'); blob.scale.y = .75; cyl(h2, .36, 3.4, mat(0xc98a4b, .35, .8), to.x, .3, to.z, 'solder', 12); g.add(h2); }
  const curve = solder ? new T.CatmullRomCurve3([a, a.clone().add(new T.Vector3(14, 1, side)), new T.Vector3(a.x + 32, lift * .4, (a.z + b.z) * .55 + side * 2), new T.Vector3(b.x + 7, lift * .62, b.z + 24 + side), new T.Vector3(b.x + 1, 13, b.z + 5), new T.Vector3(b.x, 5.5, b.z + .4), new T.Vector3(b.x, 2.9, b.z)], false, 'catmullrom', .5)
    : new T.CatmullRomCurve3([a, a.clone().add(new T.Vector3(14, 1, side)), new T.Vector3(a.x + 34, lift * .55, (a.z + b.z) * .55 + side * 2), new T.Vector3(b.x + 6, lift, b.z + 26 + side), b.clone().add(new T.Vector3(0, 9, 3)), b], false, 'catmullrom', .5);
  const geo = new T.TubeGeometry(curve, 90, .8, 12), tube = add(g, geo, c, 0, 0, 0, 'wire'); const total = geo.index.count;
  g.userData.grow = t => { h1.visible = t > .001; h2.visible = t > .97; tube.visible = t > .01; geo.setDrawRange(0, Math.floor(total * Math.min(1, t) / 72) * 72); };
  g.userData.grow(0); return g;
}


export function headerStrip() {
  const g = new T.Group(); box(g, 12.7, 2.5, 2.5, mat(0x17181a, .6), 24.58, 1.2, -15.8, 'strip');
  for (const p of J25) box(g, .64, 11.5, .64, mat(0xd8b56a, .3, .85), p.x, -3, p.z, 'strip'); return g;
}

export function meter() {
  const g = new T.Group(); add(g, slab(62, 20, 112, 7, 2), mat(0xe2a11b, .55), 0, 0, 0, 'meter'); add(g, slab(54, 3, 104, 5, .8), mat(0x26272a, .6), 0, 18, 0, 'meter');
  const cv = document.createElement('canvas'); cv.width = 512; cv.height = 220; const t = new T.CanvasTexture(cv); t.colorSpace = T.SRGBColorSpace;
  const lcd = add(g, new T.PlaneGeometry(46, 20), new T.MeshStandardMaterial({ map: t, roughness: .4 }), 0, 21.2, -34, 'meter'); lcd.rotation.x = -Math.PI / 2;
  cyl(g, 15, 5, mat(0x3a3b3e, .5), 0, 21, 8, 'meter'); box(g, 3, 2, 15, mat(0xf4f1ea), 0, 26, 2, 'meter');
  for (const [x, c] of [[-13, 0x1b1b1d], [13, 0xd8231d]]) cyl(g, 5, 5, mat(c, .5), x, 20.5, 42, 'meter');
  g.userData.show = s => { const c = cv.getContext('2d'); c.fillStyle = '#b9c7ab'; c.fillRect(0, 0, 512, 220); c.fillStyle = '#1c2419'; c.font = '700 150px Menlo'; c.textAlign = 'right'; c.textBaseline = 'middle'; c.fillText(s, 430, 118); c.font = '700 44px Menlo'; c.fillText('V⎓', 500, 60); t.needsUpdate = true; };
  g.userData.show('0.00'); return g;
}
export function probe(tip, dir, color, end) {
  const g = new T.Group(), up = new T.Vector3(0, 1, 0), q = new T.Quaternion().setFromUnitVectors(up, dir.clone().normalize()), p = new T.Group();
  cyl(p, .5, 14, mat(0xcfd0cf, .25, .95), 0, 0, 0, 'probe', 14); cyl(p, 3, 62, mat(color, .5), 0, 14, 0, 'probe', 20); p.quaternion.copy(q); p.position.copy(tip); g.add(p);
  const a = tip.clone().add(dir.clone().normalize().multiplyScalar(76)); const c = new T.CatmullRomCurve3([a, a.clone().add(dir.clone().normalize().multiplyScalar(26)), a.clone().lerp(end, .6).setY(5), end.clone().add(new T.Vector3(0, 3, 14)), end]);
  add(g, new T.TubeGeometry(c, 70, 1.3, 10), mat(color, .5), 0, 0, 0, 'probe'); return g;
}

/** The dryer lying upside down (simplified). */
export function dryer() {
  const g = new T.Group(), W = 390, D = 300, off = mat(0xe9e4da, .62), dark = mat(0x2c2d30, .7), grey = mat(0x7f8489, .85), hole = mat(0x111111, 1);
  const body = add(g, slab(W, 96, D, 26, 6, [128, 112]), dark, 0, -100, 0, 'case');
  const panel = new T.Group(); add(panel, slab(W, 12, D, 26, 4), off, 0, 0, 0, 'panel');
  const feet = [-1, 1].map(s => { const f = new T.Group(); add(f, slab(24, 6, 230, 11.9, 1.6), grey, 0, 0, 0, 'foot'); f.position.set(s * 158, 11.2, -4); panel.add(f); add(panel, slab(29, .5, 236, 14, 0), mat(0xd3cdc0, .7), s * 158, 11.8, -4, 'panel'); return f; });
  const vent = new T.InstancedMesh(new T.CylinderGeometry(1.7, 1.7, .4, 12), hole, 16 * 19), M = new T.Matrix4(); let k = 0;
  for (let i = 0; i < 16; i++) for (let j = 0; j < 19; j++) { M.makeTranslation((i - 7.5) * 5.2, 12, 34 + j * 5.2); vent.setMatrixAt(k++, M); } vent.userData.part = 'vent'; panel.add(vent);
  const screws = []; for (const s of [-1, 1]) for (const z of [-92, 84]) { cyl(panel, 5.4, .3, hole, s * 158, 12.2, z, 'casescrew'); const c = new T.Group(); cyl(c, 3.9, 2.4, mat(0xb9b9b4, .3, .9), 0, 0, 0, 'casescrew'); cyl(c, 1.9, 24, mat(0xa9a9a4, .35, .9), 0, -24, 0, 'casescrew'); for (const a of [0, 1]) { const b = box(c, a ? 1 : 4.4, .2, a ? 4.4 : 1, hole, 0, 2.35, 0, 'casescrew'); } c.position.set(s * 158, 12.2, z); panel.add(c); screws.push(c); }
  panel.position.y = -4; g.add(panel);
  const cav = box(g, 140, 4, 124, mat(0x0f1011, .95), 0, -34, 0, 'case');
  const plug = new T.Group(); box(plug, 26, 14, 20, mat(0x1d1e20, .6), 0, 0, 0, 'plug'); for (const s of [-5, 5]) box(plug, 15, 6, 1.4, mat(0xcfc9b4, .3, .8), 20, 4, s, 'plug');
  const cord = new T.CatmullRomCurve3([[-13, 7, 0], [-60, 4, 6], [-120, 4, 40], [-170, 4, 0], [-215, 4, -70]].map(v => new T.Vector3(...v))); add(plug, new T.TubeGeometry(cord, 60, 3.2, 12), mat(0x1d1e20, .6), 0, 0, 0, 'plug'); plug.position.set(400, -104, 40); g.add(plug);
  g.userData = { panel, feet, screws, cav, body, plug }; return g;
}
