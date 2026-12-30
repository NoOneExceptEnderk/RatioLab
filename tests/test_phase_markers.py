# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Phase recesses are closed, subtractive features on the export copy."""
from collections import Counter
from math import dist, hypot, pi, sin
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cad_export
from geometry import generate
from phase_markers import for_part, with_recesses
import selected_export
from solid_geometry import point, signature
from stl_export import triangles


class PhaseMarkerTests(unittest.TestCase):
    def test_phase_line_spans_the_diameter_and_clears_the_bore(self):
        design = generate('parallel')
        marked = with_recesses(design, 'lines')
        for part, cut in zip(design.parts[:2], marked.parts[:2]):
            with self.subTest(part=part.name):
                mark = for_part(part)
                diameter = 2*max(hypot(x,y) for x,y in mark.cap.loops[0])
                preview = mark.preview(part)
                origin, axis = preview['origin'], preview['axis'][:3]
                self.assertEqual(origin, point(part, (0., 0.), mark.cap.z, 0.))
                left, right = mark.line_spans
                self.assertEqual(preview['ends'], (*left, *right))
                self.assertGreater(preview['dot'][3], 0.)
                self.assertLess(left[1], 0.)
                self.assertGreater(right[0], 0.)
                self.assertAlmostEqual(right[1]-left[0]+2*mark.line_width, .75*diameter)
                bore = max(hypot(x,y) for x,y in part.holes[0])
                self.assertGreater(min(-left[1], right[0])-mark.line_width, bore)
                projection = []
                for mouth in cut.end_recess['mouths']:
                    centroid = tuple(sum(coords)/len(coords) for coords in zip(*mouth))
                    along = sum((x-y)*u for x,y,u in zip(centroid,origin,axis))
                    self.assertLess(dist(centroid, tuple(y+along*u for y,u in zip(origin,axis))), 1e-7)
                    projection.extend(sum((x-y)*u for x,y,u in zip(p,origin,axis)) for p in mouth)
                self.assertGreater(min(map(abs, projection)), bore)
                self.assertAlmostEqual(max(projection)-min(projection), .75*diameter)

        rack = generate('rack').parts[1]
        mark = for_part(rack)
        x = [point[0] for point in mark.cap.loops[0]]
        self.assertEqual(mark.preview(rack)['axis'][:3], (1., 0., 0.))
        (lo, hi), = mark.line_spans
        self.assertAlmostEqual(hi-lo+2*mark.line_width, .75*(max(x)-min(x)))
        self.assertAlmostEqual(lo, -hi)

        ring = generate('internal').parts[1]
        mark = for_part(ring)
        diameter = 2*max(hypot(x,y) for x,y in mark.cap.loops[0])
        self.assertLess(sum(hi-lo+2*mark.line_width for lo,hi in mark.line_spans), .75*diameter)
        self.assertEqual(len(mark.line_spans), 2)

    def test_phase_line_is_continuous_at_the_center_of_a_solid_face(self):
        part = generate('spur', {'bore': 0}).parts[0]
        mark = for_part(part)
        (lo, hi), = mark.line_spans
        self.assertEqual(mark.line_origin, (0., 0.))
        self.assertLess(lo, 0.)
        self.assertAlmostEqual(lo, -hi)

    def test_independent_mark_options_keep_bounds_and_round_bore(self):
        design = generate('spur')
        part = design.parts[0]
        source = signature(part)
        mark = for_part(part)
        _, radius = mark.dot
        half_width = mark.line_width
        circle = 16*radius**2*sin(pi/16)*mark.depth
        slot = sum(2*(hi-lo)*half_width+12*half_width**2*sin(pi/12)
                   for lo,hi in mark.line_spans)*mark.depth
        self.assertIs(with_recesses(design, 'none'), design)

        for mode, expected in [('dimples', circle), ('lines', slot), ('both', circle+slot)]:
            with self.subTest(mode=mode):
                cut = with_recesses(design, mode).parts[0]
                result = signature(cut)
                self.assertAlmostEqual(source['volume_mm3']-result['volume_mm3'], expected, places=7)
                self.assertEqual((result['min'], result['max']), (source['min'], source['max']))
                count = {'dimples': 1, 'lines': len(mark.line_spans), 'both': 1+len(mark.line_spans)}
                self.assertEqual(len(cut.end_recess['mouths']), count[mode])
                stl_edges = Counter(tuple(sorted((start,end))) for a,b,c in triangles(cut)
                                    for start,end in ((a,b),(b,c),(c,a)))
                self.assertEqual(set(stl_edges.values()), {2})
                step, metadata = cad_export.document([cut])
                self.assertIn('CYLINDRICAL_SURFACE', step)
                self.assertEqual(metadata[0]['sampled_volume_mm3'], result['volume_mm3'])
        self.assertIsNone(part.end_recess)
        self.assertEqual(signature(part), source)

    def test_face_wheel_backing_cut_retains_explicit_tooth_mesh(self):
        design = generate('face')
        wheel = design.parts[1]
        mark = for_part(wheel)
        self.assertEqual(mark.cap.side, 0)
        cut = with_recesses(design, 'both').parts[1]
        preserved = [face for i, face in enumerate(wheel.mesh) if i not in mark.cap.mesh_faces]
        self.assertEqual(cut.mesh[:len(preserved)], preserved)
        self.assertLess(signature(cut)['volume_mm3'], signature(wheel)['volume_mm3'])
        self.assertGreater(sum(1 for _ in triangles(cut)), len(preserved))

    def test_selected_export_retains_source_index_and_rejects_ineligible_selection(self):
        design = generate('parallel')
        with TemporaryDirectory() as tmp:
            target = Path(tmp)/'wheel'
            selected_export.export(design, [1], 'step', target, phase_marks='dimples')
            files = list((target/'step-parts').iterdir())
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].name.startswith('002-'))
            unsupported = Path(tmp)/'support'
            with self.assertRaisesRegex(ValueError, 'no suitable flat face'):
                selected_export.export(design, [2], 'step', unsupported, phase_marks='lines')
            self.assertFalse(unsupported.exists())
