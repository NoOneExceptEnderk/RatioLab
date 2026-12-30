# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Generator-backed search with brute-force enumeration and shared-surface bounds oracles."""
from copy import deepcopy
from itertools import product
from math import inf
from threading import Event
import unittest
from unittest.mock import patch
from time import sleep
from geometry import generate, defaults
from kinematics import options
from solid_geometry import faces
from combination_search import Settings, search, parse_grid, nominal_bounds


class CombinationSearchTests(unittest.TestCase):
    def brute(self, family, base, axes, settings):
        """No estimator or search matches() call: generate every combination."""
        found = set()
        for numbers in product(*axes.values()):
            values = dict(base, **dict(zip(axes, numbers)))
            try:
                d = generate(family, values)
                if any(d.values.get(k) != v for k, v in base.items() if k not in axes):
                    continue
                if any(d.values.get(k) != v for k, v in zip(axes, numbers)):
                    continue
                i = d.analysis['signed_ratio']
                if settings.direction == 'same' and i <= 0 or settings.direction == 'opposite' and i >= 0:
                    continue
                if abs(abs(i)-settings.target)/settings.target*100 > settings.tolerance_percent+1e-10:
                    continue
                # Read every real shared surface facet; no nominal_bounds().
                vertices = [q for p in d.parts for face in faces(p) for loop in face for q in loop]
                xyz = tuple(max(p[k] for p in vertices)-min(p[k] for p in vertices) for k in range(3))
                if any(a > b for a, b in zip(xyz, settings.max_xyz)):
                    continue
                found.add(tuple(d.values[k] for k in axes))
            except ValueError:
                pass
        return found

    def assert_domain(self, family, supplied, axes, target, direction='either', tolerance=30):
        base = generate(family, supplied).values
        settings = Settings(target=target, tolerance_percent=tolerance, direction=direction, max_results=500, max_seconds=120)
        before = deepcopy((base, axes))
        r = search(family, base, axes, settings)
        self.assertTrue(r.complete, r.text())
        self.assertEqual({tuple(p.values[k] for k in axes) for p in r.proposals}, self.brute(family, base, axes, settings))
        self.assertEqual((base, axes), before)
        self.assertEqual(r.proposals, sorted(r.proposals, key=lambda p:p.sort_key))
        for p in r.proposals:
            self.assertEqual(p.ratio, generate(family, p.values).analysis['signed_ratio'])
            self.assertTrue(all(p.values[k] == v for k, v in base.items() if k not in axes))
        return r

    def test_parallel_internal_bruteforce_direction_reverse_and_locks(self):
        for family in ('parallel', 'internal'):
            for scheme in options(family):
                for direction in ('either', 'same', 'opposite'):
                    self.assert_domain(family, {'io_scheme':scheme}, {'pinion': (20,22), 'wheel': (58,60,66)}, 3 if scheme == 'forward' else 1/3, direction)

    def test_all_coaxial_io_schemes_and_both_worm_hands(self):
        for family, axes in (('planetary', {'sun':(18,21), 'planet':(18,21)}), ('cycloidal', {'pins':(15,16)}), ('harmonic', {'teeth':(58,60)})):
            for scheme in options(family):
                base = generate(family, {'io_scheme':scheme})
                self.assert_domain(family, base.values, axes, abs(base.analysis['signed_ratio']), tolerance=15)
        for hand in (-1,1):
            for scheme in options('worm'):
                d = generate('worm', {'worm_hand':hand, 'io_scheme':scheme})
                self.assert_domain('worm', d.values, {'teeth':(28,30), 'starts':(1,2)}, abs(d.analysis['signed_ratio']), tolerance=10)

    def test_two_stages_mixed_connections_and_variants_fixed(self):
        for variant in ('two_stage', 'two_stage_double'):
            supplied = dict(variant=variant, io_scheme='ring_sun_carrier', io_scheme2='carrier_ring_sun')
            d = generate('planetary', supplied)
            r = self.assert_domain('planetary', d.values, {'sun':(18,21), 'planet':(18,), 'sun2':(18,), 'planet2':(18,21)}, abs(d.analysis['signed_ratio']), tolerance=25)
            self.assertTrue(r.proposals)
            for p in r.proposals:
                self.assertEqual(p.values['io_scheme2'], supplied['io_scheme2'])
                self.assertEqual(p.values['variant'], variant)

    def test_true_nominal_bounds_include_all_facets_and_boundary(self):
        for family in ('parallel','internal','planetary','cycloidal','harmonic','worm'):
            with self.subTest(family=family):
                d = generate(family)
                vertices = [q for p in d.parts for face in faces(p) for loop in face for q in loop]
                expected = (tuple(min(p[k] for p in vertices) for k in range(3)), tuple(max(p[k] for p in vertices) for k in range(3)))
                self.assertEqual(nominal_bounds(d), expected)
                xyz = tuple(b-a for a,b in zip(*expected))
                good = search(family, d.values, {}, Settings(target=abs(d.analysis['signed_ratio']), tolerance_percent=0, max_xyz=xyz))
                self.assertEqual(len(good.proposals),1)
                bad = search(family, d.values, {}, Settings(target=abs(d.analysis['signed_ratio']), max_xyz=(xyz[0]-1e-8,xyz[1],xyz[2])))
                self.assertFalse(bad.proposals)

    def test_locked_automatic_dimensions_are_never_silently_changed(self):
        # Gear-seat bearing mode raises a too-small width. Enumerating width=2
        # must not silently return width=8 outside that enumerated value.
        d = generate('planetary', {'bearing_mode':'gear', 'bearing':'626'})
        r = search('planetary',d.values,{'width':(2,10)},Settings(target=4,tolerance_percent=0))
        self.assertEqual([p.values['width'] for p in r.proposals],[10])
        self.assertEqual(r.rejected,1)
        self.assertTrue(all(p.values['bearing_mode']=='gear' and p.values['bearing']=='626' for p in r.proposals))
        # A smaller module cannot silently change the locked bore to fit.
        d = generate('parallel')
        r = search('parallel',d.values,{'module':(.1,2)},Settings(target=3,tolerance_percent=0))
        self.assertTrue(all(p.values['bore'] == d.values['bore'] for p in r.proposals))
        self.assertTrue(r.rejected)
        # Odd strain-wave counts are rejected by generate, despite their ratio.
        d = generate('harmonic')
        r = search('harmonic',d.values,{'teeth':(59,60)},Settings(target=30,tolerance_percent=10))
        self.assertEqual([p.values['teeth'] for p in r.proposals],[60])
        self.assertEqual(r.rejected,1)

    def test_finite_budgets_cancel_no_results_and_retention(self):
        d = generate('parallel')
        axes = {'pinion':tuple(range(18,24)), 'wheel':tuple(range(55,66))}
        r = search('parallel',d.values,axes,Settings(target=3,tolerance_percent=20,max_candidates=8,max_results=2))
        self.assertFalse(r.complete);self.assertEqual(r.visited,8);self.assertIn('candidate',r.reason);self.assertLessEqual(len(r.proposals),2)
        event=Event();event.set()
        r = search('parallel',d.values,axes,Settings(),event)
        self.assertEqual(r.visited,0);self.assertEqual(r.reason,'cancelled')
        r = search('parallel',d.values,axes,Settings(target=1e308,tolerance_percent=50))
        self.assertTrue(r.complete);self.assertFalse(r.proposals);self.assertEqual(r.generated,0)
        self.assertIn('No results',r.text())
        event=Event()
        def progress(*_):event.set()
        r = search('parallel',d.values,axes,Settings(),event,progress)
        self.assertFalse(r.complete);self.assertEqual(r.reason,'cancelled')
        r = search('parallel',d.values,axes,Settings(max_seconds=1e-12))
        self.assertFalse(r.complete);self.assertEqual(r.reason,'time budget reached')
        updates=[]
        r=search('parallel',d.values,{'module':(2,2.1)},Settings(target=3,tolerance_percent=0),progress=lambda message,fraction:updates.append(message))
        self.assertEqual(r.generated,2);self.assertTrue(any('2 generated' in message for message in updates))

    def test_preparation_counts_toward_time_and_precancel_skips_generation(self):
        d=generate('parallel');real=generate
        def delayed(*args,**kwargs):
            sleep(.02)
            return real(*args,**kwargs)
        with patch('combination_search.generate',delayed):
            r=search('parallel',d.values,{},Settings(max_seconds=.001))
        self.assertFalse(r.complete);self.assertEqual(r.generated,0);self.assertEqual(r.visited,0)
        self.assertGreaterEqual(r.elapsed,.02);self.assertEqual(r.reason,'time budget reached')
        event=Event();event.set()
        with patch('combination_search.generate',side_effect=AssertionError('precancel must skip generation')):
            r=search('parallel',d.values,{},Settings(),event)
        self.assertEqual(r.visited,0);self.assertEqual(r.reason,'cancelled')

    def test_wolfrom_grid_uses_generated_assembly_and_rejects_singular_counts(self):
        # 18/72/162, 59/135 teeth gives i=600. With a 60-tooth
        # second rim the same output ring instead gives a stationary output.
        design = generate('wolfrom')
        for variant in ('spur', 'helical', 'double'):
            with self.subTest(variant=variant):
                d = generate('wolfrom', dict(design.values, variant=variant))
                r = search('wolfrom', d.values, {'planet2': (59, 60)},
                           Settings(target=600, tolerance_percent=0))
                self.assertTrue(r.complete)
                self.assertEqual([p.ratio for p in r.proposals], [600])
                self.assertEqual(r.generated, 1)
                self.assertEqual(r.proposals[0].values['planet2'], 59)
                self.assertEqual(generate('wolfrom', r.proposals[0].values).values, r.proposals[0].values)

    def test_quick_planetary_guide_and_radial_envelope_oracle(self):
        from math import hypot
        from quick_combination_search import parse_ratio, quick_search
        base = generate('planetary').values
        settings = Settings(target=parse_ratio('5:1')[0])
        result = quick_search('planetary', base, ['spur'], {}, settings, 165.4)
        proposal = result.proposals[0]
        self.assertEqual((proposal.ratio, proposal.values['sun'], proposal.values['planet']), (5, 18, 27))
        d = generate('planetary', proposal.values)
        actual = 2*max(hypot(x, y) for p in d.parts for f in faces(p) for loop in f for x, y, _ in loop)
        self.assertAlmostEqual(proposal.comparison['diameter_mm'], actual)
        self.assertAlmostEqual(actual, 165.4)
        self.assertAlmostEqual(proposal.xyz[2], 39.2)
        smaller = quick_search('planetary', base, ['spur'], {}, settings, 165)
        self.assertTrue(smaller.complete)
        self.assertFalse(smaller.proposals)
        self.assertGreater(smaller.exclusions['size limits'], 0)

    def test_quick_construction_changes_are_regenerated(self):
        from quick_combination_search import quick_search
        base = generate('planetary').values
        with self.assertRaisesRegex(ValueError, 'supported construction'):
            quick_search('planetary', base, ['two_stage'], {}, Settings(target=20))
        r = quick_search('planetary', base, ['double'], dict(bearing_mode='gear', bearing='626',
                                                            output_shaft_profile='d_shaft'),
                         Settings(target=5, max_candidates=4))
        p = r.proposals[0]
        d = generate('planetary', p.values)
        self.assertEqual(p.ratio, 5)
        self.assertEqual(p.values['variant'], 'double')
        self.assertTrue(any(part.catalog_code == '626' for part in d.parts))
        self.assertEqual(p.values['output_shaft_profile'], 'd_shaft')
        self.assertEqual(set(('variant', 'bearing_mode', 'output_shaft_profile')) - p.changes.keys(), set())

    def test_compact_quick_search_fits_parallel_limit_and_preserves_bore(self):
        from math import prod
        from precise_numbers import SOURCE_KEY
        from quick_combination_search import quick_search
        base = generate('parallel', {'bore': '6.0000000000000001'}).values
        before = deepcopy(base)
        params = dict(target=2.95, direction='opposite', max_xyz=(150, 112, 1000), max_candidates=40, max_seconds=30)
        fixed = quick_search('parallel', base, ['spur'], {}, Settings(**params))
        # The former 24-pair shortlist missed this valid fixed-module pair.
        reference = generate('parallel', dict(base, pinion=18, wheel=53))
        p = next(p for p in fixed.proposals if (p.values['pinion'], p.values['wheel']) == (18, 53))
        self.assertEqual((p.minimum, p.maximum), nominal_bounds(reference))
        self.assertEqual(p.ratio, -53/18)
        self.assertEqual(p.changes.keys(), {'pinion', 'wheel'})
        self.assertLessEqual(p.xyz[0], 150)
        self.assertLessEqual(p.xyz[1], 112)
        result = quick_search('parallel', base, ['spur'], {}, Settings(**params, ranking='compact'))
        self.assertEqual(result.visited, 40)
        self.assertFalse(result.complete)
        self.assertTrue(result.proposals)
        volumes = []
        for p in result.proposals:
            design = generate('parallel', p.values)
            self.assertEqual((p.minimum, p.maximum), nominal_bounds(design))
            self.assertEqual(p.ratio, design.analysis['signed_ratio'])
            self.assertLess(p.ratio, 0)
            self.assertLessEqual(abs(abs(p.ratio)-2.95)/2.95, .01)
            self.assertLessEqual(p.xyz[0], 150)
            self.assertLessEqual(p.xyz[1], 112)
            self.assertEqual(p.values[SOURCE_KEY]['bore'], before[SOURCE_KEY]['bore'])
            volumes.append(prod(p.xyz))
        self.assertEqual(volumes, sorted(volumes))
        best = result.proposals[0]
        self.assertLess(best.values['module'], before['module'])
        self.assertLess(best.values['width'], before['width'])
        self.assertEqual(base, before)

    def test_cycloidal_25_to_1_fits_50_mm_with_fixed_mounts_and_clearance(self):
        from combination_search import nominal_diameter
        from quick_combination_search import quick_search
        base = generate('cycloidal').values
        fixed = quick_search('cycloidal', base, ['single'], {}, Settings(target=25), max_diameter=50)
        self.assertFalse(fixed.proposals)
        for variant in ('single', 'dual'):
            result = quick_search('cycloidal', base, [variant], {}, Settings(
                target=25, direction='opposite', tolerance_percent=0, ranking='compact', max_candidates=80,
                max_results=12), max_diameter=50)
            self.assertTrue(result.complete)
            self.assertTrue(result.proposals, variant)
            self.assertTrue(any(abs(p.comparison['diameter_mm']-50) < 1e-8 for p in result.proposals))
            best = result.proposals[0]
            self.assertLess(best.comparison['diameter_mm'], 50)
            self.assertAlmostEqual(best.comparison['diameter_mm'], 38)
            self.assertTrue({'pins', 'radius', 'eccentric', 'pin_radius', 'output_radius', 'width'} <= best.changes.keys())
            for p in result.proposals:
                d = generate('cycloidal', p.values)
                self.assertEqual((p.ratio, d.analysis['signed_ratio'], p.values['pins']), (-25, -25, 26))
                self.assertAlmostEqual(p.comparison['diameter_mm'], nominal_diameter(d))
                self.assertLessEqual(p.comparison['diameter_mm'], 50+1e-9)
                for key in ('input_shaft', 'output_shaft', 'bore', 'clearance', 'output_clearance', 'housing_wall'):
                    self.assertEqual(p.values[key], base[key])

    def test_cycloidal_catalog_roller_is_fixed_even_when_compact_layout_changes(self):
        from combination_search import variables
        from quick_combination_search import quick_search
        base = generate('cycloidal', {'ring_roller_bearing': '692', 'pin_radius': 3.125}).values
        self.assertNotIn('pin_radius', {s[0] for s in variables('cycloidal', base)})
        ring_output = generate('cycloidal', dict(base, io_scheme='eccentric_ring_output')).values
        self.assertIn('pin_radius', {s[0] for s in variables('cycloidal', ring_output)})
        result = quick_search('cycloidal', base, ['single'], {}, Settings(target=25, ranking='compact'))
        self.assertTrue(result.proposals)
        for p in result.proposals:
            self.assertEqual(p.values['ring_roller_bearing'], '692')
            self.assertEqual(p.values['pin_radius'], 3.125)
            self.assertEqual(p.ratio, -25)

    def test_cycloidal_advanced_tries_target_count_first_and_respects_a_custom_range(self):
        from combination_search import suggested_range, variables
        base = generate('cycloidal').values
        spec = next(s for s in variables('cycloidal', base) if s[0] == 'pins')
        low, high, step = suggested_range(spec, base['pins'])
        self.assertEqual((low, high, step), (6, 60, 1))
        settings = Settings(target=25, ranking='compact', max_candidates=1)
        result = search('cycloidal', base, {'width': (4, 8), 'pins': tuple(range(low, high+1, step))}, settings)
        self.assertEqual(result.visited, 1)
        self.assertEqual(result.proposals[0].values['pins'], 26)
        self.assertEqual(result.proposals[0].values['width'], 4)
        restricted = search('cycloidal', base, {'pins': (15, 16)}, settings)
        self.assertFalse(restricted.proposals)

    def test_multistage_profile_sampling_and_individual_advanced_locks(self):
        from combination_planner import Domain, planned_candidates
        from combination_search import dimension_profiles
        base = generate('parallel', {'variant': 'three_stage_helical', 'center_extra2': .5}).values
        profiles = dimension_profiles('parallel', base)
        widths = ('width', 'width2', 'width3')
        for k in ('module2', 'module3', *widths, 'pressure2', 'center_extra2', 'profile_shift3', 'helix3', 'layout_angle2'):
            self.assertTrue(any(k in p and p[k] != base[k] for p in profiles), k)
        for stage in (2, 3):
            self.assertTrue(any(set(p) == {f'width{stage}', f'module{stage}'} for p in profiles))
        # Each tooth set visits every dimension sample once, even with only one row.
        for n in (1, 3):
            domain = Domain(base, {'pinion': range(base['pinion'], base['pinion']+n)}, profiles)
            settings = Settings(target=36, tolerance_percent=20, ranking='compact')
            candidates = list(planned_candidates('parallel', [domain], settings, lambda _: (),
                                                 lambda: None, lambda count: self.assertEqual(count, 0)))
            self.assertEqual(len(candidates), len(profiles)*n)
            self.assertEqual(len({tuple(sorted(v.items())) for v in candidates}), len(candidates))
        target = abs(generate('parallel', base).analysis['signed_ratio'])
        result = search('parallel', base, {'width3': (8, 10)}, Settings(target=target, ranking='compact'))
        self.assertEqual([p.values['width3'] for p in result.proposals], [8, 10])
        self.assertTrue(all(p.changes.keys() <= {'width3'} for p in result.proposals))

    def test_advanced_rare_pair_with_twelve_trials_and_exact_coverage(self):
        from fractions import Fraction
        base = generate('parallel', {'bore': '6.0000000000000001'}).values
        axes = dict(width=(10, 7, 5), pinion=tuple(range(12, 81)),
                    wheel=tuple(range(22, 170)), module=(1, 1.5, 2))
        options = dict(target=73/29, direction='opposite', tolerance_percent=0,
                       max_xyz=(160, 120, 30), ranking='compact')
        pairs = [(p,w) for p,w in product(axes['pinion'], axes['wheel']) if Fraction(w,p) == Fraction(73,29)]
        self.assertEqual(pairs, [(29,73), (58,146)])
        result = search('parallel', base, axes, Settings(**options, max_candidates=12))
        self.assertEqual((result.total, result.pruned, result.generated), (91908, 91890, 12))
        self.assertFalse(result.complete)
        self.assertEqual((result.proposals[0].values['pinion'], result.proposals[0].values['wheel']), pairs[0])
        # Reordering the form or the same custom lists must not spend a short budget differently.
        reordered = {k: tuple(reversed(v)) for k,v in reversed(axes.items())}
        repeat = search('parallel', base, reordered, Settings(**options, max_candidates=12))
        self.assertEqual(repeat.proposals, result.proposals)
        full = search('parallel', base, axes, Settings(**options, max_candidates=18))
        self.assertTrue(full.complete)
        self.assertEqual(full.pruned + full.generated, full.total)
        expected = set()
        for p, w in pairs:
            small = dict(axes, pinion=(p,), wheel=(w,))
            expected.update(self.brute('parallel', base, small, full.settings))
        self.assertEqual({tuple(p.values[k] for k in axes) for p in full.proposals}, expected)

    def test_advanced_three_stages_match_exact_fraction_counts_in_both_directions(self):
        from fractions import Fraction
        axes = dict(wheel3=(60,66), pinion2=(18,20), wheel=(54,60), pinion3=(20,22),
                    wheel2=(72,80), pinion=(18,20), width=(6,10))
        for scheme in ('forward','reverse'):
            base = generate('parallel', {'variant':'three_stage','io_scheme':scheme}).values
            target = Fraction(36) if scheme == 'forward' else Fraction(1,36)
            r = search('parallel', base, axes, Settings(target=float(target), direction='opposite',
                                                        tolerance_percent=0, max_results=500))
            exact = set()
            for values in product(*axes.values()):
                v = dict(zip(axes, values))
                magnitude = Fraction(v['wheel']*v['wheel2']*v['wheel3'], v['pinion']*v['pinion2']*v['pinion3'])
                if (magnitude if scheme == 'forward' else 1/magnitude) == target:
                    exact.add(values)
            self.assertTrue(r.complete)
            self.assertEqual(r.generated, len(exact))
            self.assertEqual(r.pruned, r.total-len(exact))
            self.assertEqual({tuple(p.values[k] for k in axes) for p in r.proposals}, exact)
            self.assertTrue(all(p.ratio < 0 for p in r.proposals))

    def test_same_settings_and_domains_give_same_easy_and_advanced_proposals(self):
        from combination_search import variables
        from quick_combination_search import quick_search
        base = generate('parallel', {'bore':'6.0000000000000001'}).values
        axes = {k: range(lo, hi+1) for k, _, _, lo, hi, _ in variables('parallel', base)
                if k in ('pinion', 'wheel')}
        for target, budget in ((73/29, 2), (2.95, 12)):
            settings = Settings(target=target, direction='opposite', max_candidates=budget,
                                tolerance_percent=0 if budget == 2 else 1, max_xyz=(300, 200, 30))
            easy = quick_search('parallel', base, ['spur'], {}, settings)
            advanced = search('parallel', base, axes, settings)
            self.assertTrue(advanced.proposals)
            self.assertEqual((easy.proposals, easy.pruned, easy.generated, easy.complete),
                             (advanced.proposals, advanced.pruned, advanced.generated, advanced.complete))

    def test_large_cartesian_dimension_grid_is_lazy_and_planning_can_stop(self):
        from itertools import islice
        from combination_planner import DimensionGrid
        axes = {k: range(1000) for k in 'abcdefgh'}
        grid = DimensionGrid(axes)
        samples = list(islice(grid.samples(dict.fromkeys(axes, 500)), 30))
        self.assertEqual(grid.size, 10**24)
        self.assertEqual(len({tuple(s.values()) for s in samples}), 30)
        self.assertGreater(len({s['a'] for s in samples}), 10)
        small = DimensionGrid({'b': (7, 1, 9), 'a': (15, 10, 25, 20)})
        points = list(small.samples({'a': 20, 'b': 7}, [{'a': 18}, {'a': 100}]))
        self.assertCountEqual([(p['a'], p['b']) for p in points], product((10,15,20,25),(1,7,9)))
        class StopDuringIndex:
            checks = 0
            def is_set(self):
                self.checks += 1
                return self.checks >= 9
        base = generate('parallel', {'variant':'three_stage'}).values
        large = {k: range(12,101) if k.startswith('pinion') else range(22,201)
                 for k in ('pinion','wheel','pinion2','wheel2','pinion3','wheel3')}
        r = search('parallel', base, large, Settings(target=36), cancel=StopDuringIndex())
        self.assertEqual((r.reason,r.generated,r.complete), ('cancelled',0,False))

    def test_planet_phasing_uses_the_selected_planet_count_and_costs_no_geometry_trial(self):
        for family, counts, target, ratio_excluded in (
                ('planetary', {'sun':(18,), 'planet':(27,)}, 5, 0),
                ('wolfrom', {'planet2':(59,60)}, 600, 4)):
            base = generate(family).values
            axes = dict(counts, planets=(4,3), width=(8,10))
            settings = Settings(target=target, tolerance_percent=0, max_candidates=2)
            r = search(family, base, axes, settings)
            self.assertTrue(r.complete)
            self.assertEqual((r.pruned,r.exclusions['planet phasing'],r.generated), (ratio_excluded,2,2))
            self.assertEqual({tuple(p.values[k] for k in axes) for p in r.proposals}, self.brute(family,base,axes,settings))

    def test_wolfrom_ring_windows_match_rational_oracle_across_both_sides_of_the_pole(self):
        from fractions import Fraction
        from combination_planner import wolfrom_rings
        rings = tuple(range(22, 185))
        for sun, p1, p2 in product((17,18), (71,72), (59,60)):
            base = dict(sun=sun, planet=p1, planet2=p2)
            fixed = sun+2*p1
            for direction in ('same','opposite','either'):
                for lo, hi in ((30,90),(100,160),(400,600),(600,600)):
                    expected = []
                    for ring in rings:
                        det = p1*ring-fixed*p2
                        if ring <= p2 or not det:
                            continue
                        ratio = Fraction((sun+fixed)*p1*ring, sun*det)
                        if (direction=='either' or (direction=='same')==(ratio>0)) and lo <= abs(ratio) <= hi:
                            expected.append(ring)
                    self.assertCountEqual(wolfrom_rings(base,rings,direction,lo,hi),expected)

    def test_advanced_wolfrom_exact_seeds_cover_the_domain_once(self):
        base = generate('wolfrom').values
        axes = dict(sun=(18,24), planet=(72,), planet2=(44,59,60), output_ring=(134,135,140))
        for target in (30,600):
            settings = Settings(target=target,direction='same',tolerance_percent=0,ranking='compact')
            r = search('wolfrom',base,axes,settings)
            self.assertTrue(r.complete)
            self.assertEqual(r.total,18)
            self.assertEqual(r.generated,r.total-r.pruned-r.exclusions.get('planet phasing',0))
            expected = self.brute('wolfrom',base,axes,settings)
            self.assertTrue(expected)
            self.assertCountEqual([tuple(p.values[k] for k in axes) for p in r.proposals], expected)

    def test_compact_three_stage_search_finds_a_47_to_1_layout_on_short_budgets(self):
        from math import prod
        from combination_search import variables
        from quick_combination_search import quick_search
        base = generate('parallel', {'variant':'three_stage'}).values
        settings = Settings(target=47, direction='opposite', tolerance_percent=1,
                            ranking='compact', max_candidates=64, max_seconds=60)
        axes = {k: range(lo,hi+1) for k,_,_,lo,hi,_ in variables('parallel',base)
                if k.startswith(('pinion','wheel'))}
        sizes = {k:base[k]/2 for k in ('module','module2','module3','width','width2','width3')}
        axes.update({k:(v,base[k]) for k,v in sizes.items()})
        reference = generate('parallel',dict(base,**sizes,pinion=18,wheel=59,pinion2=16,wheel2=70,pinion3=18,wheel3=59))
        reference_volume = prod(b-a for a,b in zip(*nominal_bounds(reference)))
        for r in (search('parallel',base,axes,settings), quick_search('parallel',base,['three_stage'],{},settings)):
            self.assertEqual(r.generated,64)
            self.assertTrue(r.proposals)
            best = r.proposals[0]
            d = generate('parallel',best.values)
            self.assertEqual((best.minimum,best.maximum),nominal_bounds(d))
            self.assertLessEqual(best.comparison['envelope_volume_mm3'],reference_volume)
            self.assertLessEqual(abs(best.ratio/-47-1),.01)
            self.assertEqual(best.values['bore'],base['bore'])

    def test_varying_precise_axis_preserves_other_numeric_sources(self):
        from precise_numbers import SOURCE_KEY
        d = generate('parallel', {'module': '2.0000000000000001', 'width': '10.0000000000000001'})
        r = search('parallel', d.values, {'module': (2.1,)}, Settings(target=3))
        self.assertEqual(len(r.proposals), 1)
        self.assertEqual(r.proposals[0].values[SOURCE_KEY], {'width': '10.0000000000000001'})

    def test_discrete_grid_parsing_and_invalid_inputs(self):
        self.assertEqual(parse_grid('2, 4:8:2, 2'),(2.,4.,6.,8.))
        for text in ('nan','inf','','1:5:0','4:2:1','1:2000:1','1:2','-1e308:1e308:1e-308','-1e308:1e308:1'):
            with self.subTest(text=text), self.assertRaises(ValueError):parse_grid(text)
        d=generate('parallel')
        for kwargs in ({'target':0},{'target':inf},{'target':-3},{'target':True},{'tolerance_percent':100},{'direction':'sideways'},{'max_xyz':(1,0,1)},{'max_candidates':1.5},{'max_seconds':inf}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):search('parallel',d.values,{},Settings(**kwargs))
        for axes in ({'pinion':(20.5,)},{'pinion':(1,)},{'pinion':()},{'width':(inf,)},{'variant':('spur',)},{'io_scheme':('reverse',)}):
            with self.subTest(axes=axes),self.assertRaises(ValueError):search('parallel',d.values,axes)
        with self.assertRaisesRegex(ValueError,'single fixed input/output ratio'):search('spur',defaults('spur'),{})

if __name__=='__main__':unittest.main()
