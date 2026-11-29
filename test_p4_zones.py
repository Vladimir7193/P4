"""P4 OHLC definitions; deliberately no assertions about real liquidity."""
import copy
from dataclasses import replace
import json
import unittest

from engine import Candle
from wave_analysis import analyze
from test_wave_analysis import STEP, bars, mirror


def fvg_fixture():
    # The middle candle spans the entire FVG; no adjacent price gap exists.
    return [Candle(0, 10, 11, 9, 10), Candle(STEP, 11, 15, 10, 14),
            Candle(2*STEP, 14, 15, 14, 14.5)]


def first_fvg(data):
    return next(z for z in analyze(data, STEP)['zones']
                if z['type'] == 'fvg' and z['t'] == 2*STEP)


class P4Zones(unittest.TestCase):
    def test_fvg_does_not_require_absence_of_middle_candle_trading(self):
        for data in (fvg_fixture(), mirror(fvg_fixture())):
            result = analyze(data, STEP)
            self.assertEqual([z['type'] for z in result['zones']], ['fvg'])
            z = result['zones'][0]
            self.assertEqual(z['high']-z['low'], 3)
            d = z['definition']
            self.assertTrue(d['middle_candle_excluded_from_boundary_test'])
            self.assertFalse(d['proves_no_trades'])
            self.assertLessEqual(data[1].l, z['low'])
            self.assertGreaterEqual(data[1].h, z['high'])

    def test_adjacent_gap_has_two_sources_and_mirrored_formula(self):
        data = [Candle(0, 10, 11, 9, 10), Candle(STEP, 12, 13, 12, 12.5)]
        for rows, condition, bounds in ((data, 'B.low > A.high', '[A.high, B.low]'),
                                        (mirror(data), 'B.high < A.low', '[B.high, A.low]')):
            zs = analyze(rows, STEP)['zones']
            self.assertEqual(len(zs), 1)
            d = zs[0]['definition']
            self.assertEqual(zs[0]['type'], 'price_gap')
            self.assertEqual(d['condition'], condition)
            self.assertEqual(d['bounds_formula'], bounds)
            self.assertEqual([s['offset'] for s in d['source_candles']], [-1, 0])

    def test_fvg_source_candles_are_exact_publication_time_copies(self):
        data = fvg_fixture()
        z = first_fvg(data)
        d = z['definition']
        self.assertEqual(d['condition'], 'C.low > A.high')
        self.assertEqual(d['bounds_formula'], '[A.high, C.low]')
        self.assertEqual(d['available_at'], 3*STEP)
        self.assertEqual([s['offset'] for s in d['source_candles']], [-2, -1, 0])
        for source, bar in zip(d['source_candles'], data):
            self.assertEqual([source[k] for k in ('t', 'o', 'h', 'l', 'c')],
                             [bar.t, bar.o, bar.h, bar.l, bar.c])
            self.assertLessEqual(source['available_at'], z['confirmed_at'])

    def test_equal_edges_are_not_fvg_or_gap(self):
        data = fvg_fixture()
        data[-1] = Candle(2*STEP, 12, 13, 11, 12)
        self.assertEqual(analyze(data, STEP)['zones'], [])
        self.assertEqual(analyze(mirror(data), STEP)['zones'], [])
        self.assertEqual(analyze([data[0], Candle(STEP, 12, 13, 11, 12)], STEP)['zones'], [])

    def test_two_bars_cannot_publish_three_bar_fvg(self):
        self.assertFalse(any(z['type'] == 'fvg' for z in analyze(fvg_fixture()[:2], STEP)['zones']))

    def test_publication_bar_never_fills_its_own_zone(self):
        z = first_fvg(fvg_fixture())
        self.assertEqual(z['filled_fraction'], 0)
        self.assertIsNone(z['first_touch_at'])
        self.assertIsNone(z['first_reach_at'])

    def test_edge_touch_is_zero_depth_but_observed_intersection(self):
        data = fvg_fixture()+[Candle(3*STEP, 14.5, 15, 14, 14.5)]
        for rows in (data, mirror(data)):
            z = first_fvg(rows)
            self.assertEqual(z['filled_fraction'], 0)
            self.assertEqual(z['first_touch_at'], 4*STEP)
            self.assertEqual(z['first_reach_at'], 4*STEP)
            self.assertIsNone(z['gap_through_at'])

    def test_partial_reach_and_full_reach_are_irreversible(self):
        data = fvg_fixture()+[Candle(3*STEP, 14, 14.5, 12.5, 14),
                              Candle(4*STEP, 12, 14, 10, 12),
                              Candle(5*STEP, 16, 17, 15, 16)]
        for rows in (data, mirror(data)):
            self.assertEqual(first_fvg(rows[:4])['filled_fraction'], .5)
            z = first_fvg(rows)
            self.assertEqual(z['filled_fraction'], 1)
            self.assertEqual(z['filled_at'], 5*STEP)
            self.assertEqual(z['first_touch_at'], 4*STEP)
            self.assertIsNone(z['gap_through_at'])

    def test_jump_through_is_not_falsely_reported_as_observed_touch(self):
        data = fvg_fixture()+[Candle(3*STEP, 9, 10, 8, 9)]
        for rows in (data, mirror(data)):
            z = first_fvg(rows)
            self.assertEqual(z['filled_fraction'], 1)
            self.assertEqual(z['status'], 'filled')
            self.assertEqual(z['gap_through_at'], 4*STEP)
            self.assertEqual(z['first_reach_at'], 4*STEP)
            self.assertIsNone(z['first_touch_at'])
            self.assertIn('not_all_prices_traded', z['fill_policy']['filled_means'])

    def test_time_gap_disconnects_without_reach_or_cross_gap_construction(self):
        data = fvg_fixture()+[Candle(5*STEP, 9, 10, 8, 9)]
        z = first_fvg(data)
        self.assertEqual(z['status'], 'disconnected')
        self.assertIsNone(z['gap_through_at'])
        self.assertIsNone(z['first_reach_at'])
        self.assertIsNone(z['filled_at'])
        self.assertFalse(any(z['t'] == 5*STEP for z in analyze(data, STEP)['zones']))

    def test_definition_is_frozen_after_later_candles(self):
        data = fvg_fixture()
        before = first_fvg(data)
        after = first_fvg(data+[Candle(3*STEP, 12, 14, 10, 12)])
        self.assertEqual(before['definition'], after['definition'])
        self.assertEqual(before['fill_policy'], after['fill_policy'])

    def test_balance_stays_unresolved_and_real_liquidity_is_not_inferred(self):
        for data in ([], fvg_fixture()):
            r = analyze(data, STEP)
            policy = r['zone_policy']
            self.assertEqual(policy['author_balance']['status'], 'unresolved')
            self.assertIsNone(policy['author_balance']['formula'])
            self.assertFalse(policy['author_balance']['zones_produced'])
            for key in ('orders', 'stops', 'liquidations', 'untraded_prices'):
                self.assertFalse(policy['liquidity_evidence'][key])
            self.assertFalse(any(z['type'] == 'balance' for z in r['zones']))
            for z in r['zones']:
                for key in ('author_verified', 'proves_no_trades', 'proves_orders',
                            'proves_stops', 'proves_liquidations', 'is_author_balance'):
                    self.assertFalse(z['definition'][key])

    def test_sweep_provenance_strict_conditions_and_prior_confirmation(self):
        data = bars([10, 12, 11, 10], radius=.1)+[Candle(4*STEP, 11, 13, 10.5, 11)]
        for rows, condition in ((data, 'H > P and C < P'), (mirror(data), 'L < P and C > P')):
            p = next(p for p in analyze(rows, STEP)['patterns']
                     if p['type'] == 'sweep' and p['points'][0]['t'] == STEP)
            d = p['evidence']['definition']
            self.assertEqual(d['condition'], condition)
            self.assertLess(d['reference']['available_at'], d['available_at'])
            self.assertEqual(d['event_candle']['c'], rows[-1].c)
            self.assertFalse(d['proves_orders'] or d['proves_stops'] or d['proves_liquidations'])
        equal_close = data[:-1]+[replace(data[-1], c=12.1)]
        self.assertFalse(any(p['type'] == 'sweep' and p['points'][0]['t'] == STEP
                             for p in analyze(equal_close, STEP)['patterns']))

    def test_replay_does_not_mutate_inputs_and_is_finite(self):
        data = fvg_fixture()
        before = copy.deepcopy(data)
        a = analyze(data, STEP)
        self.assertEqual(data, before)
        self.assertEqual(a, analyze(data, STEP))
        json.dumps(a, allow_nan=False)

    def test_touch_time_is_closed_bar_time_not_guessed_intrabar_time(self):
        z = first_fvg(fvg_fixture()+[Candle(3*STEP, 14, 14.5, 12.5, 14)])
        self.assertEqual(z['first_touch_at'], 4*STEP)
        self.assertNotEqual(z['first_touch_at'], 3*STEP)


if __name__ == '__main__':
    unittest.main()
