/* Display geometry only. Keep the measured outlines, spot positions and crop bounds intact. */
(function () {
  'use strict';

  const count = 36;
  const clamp = value => Math.min(1, Math.max(0, value));
  const mix = ([x, y], [u, v], t) => [x + (u - x) * t, y + (v - y) * t];

  // Saved contours follow the pixel mask. Spacing samples by arc length keeps
  // clusters of raster stair steps from pulling the curve to one side.
  function ring(vertices) {
    if (!Array.isArray(vertices) || vertices.length < 3) return null;
    let area = 0, cx = 0, cy = 0, perimeter = 0;
    const edges = [];
    for (let i = 0; i < vertices.length; i++) {
      const a = vertices[i], b = vertices[(i + 1) % vertices.length];
      const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (!length) continue;
      const cross = a[0] * b[1] - a[1] * b[0];
      area += cross;
      cx += (a[0] + b[0]) * cross;
      cy += (a[1] + b[1]) * cross;
      edges.push({a, b, start: perimeter, length});
      perimeter += length;
    }
    if (Math.abs(area) < 1 || !Number.isFinite(perimeter)) return null;
    let edge = 0;
    const points = Array.from({length: count}, (_, i) => {
      const distance = i * perimeter / count;
      while (edge + 1 < edges.length && edges[edge + 1].start <= distance) edge++;
      const {a, b, start, length} = edges[edge];
      return mix(a, b, (distance - start) / length);
    });
    if (area < 0) points.reverse();
    return {center: [cx / (3 * area), cy / (3 * area)], area: Math.abs(area), points};
  }

  function balance(regions) {
    const {forehead, chin, nose, left_cheek: left, right_cheek: right} = regions;
    if (!forehead || !chin || !nose || !left || !right) return;

    // The face may be tilted or off-center. Reflect through the forehead/chin
    // axis, fading out the correction for unequal projected areas and head turns.
    const [x, y] = forehead.center;
    const dx = chin.center[0] - x, dy = chin.center[1] - y;
    const span = Math.hypot(dx, dy);
    if (!span) return;
    const nx = dy / span, ny = -dx / span;
    const offset = ([u, v]) => (u - x) * nx + (v - y) * ny;
    if (offset(left.center) * offset(right.center) >= 0) return;
    const ratio = Math.min(left.area, right.area) / Math.max(left.area, right.area);
    const strength = clamp((ratio - .60) / .20) * clamp((.065 - Math.abs(offset(nose.center)) / span) / .04);
    if (!strength) return;

    function mirror(point) {
      const d = 2 * offset(point);
      return [point[0] - nx * d, point[1] - ny * d];
    }

    // Reflection reverses winding. Find the cyclic alignment that best matches
    // the two rings, even if the stored contours start at different vertices.
    function pair(a, b) {
      const reflected = b.points.map(mirror);
      let best = Infinity, phase = 0;
      for (let start = 0; start < count; start++) {
        let cost = 0;
        for (let i = 0; i < count; i++) {
          const [u, v] = reflected[(start - i + count) % count];
          const [px, py] = a.points[i];
          cost += (u - px) ** 2 + (v - py) ** 2;
        }
        if (cost < best) { best = cost; phase = start; }
      }
      const adjust = (point, target) => {
        const distance = Math.hypot(target[0] - point[0], target[1] - point[1]);
        return mix(point, target, strength * Math.min(.5, span * .032 / (distance || 1)));
      };
      const first = a.points, second = b.points;
      a.points = first.map((p, i) => adjust(p, reflected[(phase - i + count) % count]));
      if (a !== b) {
        b.points = second.map((p, i) => adjust(p, mirror(first[(phase - i + count) % count])));
      }
    }
    pair(left, right);
    for (const region of [forehead, nose, chin]) pair(region, region);
  }

  // The nose owns the shared mask edge. Leave room for both SVG strokes when
  // rounding the two contours independently, moving only nearby cheek points.
  function separateCheeks({nose, left_cheek, right_cheek}) {
    if (!nose) return;
    const gap = .016 * Math.sqrt(nose.area);
    for (const cheek of [left_cheek, right_cheek]) {
      if (!cheek) continue;
      cheek.points = cheek.points.map(([x, y]) => {
        let closest = 3 * gap, point = [x, y];
        for (let i = 0; i < count; i++) {
          const [u, v] = nose.points[i], [a, b] = nose.points[(i + 1) % count];
          const dx = a - u, dy = b - v, length = Math.hypot(dx, dy);
          if (!length) continue;
          const t = clamp(((x - u) * dx + (y - v) * dy) / (length * length));
          const px = u + t * dx, py = v + t * dy;
          const distance = Math.hypot(x - px, y - py);
          if (distance >= closest) continue;
          closest = distance;
          const outside = (x - px) * dy - (y - py) * dx;
          point = outside > 0 && distance >= gap ? [x, y] : [px + gap * dy / length, py - gap * dx / length];
        }
        return point;
      });
    }
  }

  // Adjacent quadratic Béziers share a midpoint and tangent, including the seam.
  function curve({points}) {
    const coord = ([x, y]) => x.toFixed(2) + ',' + y.toFixed(2);
    let d = 'M' + coord(mix(points[count - 1], points[0], .5));
    for (let i = 0; i < count; i++) {
      d += 'Q' + coord(points[i]) + ' ' + coord(mix(points[i], points[(i + 1) % count], .5));
    }
    return d + 'Z';
  }

  function polygons(loops) {
    return loops.filter(loop => loop.length > 2)
      .map(loop => 'M' + loop.map(point => point.join(',')).join('L') + 'Z').join(' ');
  }

  function svgNode(name, attributes) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', name);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    return node;
  }

  function faceContours(geometry) {
    const rings = Object.entries(geometry.regions).map(([key, area]) => [
      key, area.outlines.map(ring).filter(Boolean).sort((a, b) => b.area - a.area)
    ]);
    const main = Object.fromEntries(rings.map(([key, loops]) => [key, loops[0]]));
    balance(main);
    separateCheeks(main);
    const paths = Object.fromEntries(rings.map(([key, loops]) => [key, loops.map(curve).join(' ')]));
    function zone(key, attributes) {
      const group = svgNode('g', attributes);
      // Only the unmodified mask polygons receive pointer events, even where
      // the painted curve rounds off a corner or reaches past a measured edge.
      group.append(
        svgNode('path', { d: paths[key], 'fill-rule': 'evenodd', 'pointer-events': 'none',
          'vector-effect': 'non-scaling-stroke' }),
        svgNode('path', { d: polygons(geometry.regions[key].outlines), class: 'region-hit',
          'fill-rule': 'evenodd', stroke: 'none', fill: 'transparent', 'pointer-events': 'fill' })
      );
      return group;
    }
    return {paths, zone, face: polygons([geometry.face_outline || []])};
  }

  window.SkinIsland = window.SkinIsland || {};
  window.SkinIsland.faceContours = faceContours;
})();
