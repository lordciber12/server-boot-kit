"""Widget construction smoke tests.  Skipped (not failed) without tkinter or a display.

Run under a virtual display with:  xvfb-run -a python -m unittest discover -s tests -t .
"""
import time
import unittest

from . import helpers

try:
    import tkinter as tk
    _ROOT = tk.Tk()
    _ROOT.withdraw()
    _SKIP = None
except Exception as exc:                      # ImportError (no tkinter) or TclError (no display)
    tk, _ROOT, _SKIP = None, None, "no tkinter/display: %s" % exc


def tearDownModule():
    if _ROOT is not None:
        _ROOT.destroy()


@unittest.skipIf(_SKIP, _SKIP)
class GuiSmokeTests(unittest.TestCase):
    def setUp(self):
        from server_boot_kit.gui import theme
        theme.configure_style(_ROOT)
        self.frame = tk.Frame(_ROOT)
        self.frame.pack()

    def tearDown(self):
        self.frame.destroy()

    def test_gallery_builds_with_all_widgets(self):
        from server_boot_kit.gui import demo, widgets
        top = tk.Toplevel(_ROOT)
        try:
            w = demo.build_gallery(tk, top, "en", pulse=False)
            top.update_idletasks()
            self.assertIsInstance(w["sidebar"], widgets.StepSidebar)
            self.assertIsInstance(w["bar"], widgets.AnimatedProgressBar)
            self.assertEqual(len(w["chips"]), 4)
            self.assertEqual(len(w["cards"]), 3)
            self.assertGreater(len(w["icons"].find_all()), 20)
            self.assertGreater(w["sidebar"].winfo_reqheight(), 300)
        finally:
            top.destroy()

    def test_gallery_builds_in_spanish(self):
        from server_boot_kit.gui import demo
        top = tk.Toplevel(_ROOT)
        try:
            demo.build_gallery(tk, top, "es", pulse=False)
            top.update_idletasks()
        finally:
            top.destroy()

    def test_button_invoke_and_disabled(self):
        from server_boot_kit.gui.widgets import RoundedButton
        hits = []
        b = RoundedButton(self.frame, "Go", lambda: hits.append(1), icon="arrow")
        b.pack()
        b.invoke()
        b.set_enabled(False)
        b.invoke()
        self.assertEqual(hits, [1])
        b.set_enabled(True)
        b.invoke()
        self.assertEqual(hits, [1, 1])
        for kind in ("primary", "secondary", "danger"):
            RoundedButton(self.frame, kind, kind=kind).pack()

    def test_button_hover_animation_reaches_target(self):
        from server_boot_kit.gui.widgets import RoundedButton
        b = RoundedButton(self.frame, "Go")
        b.pack()
        b._set_targets(hover=1.0)
        for _ in range(200):
            if not b._advance(1 / 60.0):
                break
        self.assertEqual(b._hover, 1.0)
        b._draw()

    def test_progress_bar_eases_to_target_without_overshoot(self):
        from server_boot_kit.gui.widgets import AnimatedProgressBar
        pb = AnimatedProgressBar(self.frame, width=200)
        pb.pack()
        pb.set(0.8)
        prev = 0.0
        for _ in range(400):
            more = pb._advance(1 / 60.0)
            self.assertTrue(prev <= pb.value <= 0.8)
            prev = pb.value
            if pb.value == 0.8:
                break
        self.assertEqual(pb.value, 0.8)
        pb.set(5)                  # clamped
        self.assertEqual(pb.target, 1.0)
        pb.set_error()
        pb.set_indeterminate(True)
        pb._draw()

    def test_status_chip_kinds(self):
        from server_boot_kit.gui.widgets import StatusChip, KIND_COLORS
        c = StatusChip(self.frame, "ok", "ok")
        c.pack()
        width_before = int(c.cget("width"))
        c.set("error", "a much longer chip label")
        self.assertGreater(int(c.cget("width")), width_before)
        for _ in range(100):
            c._advance(1 / 30.0)
        self.assertEqual(c._color, KIND_COLORS["error"])
        with self.assertRaises(ValueError):
            c.set("purple")

    def test_sidebar_states_and_clicks(self):
        from server_boot_kit.gui.widgets import StepSidebar
        picked = []
        sb = StepSidebar(self.frame, [("a", "A", "usb"), ("b", "B", "key"), ("c", "C", "disk")],
                         on_select=picked.append, pulse=False)
        sb.pack()
        sb.set_status({"a": "done", "b": "active"})
        for _ in range(200):
            sb._advance(1 / 60.0)
        self.assertEqual((sb.level["a"], sb.level["b"], sb.level["c"]), (2.0, 1.0, 0.0))
        sb._draw()
        ev = lambda row: type("E", (), {"y": sb.TOP + row * sb.ROW})()
        sb._click(ev(0))       # done: selectable
        sb._click(ev(1))       # active: not
        sb._click(ev(2))       # todo: not
        self.assertEqual(picked, ["a"])

    def test_card_hover_glow_and_selection(self):
        from server_boot_kit.gui.widgets import Card
        card = Card(self.frame)
        card.pack()
        tk.Label(card.body, text="x").pack()
        card.bind_tree()
        card._target = 1.0
        card._hover = 1.0
        card._draw()
        glow = str(card.cget("highlightbackground"))
        card._hover = 0.0
        card._draw()
        self.assertNotEqual(glow, str(card.cget("highlightbackground")))
        card.set_selected(True)

    def test_modal_typed_confirmation(self):
        from server_boot_kit.gui.widgets import DarkModal
        m = DarkModal(_ROOT, "Erase?", "All data", expected="/dev/sdb", prompt="type it")
        try:
            self.assertFalse(m.can_confirm)
            self.assertFalse(m.confirm_btn.enabled)
            m.confirm()
            self.assertFalse(m.result)
            m.var.set("/dev/sdc")
            self.assertFalse(m.confirm_btn.enabled)
            m.var.set(" /dev/sdb ")
            self.assertTrue(m.confirm_btn.enabled)
            m.confirm()
            self.assertTrue(m.result)
        finally:
            if m.winfo_exists():
                m.destroy()

    def test_modal_cancel_and_plain(self):
        from server_boot_kit.gui.widgets import DarkModal
        m = DarkModal(_ROOT, "t", "m", expected="x")
        m.cancel()
        self.assertFalse(m.result)
        p = DarkModal(_ROOT, "t", "m", danger=False)
        self.assertTrue(p.can_confirm)
        p.confirm()
        self.assertTrue(p.result)

    def test_modal_ask_blocks_until_confirmed(self):
        from server_boot_kit.gui.widgets import DarkModal

        def drive():
            for child in _ROOT.winfo_children():
                if isinstance(child, DarkModal):
                    child.var.set("/dev/sdb")
                    child.confirm()
        _ROOT.after(150, drive)
        self.assertTrue(DarkModal.ask(_ROOT, "t", "m", expected="/dev/sdb"))

        def drive_wrong():
            for child in _ROOT.winfo_children():
                if isinstance(child, DarkModal):
                    child.var.set("nope")
                    child.confirm()           # must be ignored
                    child.cancel()
        _ROOT.after(150, drive_wrong)
        self.assertFalse(DarkModal.ask(_ROOT, "t", "m", expected="/dev/sdb"))

    def test_toast_slides_in_then_out_and_destroys(self):
        from server_boot_kit.gui.widgets import Toast
        t = Toast.show(self.frame, "hello", "ok", duration=100)
        t._advance(0.0)
        self.assertTrue(t.winfo_exists())
        t._t0 -= 10.0                       # jump past in + hold + out
        t._advance(0.0)
        self.assertFalse(t.winfo_exists())

    def test_shell_wires_controller_to_widgets(self):
        from server_boot_kit.gui.app import Shell
        from server_boot_kit.gui.wizard import WizardController
        top = tk.Toplevel(_ROOT)
        try:
            ctl = WizardController(environ={"SERVER_BOOT_KIT_SIMULATE": "1"})
            sh = Shell(tk, top, ctl, "en", pulse=False)
            self.assertTrue(sh.next_btn.enabled)
            self.assertFalse(sh.back_btn.enabled)
            ctl.next()                                  # -> iso: gated
            self.assertFalse(sh.next_btn.enabled)
            self.assertTrue(sh.back_btn.enabled)
            self.assertIn("Next is disabled", sh.gate.cget("text"))
            self.assertEqual(sh.sidebar.status["welcome"], "done")
            self.assertEqual(sh.sidebar.status["iso"], "active")
            ctl.update(distro="ubuntu", iso_path="/x.iso", iso_verified=True)
            self.assertTrue(sh.next_btn.enabled)
            self.assertEqual(sh.chip.text, "Simulation (locked)")
            top.update_idletasks()
        finally:
            top.destroy()

    def test_window_icon_and_logo_photo(self):
        from server_boot_kit.gui.app import logo_photo, set_window_icon
        photo = logo_photo(tk, _ROOT, 40)
        self.assertEqual((photo.width(), photo.height()), (40, 40))
        set_window_icon(tk, _ROOT)

    def test_animation_loop_actually_runs(self):
        """Real event loop: the bar must move toward its target within ~1 s."""
        from server_boot_kit.gui.widgets import AnimatedProgressBar
        pb = AnimatedProgressBar(self.frame, width=200)
        pb.pack()
        pb.set(1.0)
        end = time.monotonic() + 1.5
        while time.monotonic() < end and pb.value < 0.5:
            _ROOT.update()
            time.sleep(0.01)
        self.assertGreater(pb.value, 0.5)


class SkipReason(unittest.TestCase):
    def test_reports_environment(self):
        # Always runs: makes the skip/no-skip status visible in the verbose output.
        print("\n[gui smoke] %s" % ("SKIPPED - " + _SKIP if _SKIP else "running with a live display"))


if __name__ == "__main__":
    unittest.main()
