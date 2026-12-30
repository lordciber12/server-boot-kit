import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

from . import helpers, pngcheck
from server_boot_kit import i18n
from server_boot_kit.gui import icon, icons, raster, theme

ROOT = os.path.dirname(helpers.SRC)


class PngWriterTests(unittest.TestCase):
    def test_encode_png_roundtrip(self):
        pix = bytes([255, 0, 0, 255, 0, 255, 0, 128, 0, 0, 255, 0, 9, 9, 9, 255])
        w, h, rows = pngcheck.decode(raster.encode_png(2, 2, pix))
        self.assertEqual((w, h), (2, 2))
        self.assertEqual(rows[0] + rows[1], pix)

    def test_encode_png_rejects_bad_buffer(self):
        with self.assertRaises(ValueError):
            raster.encode_png(2, 2, b"\x00" * 5)

    def test_corrupted_crc_is_detected_by_checker(self):
        data = bytearray(icon.window_icon_png(16))
        data[-5] ^= 0xFF                      # inside the IEND CRC
        with self.assertRaises(AssertionError):
            pngcheck.decode(bytes(data))

    def test_shapes_cover_expected_pixels(self):
        img = raster.Image(20, 20)
        img.fill_shape(raster.sd_circle(10, 10, 6.5), raster.solid("#ff0000"), (0, 0, 20, 20))
        px = lambda x, y: tuple(img.data[(y * 20 + x) * 4:(y * 20 + x) * 4 + 4])
        self.assertEqual(px(10, 10), (255, 0, 0, 255))
        self.assertEqual(px(0, 0)[3], 0)
        edge = px(16, 10)
        self.assertTrue(0 < edge[3] < 255, edge)           # anti-aliased edge

    def test_polygon_and_segment(self):
        tri = raster.sd_polygon([(0, 0), (10, 0), (0, 10)])
        self.assertLess(tri(2, 2), 0)
        self.assertGreater(tri(9, 9), 0)
        seg = raster.sd_segment(0, 0, 10, 0, 1)
        self.assertAlmostEqual(seg(5, 0), -1)
        self.assertAlmostEqual(seg(5, 3), 2)

    def test_gradient_paint_endpoints(self):
        g = raster.linear_gradient("#000000", "#ffffff", (0, 0), (10, 0))
        self.assertEqual(g(0, 5)[:3], (0, 0, 0))
        self.assertEqual(g(10, 5)[:3], (255, 255, 255))
        self.assertEqual(g(-50, 5)[:3], (0, 0, 0))


class IconTests(unittest.TestCase):
    def test_window_icon_png_valid(self):
        for size in (16, 32, 64, 128):
            data = icon.window_icon_png(size)
            w, h, rows = pngcheck.decode(data)
            self.assertEqual((w, h), (size, size))
            self.assertEqual(len(rows), size)

    def test_window_icon_has_brand_colours(self):
        w, h, rows = pngcheck.decode(icon.window_icon_png(128))
        pixels = set()
        for row in rows:
            for x in range(0, len(row), 4):
                pixels.add(tuple(row[x:x + 4]))
        self.assertIn((0x0e, 0x11, 0x17, 255), pixels)               # dark background
        self.assertTrue(any(p[3] == 255 and p[1] > 150 and p[2] > 150 and p[0] < 80 for p in pixels), "teal")
        self.assertTrue(any(p[3] == 255 and p[2] > 200 and p[0] < 150 and p[1] < 120 for p in pixels), "violet")

    def test_corners_transparent_centre_opaque(self):
        w, h, rows = pngcheck.decode(icon.window_icon_png(64))
        self.assertEqual(rows[0][3], 0)
        self.assertEqual(rows[32][32 * 4 + 3], 255)

    def test_icon_is_deterministic(self):
        self.assertEqual(icon.window_icon_png(48), icon.window_icon_png(48))

    def test_transparent_background_variant(self):
        w, h, rows = pngcheck.decode(icon.logo_png(64, background=False))
        self.assertEqual(rows[2][2 * 4 + 3], 0)


class LogoAssetTests(unittest.TestCase):
    def test_logo_png_file_valid_and_matches_generator(self):
        with open(os.path.join(ROOT, "assets", "logo.png"), "rb") as fh:
            data = fh.read()
        w, h, _ = pngcheck.decode(data)
        self.assertEqual((w, h), (512, 512))
        self.assertEqual(data, icon.logo_png(512), "assets/logo.png is stale: run tools/make_logo.py")

    def test_logo_svg_wellformed_and_on_brand(self):
        path = os.path.join(ROOT, "assets", "logo.svg")
        root = ET.parse(path).getroot()
        self.assertTrue(root.tag.endswith("svg"))
        self.assertEqual(root.get("viewBox"), "0 0 512 512")
        with open(path, encoding="utf-8") as fh:
            text = fh.read().lower()
        for colour in ("#19d3c5", "#7c5cff", "#0e1117"):
            self.assertIn(colour, text)

    def test_make_logo_tool_writes_png(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "l.png")
            r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "make_logo.py"), out, "64"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(out, "rb") as fh:
                self.assertEqual(pngcheck.decode(fh.read())[:2], (64, 64))


class FakeCanvas(object):
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        if not name.startswith("create_"):
            raise AttributeError(name)

        def rec(*args, **kw):
            self.calls.append((name, args, kw))
            return len(self.calls)
        return rec


class IconDrawingTests(unittest.TestCase):
    def test_every_icon_draws_with_colour_and_tag(self):
        self.assertEqual(set(icons.NAMES), set(icons.ICONS))
        self.assertEqual(len(icons.NAMES), 10)
        for name in icons.NAMES:
            cv = FakeCanvas()
            ids = icons.draw(cv, name, 50, 50, size=40, color="#19d3c5", tag="t")
            self.assertTrue(ids, name)
            self.assertEqual(len(ids), len(cv.calls), name)
            for _m, args, kw in cv.calls:
                self.assertEqual(kw["tags"], ("t",), name)
                self.assertIn("#19d3c5", (kw.get("fill"), kw.get("outline")), name)

    def test_icons_stay_inside_their_box(self):
        for name in icons.NAMES:
            cv = FakeCanvas()
            icons.draw(cv, name, 100, 100, size=40, color="#fff", width=2)
            for m, args, kw in cv.calls:
                coords = [a for a in args if isinstance(a, (int, float))]
                for i, c in enumerate(coords):
                    self.assertTrue(70 <= c <= 130, (name, m, c))

    def test_unknown_icon(self):
        with self.assertRaises(KeyError):
            icons.draw(FakeCanvas(), "nope", 0, 0)

    def test_rounded_points_clamps_radius(self):
        pts = icons.rounded_points((0, 0), (10, 4), 99)
        xs, ys = pts[0::2], pts[1::2]
        self.assertTrue(min(xs) >= 0 and max(xs) <= 10 and min(ys) >= 0 and max(ys) <= 4)


class ThemeTests(unittest.TestCase):
    def test_palette_has_brand_colours(self):
        self.assertEqual(theme.PALETTE["bg"], "#0e1117")
        self.assertEqual(theme.PALETTE["teal"], "#19d3c5")
        self.assertEqual(theme.PALETTE["violet"], "#7c5cff")

    def test_palette_values_are_hex(self):
        from server_boot_kit.gui.anim import hex_to_rgb
        for k, v in theme.PALETTE.items():
            hex_to_rgb(v)

    def test_pick_font(self):
        self.assertEqual(theme.pick_font(["dejavu sans", "Foo"]), "DejaVu Sans")
        self.assertEqual(theme.pick_font(["Segoe UI", "Inter"]), "Segoe UI")
        self.assertEqual(theme.pick_font([]), theme.FONT_CANDIDATES[-1])

    def test_font_roles(self):
        for role in theme.FONT_ROLES:
            family, size, weight = theme.font(role)
            self.assertTrue(family and size > 0 and weight in ("normal", "bold"))


class GuiI18nTests(unittest.TestCase):
    def test_gui_keys_in_both_languages_with_same_placeholders(self):
        import re
        en = [k for k in i18n.STRINGS["en"] if k.startswith("gui.")]
        self.assertGreater(len(en), 40)
        for k in en:
            self.assertIn(k, i18n.STRINGS["es"], k)
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", i18n.STRINGS["en"][k])),
                             sorted(re.findall(r"\{(\w+)\}", i18n.STRINGS["es"][k])), k)
        self.assertEqual(set(k for k in i18n.STRINGS["es"] if k.startswith("gui.")), set(en))

    def test_spanish_differs_from_english_for_prose(self):
        for k in ("gui.nav.back", "gui.nav.next", "gui.err.iso_required", "gui.fallback.no_gui"):
            self.assertNotEqual(i18n.STRINGS["en"][k], i18n.STRINGS["es"][k], k)

    def test_every_gui_key_used_in_gui_sources_exists(self):
        import re
        d = os.path.join(helpers.SRC, "server_boot_kit", "gui")
        used = set()
        prefixes = set()
        for name in os.listdir(d):
            if name.endswith(".py"):
                with open(os.path.join(d, name), encoding="utf-8") as fh:
                    text = fh.read()
                used |= set(re.findall(r"[\"'](gui\.[a-z_.]+[a-z_])[\"']", text))
                prefixes |= set(re.findall(r"[\"'](gui\.[a-z_.]+\.)[\"']\s*\+", text))
                prefixes |= set(re.findall(r"[\"'](gui\.[a-z_.]+)\.%s", text))
        self.assertTrue(used)
        self.assertEqual(used - set(i18n.STRINGS["en"]), set())
        from server_boot_kit.gui.wizard import STEPS
        for s in STEPS:
            for k in ("gui.step.%s" % s, "gui.page.%s.title" % s, "gui.page.%s.blurb" % s):
                self.assertIn(k, i18n.STRINGS["en"])

    def test_wizard_issue_keys_all_translated(self):
        import re
        with open(os.path.join(helpers.SRC, "server_boot_kit", "gui", "wizard.py"), encoding="utf-8") as fh:
            keys = set(re.findall(r"[\"']((?:gui\.err|err)\.[a-z_.]+)[\"']", fh.read()))
        self.assertTrue(keys)
        for k in keys:
            for lang in i18n.LANGS:
                self.assertIn(k, i18n.STRINGS[lang], (lang, k))


class HeadlessImportTests(unittest.TestCase):
    def _run(self, code, env=None):
        e = dict(os.environ, PYTHONPATH=helpers.SRC)
        e.update(env or {})
        return subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=e, universal_newlines=True)

    def test_pure_modules_do_not_import_tkinter(self):
        r = self._run("import sys, server_boot_kit.gui.wizard, server_boot_kit.gui.anim, "
                      "server_boot_kit.gui.icons, server_boot_kit.gui.theme, server_boot_kit.gui.icon, "
                      "server_boot_kit.gui.raster; sys.exit(1 if 'tkinter' in sys.modules else 0)")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_launch_without_tkinter_prints_clear_message(self):
        r = self._run("import sys; sys.modules['tkinter'] = None\n"
                      "from server_boot_kit.gui.app import launch\nsys.exit(launch())")
        self.assertEqual(r.returncode, 1)
        self.assertIn("server-boot-kit --help", r.stderr)
        self.assertIn("tkinter", r.stderr)

    def test_launch_without_display_does_not_crash(self):
        env = dict(os.environ, PYTHONPATH=helpers.SRC)
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        r = subprocess.run([sys.executable, "-m", "server_boot_kit"], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env, universal_newlines=True)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("server-boot-kit --help", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_with_arguments_the_cli_still_runs(self):
        env = dict(os.environ, PYTHONPATH=helpers.SRC)
        r = subprocess.run([sys.executable, "-m", "server_boot_kit", "version"], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env, universal_newlines=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("Server Boot Kit", r.stdout)

    def test_fallback_message_localised(self):
        from server_boot_kit.gui.app import fallback_message
        self.assertIn("línea de comandos", fallback_message("x", "es"))
        self.assertIn("command line", fallback_message("x", "en"))


if __name__ == "__main__":
    unittest.main()
