import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

// Read the SVG that the overview actually displays, including saved v1 outlines.
const read = file => readFileSync(new URL('../web/' + file, import.meta.url), 'utf8');
function element() {
  return {
    attrs: {}, children: [], setAttribute(k, v) { this.attrs[k] = v; },
    append(...children) { this.children.push(...children); }, addEventListener() {},
  };
}
const page = vm.createContext({window: {}, document: {createElementNS: element}});
for (const [, src] of read('analysis.html').matchAll(/src="([^"]*(?:face-contours|acne)\.js)(?:\?[^"]*)?"/g)) {
  vm.runInContext(read(src), page);
}

function draw(regions, hit = false) {
  const data = {version: 1, size: [200, 220], face_outline: [[0,0],[200,0],[200,220],[0,220]], regions};
  const before = JSON.stringify(data);
  let svg;
  page.window.SkinIsland.acne.renderMap({replaceChildren(node) { svg = node; }}, data);
  assert.equal(JSON.stringify(data), before, 'display must not overwrite measured geometry or spots');
  return Object.fromEntries(svg.children.slice(1).map(({attrs, children}) => {
    const layer = children.find(item => item.attrs['pointer-events'] === (hit ? 'fill' : 'none'));
    return [attrs['data-region'], layer?.attrs.d];
  }));
}
const area = (...outlines) => ({outlines, spots: [[35, 95]]});
const face = {
  forehead: area([[38, 15], [162, 15], [152, 48], [48, 48]]),
  nose: area([[100, 68], [115, 80], [118, 122], [100, 134], [82, 122], [85, 80]]),
  chin: area([[60, 165], [100, 177], [140, 165], [120, 203], [80, 203]]),
  right_cheek: area([[22, 77], [55, 88], [78, 79], [74, 132], [45, 151], [27, 120]]),
  // Reversed winding, different starting vertex and unequal vertex counts.
  left_cheek: area([[128, 133], [121, 77], [145, 85], [178, 77], [175, 102], [173, 121], [156, 151]]),
};
const coords = path => Array.from(path.matchAll(/(-?[\d.]+),(-?[\d.]+)/g), m => [+m[1], +m[2]]);

test('hit testing retains every original polygon vertex and cutout without smoothing', () => {
  const data = {...face, nose: area(...face.nose.outlines, [[97,98],[103,98],[103,107],[97,107]])};
  const hits = draw(data, true);
  for (const [key, region] of Object.entries(data)) {
    assert.ok(hits[key]);
    assert.deepEqual(coords(hits[key]), region.outlines.flat());
    assert.equal(hits[key].match(/Z/g).length, region.outlines.length);
    assert.doesNotMatch(hits[key], /Q|C/);
  }
});

test('five closed smooth outlines keep the original irregular chin and preserve inner loops', () => {
  const paths = draw(face);
  assert.equal(Object.keys(paths).length, 5);
  for (const d of Object.values(paths)) {
    assert.match(d, /^M.*[QC].*Z$/);
    assert.doesNotMatch(d, /NaN|Infinity/);
  }
  assert.ok(coords(paths.chin).some(([x,y]) => Math.abs(x - 100) < 5 && y < 180));
  const hole = [[94,99],[106,99],[106,107],[94,107]];
  const nested = draw({nose: area(hole, ...face.nose.outlines)});
  assert.equal(nested.nose.match(/Z/g).length, 2);
});

test('near-frontal cheeks agree after reflection about the face axis, even when tilted', () => {
  const turn = ([x,y]) => [0.96*x - 0.28*y + 34, 0.28*x + 0.96*y - 26];
  const untilt = ([x,y]) => [0.96*(x-34) + 0.28*(y+26), -0.28*(x-34) + 0.96*(y+26)];
  const tilted = Object.fromEntries(Object.entries(face).map(([name, r]) =>
    [name, area(r.outlines[0].map(turn))]));
  const d = draw(tilted);
  const left = coords(d.left_cheek).map(untilt);
  for (const [x,y] of coords(d.right_cheek).map(untilt)) {
    assert.ok(left.some(([u,v]) => Math.hypot(x + u - 200, y - v) < 0.15));
  }
});

test('a profile keeps the narrower cheek, missing and degenerate loops stay absent', () => {
  const narrow = area([[125, 73], [138, 88], [136, 130], [125, 135]]);
  const paths = draw({...face, left_cheek: narrow});
  assert.ok(coords(paths.left_cheek).every(([x]) => x >= 125 && x <= 138));
  const partial = draw({right_cheek: area([...face.right_cheek.outlines[0], [22,77], [22,77]]),
    nose: area([[1,1], [1,1], [1,1]])});
  assert.equal(partial.left_cheek, undefined);
  assert.equal(partial.nose, '');
  assert.doesNotMatch(partial.right_cheek, /NaN|Infinity/);
});

test('adjacent cheeks leave a visible boundary along the sides of the nose', () => {
  const paths = draw({...face,
    nose: area([[80,70], [120,70], [120,145], [80,145]]),
    right_cheek: area([[25,80], [80,80], [80,135], [25,135]]),
    left_cheek: area([[120,80], [175,80], [175,135], [120,135]])
  });
  assert.ok(coords(paths.right_cheek).every(([x]) => x < 80));
  assert.ok(coords(paths.left_cheek).every(([x]) => x > 120));
});
