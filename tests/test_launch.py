"""`python -m server_boot_kit` / `server-boot-kit gui`: exit code and messages, no display needed (monkeypatched)."""
import io
import unittest
from unittest import mock

from . import helpers
from server_boot_kit import __main__ as entry, cli, i18n
from server_boot_kit.errors import EXIT_USAGE
from server_boot_kit.gui import app, distro_icons
from server_boot_kit.gui.transition import slide_positions


class FakeRoot(object):
    def __init__(self):
        self.events = []

    def after(self, ms, fn):
        self.events.append(("after", ms))

    def mainloop(self):
        self.events.append("mainloop")

    def destroy(self):
        self.events.append("destroy")


def run_with(fn, *args, **kw):
    err = io.StringIO()
    with mock.patch("sys.stderr", err):
        return fn(*args, **kw), err.getvalue()


class LaunchTests(unittest.TestCase):
    def no_display(self):
        return mock.patch.object(app, "load_tk", side_effect=RuntimeError("cannot open a display: none"))

    def test_no_args_without_display_is_friendly_exit_2(self):
        with self.no_display():
            code, err = run_with(entry.run, [])
        self.assertEqual(code, EXIT_USAGE)
        self.assertEqual(EXIT_USAGE, 2)
        self.assertIn("server-boot-kit --help", err)
        self.assertIn("cannot open a display", err)
        self.assertNotIn("Traceback", err)

    def test_gui_subcommand_without_tkinter_is_exit_2_and_localised(self):
        with self.no_display():
            code, err = run_with(cli.main, ["--lang", "es", "gui"])
        self.assertEqual(code, 2)
        self.assertIn("línea de comandos", err)

    def test_no_args_with_display_opens_the_app(self):
        root = FakeRoot()
        with mock.patch.object(app, "load_tk", return_value=(object(), root)), \
                mock.patch.object(app, "Shell") as shell:
            code = entry.run([])
        self.assertEqual(code, 0)
        self.assertEqual(shell.call_count, 1)
        self.assertEqual(root.events[0], "mainloop")
        self.assertIn("destroy", root.events)

    def test_gui_subcommand_with_display_opens_the_app(self):
        root = FakeRoot()
        with mock.patch.object(app, "load_tk", return_value=(object(), root)), \
                mock.patch.object(app, "Shell") as shell:
            self.assertEqual(cli.main(["gui"]), 0)
        self.assertEqual(shell.call_count, 1)

    def test_other_arguments_never_open_the_gui(self):
        with mock.patch.object(app, "launch", side_effect=AssertionError("gui opened")):
            self.assertEqual(entry.run(["version"]), 0)

    def test_argv_default_reads_sys_argv(self):
        with mock.patch("sys.argv", ["prog"]), mock.patch.object(app, "launch", return_value=0) as launch:
            self.assertEqual(entry.run(), 0)
        launch.assert_called_once_with("en")


class PureGuiPieceTests(unittest.TestCase):
    def test_slide_positions_start_and_end(self):
        self.assertEqual(slide_positions(0.0), (1.0, 0.0))
        self.assertEqual(slide_positions(1.0), (0.0, -1.0))
        self.assertEqual(slide_positions(1.0, -1), (0.0, 1.0))
        new, old = slide_positions(0.5)
        self.assertTrue(0 < new < 1 and -1 < old < 0)

    def test_distro_marks_cover_exactly_the_wizard_distros(self):
        from server_boot_kit.answerfiles import DISTROS
        self.assertEqual(set(distro_icons.BRAND), set(DISTROS))
        self.assertEqual(set(distro_icons.DRAWERS), set(DISTROS))

    def test_each_mark_draws_items_in_its_brand_colour(self):
        class Rec(object):
            def __init__(self):
                self.items = []

            def __getattr__(self, name):
                return lambda *a, **kw: self.items.append((name, a, kw))
        for key in distro_icons.BRAND:
            c = Rec()
            distro_icons.draw(c, key, 30, 30, 56)
            self.assertGreaterEqual(len(c.items), 1, key)
            self.assertIn(distro_icons.BRAND[key], repr(c.items), key)
        with self.assertRaises(KeyError):
            distro_icons.draw(Rec(), "windows", 0, 0)


class WelcomeI18nTests(unittest.TestCase):
    def test_welcome_keys_exist_in_both_languages_with_same_placeholders(self):
        import re
        from server_boot_kit.answerfiles import DISTROS
        keys = ["gui.top.simulation", "gui.top.language", "gui.welcome.hint", "gui.welcome.selected"]
        for d in DISTROS:
            keys += ["gui.welcome.%s.name" % d, "gui.welcome.%s.desc" % d]
        for k in keys:
            for lang in i18n.LANGS:
                self.assertTrue(i18n.STRINGS[lang].get(k, "").strip(), (lang, k))
            self.assertEqual(re.findall(r"\{(\w+)\}", i18n.STRINGS["en"][k]),
                             re.findall(r"\{(\w+)\}", i18n.STRINGS["es"][k]), k)
        self.assertNotEqual(i18n.STRINGS["en"]["gui.welcome.hint"], i18n.STRINGS["es"]["gui.welcome.hint"])

    def test_gui_key_sets_are_identical(self):
        en = set(k for k in i18n.STRINGS["en"] if k.startswith("gui."))
        es = set(k for k in i18n.STRINGS["es"] if k.startswith("gui."))
        self.assertEqual(en ^ es, set())


if __name__ == "__main__":
    unittest.main()
