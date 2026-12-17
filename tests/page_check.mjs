// Runs the checks embedded in index.html, outside a browser, on the files given as arguments.
// Usage: node page_check.mjs index.html file… → one JSON verdict per file on stdout.
import {readFileSync, writeFileSync} from 'node:fs';
import vm from 'node:vm';

const [page, ...files] = process.argv.slice(2);
// LOD mode: node page_check.mjs index.html --lod <ratio> <out.glb> <in.glb> → writes the reduced GLB.
const lod = files[0] === '--lod' ? files.splice(0, 3).slice(1) : null;
const script = readFileSync(page, 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
const context = vm.createContext({TextDecoder, TextEncoder});
const W3D = vm.runInContext(script + '\nW3D', context);
if (lod) {
  try {
    const result = W3D.buildLod(W3D.checkGlb(new Uint8Array(readFileSync(files[0]))), Number(lod[0]), ...(process.env.W3D_LOD_TOLERANCE ? [Number(process.env.W3D_LOD_TOLERANCE)] : []));
    writeFileSync(lod[1], result.bytes);
    console.log(JSON.stringify({ok: true, triangles: result.triangles, sourceTriangles: result.sourceTriangles, error: result.error}));
  } catch (error) {
    if (error.constructor.name !== 'Error') throw error;
    console.log(JSON.stringify({ok: false, error: error.message}));
  }
  process.exit(0);
}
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
      const look = first && {maps: Object.fromEntries(Object.entries(first.maps).map(([name, map]) => [name, map && [map.image, map.set]])), sampling: first.maps.base && [first.maps.base.wrapS, first.maps.base.wrapT, first.maps.base.nearest],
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
