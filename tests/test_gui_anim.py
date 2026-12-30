import math
import unittest

from . import helpers  # noqa: F401  (puts src on sys.path)
from server_boot_kit.gui import anim


class EasingTests(unittest.TestCase):
    def test_endpoints_for_every_easing(self):
        for name, fn in anim.EASINGS.items():
            self.assertAlmostEqual(fn(0.0), 0.0, places=9, msg=name)
            self.assertAlmostEqual(fn(1.0), 1.0, places=9, msg=name)

    def test_inputs_are_clamped(self):
        for name, fn in anim.EASINGS.items():
            self.assertAlmostEqual(fn(-5), fn(0), places=9, msg=name)
            self.assertAlmostEqual(fn(7), fn(1), places=9, msg=name)

    def test_monotonic_except_back(self):
        for name, fn in anim.EASINGS.items():
            if name == "out_back":
                continue
            prev = -1.0
            for i in range(101):
                v = fn(i / 100.0)
                self.assertGreaterEqual(v + 1e-12, prev, name)
                prev = v

    def test_out_back_overshoots_then_settles(self):
        self.assertGreater(max(anim.ease_out_back(i / 100.0) for i in range(101)), 1.0)
        self.assertEqual(anim.ease_out_back(1.0), 1.0)

    def test_known_values(self):
        self.assertEqual(anim.linear(0.25), 0.25)
        self.assertEqual(anim.ease_in_quad(0.5), 0.25)
        self.assertEqual(anim.ease_out_quad(0.5), 0.75)
        self.assertEqual(anim.ease_in_out_quad(0.5), 0.5)
        self.assertAlmostEqual(anim.ease_out_cubic(0.5), 0.875)
        self.assertAlmostEqual(anim.ease_in_out_cubic(0.5), 0.5)
        self.assertAlmostEqual(anim.ease_in_out_sine(0.5), 0.5)
        self.assertEqual(anim.ease_out_expo(1.0), 1.0)

    def test_lerp_clamp(self):
        self.assertEqual(anim.lerp(10, 20, 0.5), 15)
        self.assertEqual(anim.clamp(5, 0, 3), 3)
        self.assertEqual(anim.clamp(-1), 0.0)


class ColourTests(unittest.TestCase):
    def test_hex_roundtrip(self):
        self.assertEqual(anim.hex_to_rgb("#19d3c5"), (25, 211, 197))
        self.assertEqual(anim.hex_to_rgb("#fff"), (255, 255, 255))
        self.assertEqual(anim.rgb_to_hex((25, 211, 197)), "#19d3c5")
        with self.assertRaises(ValueError):
            anim.hex_to_rgb("#12345")

    def test_blend(self):
        self.assertEqual(anim.blend("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(anim.blend("#000000", "#ffffff", 1), "#ffffff")
        self.assertEqual(anim.blend("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(anim.blend("#000000", "#ffffff", 9), "#ffffff")     # clamped
        self.assertEqual(anim.blend("#19d3c5", "#7c5cff", 0), "#19d3c5")

    def test_rgb_to_hex_clamps(self):
        self.assertEqual(anim.rgb_to_hex((300, -4, 12.4)), "#ff000c")

    def test_gradient(self):
        g = anim.gradient("#000000", "#ffffff", 5)
        self.assertEqual(len(g), 5)
        self.assertEqual((g[0], g[-1]), ("#000000", "#ffffff"))
        self.assertEqual(anim.gradient("#123456", "#ffffff", 1), ["#123456"])
        self.assertEqual(anim.gradient("#123456", "#ffffff", 0), [])

    def test_with_alpha(self):
        self.assertEqual(anim.with_alpha("#ffffff", "#000000", 0), "#000000")
        self.assertEqual(anim.with_alpha("#ffffff", "#000000", 1), "#ffffff")


class ApproachTweenTests(unittest.TestCase):
    def test_approach_converges_and_snaps(self):
        v = 0.0
        for _ in range(600):
            v = anim.approach(v, 1.0, 1 / 60.0)
        self.assertEqual(v, 1.0)

    def test_approach_monotone_no_overshoot(self):
        v, prev = 0.0, 0.0
        for _ in range(50):
            v = anim.approach(v, 1.0, 1 / 60.0, speed=8)
            self.assertTrue(prev <= v <= 1.0)
            prev = v

    def test_approach_zero_dt_stays(self):
        self.assertEqual(anim.approach(0.2, 1.0, 0.0), 0.2)

    def test_approach_is_frame_rate_independent(self):
        a = 0.0
        for _ in range(10):
            a = anim.approach(a, 1.0, 0.01, speed=5)
        b = anim.approach(0.0, 1.0, 0.1, speed=5)
        self.assertAlmostEqual(a, b, places=6)

    def test_tween(self):
        tw = anim.Tween(0, 10, 2.0, anim.linear, t0=100.0)
        self.assertEqual(tw.value(100.0), 0.0)
        self.assertEqual(tw.value(101.0), 5.0)
        self.assertEqual(tw.value(500.0), 10.0)
        self.assertFalse(tw.finished(101.0))
        self.assertTrue(tw.finished(102.0))

    def test_tween_retarget_is_continuous(self):
        tw = anim.Tween(0, 10, 2.0, anim.linear, t0=0.0)
        before = tw.value(1.0)
        tw.retarget(0, 1.0)
        self.assertAlmostEqual(tw.value(1.0), before)
        self.assertAlmostEqual(tw.value(1.0 + tw.duration), 0.0)

    def test_tween_zero_duration_does_not_divide_by_zero(self):
        tw = anim.Tween(1, 2, 0, anim.linear)
        self.assertEqual(tw.value(1.0), 2.0)
        self.assertFalse(math.isnan(tw.value(0.0)))


if __name__ == "__main__":
    unittest.main()
