// Drives index.html in Chromium the three ways it is used: published as a static file, opened
// from disk, and served by the local engine (here with a stand-in for inference).
// It looks at what is really drawn, by counting colours in screenshots of the 3D view.
//
//   npm install --no-save playwright && npx playwright install chromium
//   node tests/browser/page.mjs
import assert from 'node:assert/strict';
import {spawn, execFileSync} from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {chromium} from 'playwright';

const root = path.resolve(import.meta.dirname, '..', '..');
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'w3d-browser-'));
const python = process.env.PYTHON || 'python3';
const fixture = name => path.join(work, name);
const children = [];

execFileSync(python, [path.join(root, 'tests', 'browser', 'fixtures.py'), work], {stdio: 'inherit'});

// The published site: index.html alone, as a static host serves it.
const site = http.createServer((request, response) => {
  if (request.url.split('?')[0] !== '/') return response.writeHead(404).end();
  response.writeHead(200, {'Content-Type': 'text/html; charset=utf-8'}).end(fs.readFileSync(path.join(root, 'index.html')));
});
await new Promise(resolve => site.listen(0, '127.0.0.1', resolve));
const published = `http://127.0.0.1:${site.address().port}/`;

// The local engine, real server and real page, with inference replaced by a copy of the torus.
const engine = await new Promise((resolve, reject) => {
  const child = spawn(python, [path.join(root, 'tests', 'browser', 'standin_engine.py'), fixture('torus.glb'), path.join(work, 'engine')], {stdio: ['ignore', 'pipe', 'inherit']});
  children.push(child);
  child.stdout.once('data', data => resolve(String(data).trim()));
  child.once('exit', code => reject(new Error('stand-in engine stopped: ' + code)));
});

const browser = await chromium.launch({headless: true, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']});

async function open(url, {withoutWebGL = false} = {}) {
  const context = await browser.newContext({acceptDownloads: true, viewport: {width: 1360, height: 900}});
  await context.addInitScript(() => {
    window.__violations = [];
    document.addEventListener('securitypolicyviolation', event => window.__violations.push(event.violatedDirective + ' ' + event.blockedURI));
  });
  if (withoutWebGL) await context.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (type, ...rest) { return type === 'webgl2' ? null : original.call(this, type, ...rest); };
  });
  const page = await context.newPage(), problems = [];
  page.on('pageerror', error => problems.push('pageerror ' + error.message));
  // Reading the canvas for a screenshot makes the software renderer log a notice; that is not the page's doing.
  page.on('console', message => { if (message.type() === 'error' && !message.text().includes('ReadPixels')) problems.push('console ' + message.text()); });
  await page.goto(url);
  const text = id => page.locator('#' + id).textContent();
  const until = (id, test) => page.waitForFunction(([id, source]) => new RegExp(source).test(document.getElementById(id).textContent), [id, test.source], {timeout: 60000});
  // Pixels of the 3D view that are not background, sorted by colour, with their average.
  const drawn = async () => {
    const shot = (await page.locator('#preview').screenshot()).toString('base64');
    return page.evaluate(async encoded => {
      const bitmap = await createImageBitmap(new Blob([Uint8Array.from(atob(encoded), c => c.charCodeAt(0))], {type: 'image/png'}));
      const canvas = new OffscreenCanvas(bitmap.width, bitmap.height), context = canvas.getContext('2d');
      context.drawImage(bitmap, 0, 0);
      const data = context.getImageData(0, 0, canvas.width, canvas.height).data, count = {pixels: 0, red: 0, green: 0, grey: 0, blue: 0};
      let r = 0, g = 0, b = 0;
      for (let i = 0; i < data.length; i += 4) {
        const [x, y, z] = [data[i], data[i + 1], data[i + 2]];
        // Background (17, 25, 35), the canvas border (53, 67, 84) and the blends between them.
        if (x < 60 && y < 75 && z < 92 && z > x && z - x < 40) continue;
        count.pixels++; r += x; g += y; b += z;
        if (x > y * 2 && x > z * 2 && x > 60) count.red++;
        else if (y > x * 2 && y > z * 1.5 && y > 60) count.green++;
        else if (Math.abs(x - y) < 12 && Math.abs(y - z) < 16 && x > 60) count.grey++;
        else if (z > x * 1.3 && z > 150) count.blue++;
      }
      const n = count.pixels || 1;
      return {...count, mean: [Math.round(r / n), Math.round(g / n), Math.round(b / n)], light: Math.round((r + g + b) / n)};
    }, shot);
  };
  const load = async name => {
    await page.setInputFiles('#glb', fixture(name));
    await page.waitForFunction(name => document.getElementById('previewStatus').textContent.startsWith(name), name, {timeout: 60000});
    await page.waitForTimeout(500);   // textures are decoded after the model appears
  };
  const save = async locator => {
    const [download] = await Promise.all([page.waitForEvent('download'), locator.click()]);
    return {name: download.suggestedFilename(), bytes: fs.readFileSync(await download.path())};
  };
  const clean = async label => {
    assert.deepEqual(await page.evaluate(() => window.__violations), [], label + ': Content-Security-Policy violations');
    assert.deepEqual(problems, [], label + ': page errors');
    await context.close();
  };
  return {page, text, until, drawn, load, save, clean};
}

async function inspection(label, url) {
  const {page, text, until, drawn, load, save, clean} = await open(url);
  assert.equal(await page.locator('#engineOn').isHidden(), true, 'no generation without the local engine');
  assert.equal(await page.locator('#prompt').isDisabled(), true, 'text to image is announced, not usable');

  // Source image check.
  await page.setInputFiles('#file', fixture('not-an-image.png'));
  await until('imageVerdict', /^Refusée/);
  await page.setInputFiles('#file', fixture('image.png'));
  await until('imageVerdict', /64 × 64/);

  // A model: checked, reported, drawn with its maps.
  await load('torus.glb');
  assert.equal(await text('glbVerdict'), 'Structure valide');
  assert.match(await text('previewStatus'), /25\s600 triangles dessinés, cartes appliquées : couleur, métal\/rugosité, normales\./);
  assert.match(await text('glbFacts'), /SHA-256 : [0-9a-f]{64}/);
  const rendering = await drawn();
  assert.ok(rendering.red > 3000 && rendering.green > 3000, 'the striped texture is drawn: ' + JSON.stringify(rendering));
  await page.click('[data-view=solid]');
  const shape = await drawn();
  assert.ok(shape.grey > 8000 && shape.red < 50 && shape.green < 50, 'shape display is plain grey: ' + JSON.stringify(shape));
  await page.click('[data-view=points]');
  const points = await drawn();
  assert.ok(points.blue > 1000 && points.red < 50, 'points display: ' + JSON.stringify(points));
  await page.click('[data-view=texture]');
  const colour = await drawn();
  assert.ok(colour.red > 3000 && colour.green > 3000);

  // Keyboard moves the view; reset brings back the same picture.
  await page.focus('#preview');
  for (let i = 0; i < 8; i++) await page.keyboard.press('ArrowUp');
  await page.keyboard.press('+');
  assert.notDeepEqual(await drawn(), colour);
  await page.click('#resetView');
  assert.deepEqual(await drawn(), colour);

  const report = JSON.parse((await save(page.locator('#reportLink'))).bytes);
  assert.equal(report.triangles, 25600);
  assert.equal(report.status, 'inspection-only');
  assert.equal(report.images.length, 3);
  assert.deepEqual(report.missing_uv, []);
  const texture = await save(page.locator('#maps a').first());
  assert.equal(texture.name, 'texture-000.png');
  assert.deepEqual([...texture.bytes.subarray(0, 4)], [0x89, 0x50, 0x4e, 0x47]);

  // Levels of detail made in the page.
  await page.click('#makeLods');
  await until('lodStatus', /^Niveaux créés/);
  const rows = await page.locator('#lods li span').allTextContents();
  assert.equal(rows.length, 4);
  assert.match(rows[1], /LOD1 · 50 % demandé → 12\s800 triangles \(50 %\)/);
  assert.match(rows[3], /LOD3 · 10 % demandé → 2\s560 triangles \(10 %\)/);
  const lightest = await save(page.locator('#lods li').nth(3).locator('a'));
  assert.equal(lightest.name, 'lod3.glb');
  fs.writeFileSync(fixture('lod3-' + label + '.glb'), lightest.bytes);
  const manifest = JSON.parse((await save(page.locator('#lodManifest'))).bytes);
  assert.equal(manifest.status, 'generated-not-certified');
  assert.deepEqual(manifest.levels.map(level => level.triangles), [12800, 6400, 2560]);
  assert.equal(manifest.levels[2].bytes, lightest.bytes.length);
  await page.locator('#lods li').nth(3).locator('button').click();
  assert.match(await text('previewStatus'), /LOD3\. 2\s560 triangles dessinés/);
  await page.waitForTimeout(500);
  const reduced = await drawn();
  assert.ok(reduced.red > 3000 && reduced.green > 3000, 'the reduced level keeps its texture: ' + JSON.stringify(reduced));
  assert.ok(Math.abs(reduced.pixels - colour.pixels) < colour.pixels * .05, 'and its silhouette');
  await page.locator('#lods li').nth(0).locator('button').click();
  assert.match(await text('previewStatus'), /original\. 25\s600 triangles dessinés/);

  // Dropping files anywhere; a refused file clears the view and everything derived from it.
  const drop = (name, type) => page.evaluate(({data, name, type}) => {
    const transfer = new DataTransfer();
    transfer.items.add(new File([Uint8Array.from(atob(data), c => c.charCodeAt(0))], name, {type}));
    for (const kind of ['dragenter', 'dragover', 'drop']) document.body.dispatchEvent(new DragEvent(kind, {dataTransfer: transfer, bubbles: true, cancelable: true}));
  }, {data: fs.readFileSync(fixture(name)).toString('base64'), name, type});
  await page.reload();
  await drop('plain.glb', 'model/gltf-binary');
  await until('previewStatus', /^plain\.glb — 2 triangles/);
  assert.equal(await page.locator('#lodPanel').isVisible(), false, 'two triangles: nothing to reduce');
  await drop('image.png', 'image/png');
  await until('imageVerdict', /64 × 64/);
  assert.equal(await page.evaluate(() => document.body.classList.contains('dropping')), false);
  await page.setInputFiles('#glb', fixture('not-an-image.png'));
  await until('glbVerdict', /^Refusé/);
  const cleared = await drawn();
  assert.ok(cleared.red + cleared.green + cleared.grey + cleared.blue < 50, 'a refused file leaves nothing on screen: ' + JSON.stringify(cleared));
  assert.equal(await page.locator('#reportLink').isHidden(), true);
  await clean(label);
  console.log('PASS', label, '— checks, displays, report, levels of detail, drag and drop');
}

// Each material feature against the same quad without it.
async function materials() {
  const {page, drawn, load, clean} = await open(published);
  const seen = {};
  for (const name of ['plain', 'emissive', 'metal', 'normal', 'occlusion', 'mask', 'mrmap', 'single-sided-back', 'double-sided-back']) {
    await load(name + '.glb');
    seen[name] = await drawn();
  }
  const plain = seen.plain, [r, g, b] = plain.mean, facts = JSON.stringify(seen);
  assert.ok(r > g && g > b && plain.pixels > 20000, 'plain quad is orange: ' + facts);
  assert.ok(seen.emissive.mean[2] > 200 && seen.emissive.mean[0] < 40, 'emissive map lights a black material blue: ' + facts);
  assert.ok(seen.metal.light < plain.light * .8, 'metal has no diffuse colour: ' + facts);
  assert.ok(Math.abs(seen.normal.light - plain.light) > 25, 'normal map changes the shading: ' + facts);
  assert.ok(seen.occlusion.light < plain.light - 8, 'occlusion darkens ambient light: ' + facts);
  assert.ok(seen.mask.pixels < plain.pixels * .6 && seen.mask.pixels > plain.pixels * .3, 'alpha mask cuts the transparent half: ' + facts);
  assert.ok(Math.abs(seen.mrmap.light - plain.light) < 6, 'metallic-roughness map overrides the factors: ' + facts);
  assert.ok(seen['single-sided-back'].pixels < 100, 'the back of a single-sided material is hidden: ' + facts);
  assert.ok(seen['double-sided-back'].pixels > 20000, 'the back of a double-sided material is drawn: ' + facts);
  await clean('materials');
  console.log('PASS materials — emission, metal, normals, occlusion, alpha mask, map over factors, face culling');
}

async function fallback() {
  const {text, drawn, load, clean} = await open(published, {withoutWebGL: true});
  await load('torus.glb');
  assert.match(await text('previewStatus'), /sommets affichés en nuage de points \(WebGL 2 indisponible\)/);
  assert.ok((await drawn()).blue > 1000);
  await clean('fallback');
  console.log('PASS fallback — point cloud without WebGL 2');
}

async function localEngine() {
  const bare = await open(engine.split('#')[0]);
  assert.match(await bare.text('engineNote'), /adresse complète/);
  assert.equal(await bare.page.locator('#engineOn').isHidden(), true, 'no key, no generation');
  await bare.clean('engine without key');

  const {page, text, until, drawn, save, clean} = await open(engine);
  await page.waitForFunction(() => !location.hash);
  assert.equal(new URL(page.url()).hash, '', 'the key leaves the address bar');
  assert.equal(await page.locator('#generate').isDisabled(), true);
  await page.setInputFiles('#file', fixture('not-an-image.png'));
  await until('imageVerdict', /^Refusée/);
  assert.equal(await page.locator('#generate').isDisabled(), true, 'a refused image cannot be sent');
  await page.setInputFiles('#file', fixture('image.png'));
  await page.click('#generate');
  await until('glbVerdict', /^Structure valide$/);
  assert.match(await text('previewStatus'), /^Tâche [0-9a-f]{8} — 25\s600 triangles/);
  await page.waitForTimeout(500);
  const result = await drawn();
  assert.ok(result.red > 3000 && result.green > 3000, JSON.stringify(result));
  const exported = await save(page.locator('#download'));
  assert.equal(exported.name, 'mesh.glb');
  assert.deepEqual(exported.bytes, fs.readFileSync(fixture('torus.glb')));
  // The page survives a reload in the same tab, and lists the job again.
  await page.reload();
  await page.waitForFunction(() => document.querySelectorAll('#jobs .job').length === 1);
  await clean('engine');
  console.log('PASS local engine — key handling, upload, job, result, export (inference replaced by a stand-in)');
}

try {
  await inspection('published', published);
  await inspection('from disk', pathToFileURL(path.join(root, 'index.html')).href);
  await materials();
  await fallback();
  await localEngine();
  // The level of detail saved by the browser passes the Python checks too.
  const verdict = execFileSync(python, ['-c', `import json,sys;sys.path.insert(0,${JSON.stringify(root)})
from warlike_i3d.triposr import validate_glb
from warlike_i3d.materials import inspect
e=validate_glb(sys.argv[1]);m=inspect(sys.argv[1]);print(json.dumps([e["triangles"],len(m["images"]),len(m["missing_uv"])]))`, fixture('lod3-published.glb')], {encoding: 'utf8'});
  assert.deepEqual(JSON.parse(verdict), [2560, 3, 0]);
  console.log('PASS the browser-made level of detail passes the Python checks');
} finally {
  await browser.close();
  site.close();
  for (const child of children) child.kill();
  fs.rmSync(work, {recursive: true, force: true});
}
