// Runs the checks embedded in index.html, outside a browser, on the files given as arguments.
// Usage: node page_check.mjs index.html file… → one JSON verdict per file on stdout.
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const [page, ...files] = process.argv.slice(2);
const script = readFileSync(page, 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
const context = vm.createContext({TextDecoder});
const W3D = vm.runInContext(script + '\nW3D', context);
const verdicts = files.map(file => {
  const bytes = new Uint8Array(readFileSync(file));
  try {
    if (file.endsWith('.glb')) {
      const model = W3D.checkGlb(bytes);
      let pbr;
      try { pbr = W3D.inspectMaterials(model.doc, model.binary); }
      catch (error) { if (error.constructor.name !== 'Error') throw error; return {ok: true, materialsError: error.message, bytes: model.bytes, primitives: model.primitives, vertices: model.vertices, triangles: model.triangles, scene: {}}; }
      const drawn = W3D.scene(model);
      for (const draw of drawn.draws) if (draw.triangles) W3D.computeNormals(draw.positions, draw.indices).every(Number.isFinite) || (() => { throw new TypeError('normals'); })();
      const first = drawn.draws[0];
      const look = first && {maps: Object.fromEntries(Object.entries(first.maps).map(([name, map]) => [name, map && [map.image, map.set]])),
        factor: first.factor, metallic: first.metallic, roughness: first.roughness, emissiveFactor: first.emissiveFactor,
        normalScale: first.normalScale, occlusionStrength: first.occlusionStrength, alphaMode: first.alphaMode, alphaCutoff: first.alphaCutoff};
      const scene = {look, draws: drawn.draws.length, textured: drawn.draws.filter(draw => draw.image != null && draw.uvs).length,
        triangles: drawn.draws.reduce((sum, draw) => sum + (draw.triangles ? (draw.indices ? draw.indices.length : draw.positions.length / 3) / 3 : 0), 0), low: drawn.low, high: drawn.high};
      return {ok: true, scene, bytes: model.bytes, primitives: model.primitives, vertices: model.vertices, triangles: model.triangles,
        images: pbr.images.map(image => [image.ext, image.data.length]), materials: pbr.materials.length, missingUv: pbr.missingUv.length};
    }
    return {ok: true, ...W3D.checkImage(bytes, file)};
  } catch (error) {
    // Only refusals raised by the checks themselves count; anything else is a bug in the page.
    if (error.constructor.name !== 'Error') throw error;
    return {ok: false, error: error.message};
  }
});
console.log(JSON.stringify(verdicts));
