"""PixProGrid — switches that hide or center Pixelmator Pro's grid — v1.9.0

Pixelmator Pro will not let some tools work with the grid switched off, so this
does not switch it off. It sets the grid to one gridline every 100% with a
single subdivision, which leaves the only gridlines on the canvas edges, and
paints them light gray. At the same time it turns the checkerboard off and
makes the transparency background light gray, so a screen grab of part of the
canvas comes out clean.

A second switch centers the grid instead: one gridline every 10%, which puts
a line through the exact middle of the canvas. Only one of the two is on at a
time. The pop-up beside it picks the subdivisions (2 to 10, even numbers) and
the color well below it picks the grid color, which Pixelmator Pro uses for
gridlines and subdivisions alike. Both choices are remembered. Use mine goes
back to the user's own color.

A switch goes back to the user's own settings when it is turned off, when
Dismiss is clicked, and when the app quits. The settings it replaces are written
to disk first, so a crash or a force-quit does not strand them: the next launch
finds the file and puts them back.

The window is a non-activating floating panel. Clicking the switch must not
take the front away from Pixelmator Pro — its Colors panel, which is the only
way to set a colour well, hides the moment Pixelmator stops being active.

v1.1.0  the panel reopens where it was last left, and ⌃⌥⌘G flips the switch
        from any app.
v1.1.1  the button is labelled Dismiss.
v1.2.0  writes are verified and retried, a failed restore keeps the switch
        on and says so, and the panel centres on first launch.
v1.2.1  the panel centres on the true middle of the screen.
v1.3.0  pane switches are waited for rather than timed, every setting is
        confirmed as it is written, and the status line wraps to two lines.
v1.9.0  Adds the grid color well for Center grid lines.
v1.8.0  Adds the subdivisions pop-up for Center grid lines.
v1.7.0  Adds the Center grid lines switch.
v1.6.0  A switch, the hotkey or Dismiss now does nothing unless Pixelmator Pro is
        the front app, because driving it while another app is in front
        corrupted settings. Dismiss still quits when no Pixelmator is open.
v1.5.6  README warns to always finish with Dismiss: repeated closures without it
        can lose the original settings.
v1.5.5  Works on Pixelmator Pro 3.8: its Workspace pane's window is titled
        "Workspace Layout", which was not recognised, so Settings looked as
        though it had failed to open.
v1.5.4  The panel itself says so, within two seconds of launch and as Pixelmator Pro
        is opened or quit, instead of only after the switch is flipped.
v1.5.3  With no Pixelmator Pro open, the status says so plainly: "No version of
        Pixelmator Pro is open."
v1.5.2  Drives the ACTIVE Pixelmator Pro build, as before 1.5.1. Run with only
        one Pixelmator Pro open: with both open it can act on the wrong one.
v1.5.0  Updates only checks for a newer release and returns; it no longer quits
        the app and restores the settings. Only Dismiss, the panel's close
        button, and the switch turning off end the screenshot settings.
"""

import threading
import traceback

import objc
from AppKit import (
    NSApp,
    NSApplication,
    NSBackingStoreBuffered,
    NSBezelStyleRounded,
    NSButton,
    NSColor,
    NSColorPanel,
    NSColorSpace,
    NSColorWell,
    NSColor,
    NSEvent,
    NSEventMaskKeyDown,
    NSEventModifierFlagCommand,
    NSEventModifierFlagControl,
    NSEventModifierFlagOption,
    NSEventModifierFlagShift,
    NSFloatingWindowLevel,
    NSFont,
    NSLineBreakByWordWrapping,
    NSMakeRect,
    NSPanel,
    NSPopUpButton,
    NSScreen,
    NSSwitch,
    NSTextField,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskNonactivatingPanel,
    NSWindowStyleMaskTitled,
    NSWindowStyleMaskUtilityWindow,
)
from Foundation import NSObject, NSTimer, NSUserDefaults
from PyObjCTools import AppHelper

import pixpro_updates
from pixprogrid import VERSION, ax, state
from pixprogrid.pixelmator import PixelmatorError, Settings, find_app, not_in_front

WIDTH = 380.0
MARGIN = 20.0

# Where AppKit stores the panel's last position, so it reopens where it was
# left rather than centred.
FRAME_NAME = "PixProGridPanel"

# Two lines: a failure names the settings that would not take, and on one
# line that message was cut off mid-sentence.
STATUS_HEIGHT = 32.0

# Control-Option-Command-G flips the switch from any app — the point of the
# tool is to reach for it while working in Pixelmator Pro, without hunting for
# the panel. Shift is listed so a stray Shift does not silently match.
HOTKEY_KEY = "g"
HOTKEY_FLAGS = NSEventModifierFlagControl | NSEventModifierFlagOption | NSEventModifierFlagCommand
HOTKEY_MASK = HOTKEY_FLAGS | NSEventModifierFlagShift

BLURB = (
    "Hide grid lines: one line every 100% in light gray, checkerboard off. "
    "The grid stays on, so tools that need it keep working, but nothing is "
    "drawn over the canvas.\n\n"
    "Center grid lines: one line every 10%, so lines cross at the exact center, "
    "with the subdivisions and grid color you pick.\n\n"
    "Turning a switch off, clicking Dismiss, or quitting puts your own "
    "settings back. ⌃⌥⌘G flips Hide grid lines from any app."
)

SUBDIVISIONS_KEY = "CenterSubdivisions"


def saved_subdivisions():
    value = NSUserDefaults.standardUserDefaults().integerForKey_(SUBDIVISIONS_KEY)
    return value if value in state.SUBDIVISIONS else state.SUBDIVISIONS[0]


COLOR_KEY = "CenterGridColor"


def saved_color():
    """The picked grid color as [r, g, b, a], or None for the user's own."""
    value = NSUserDefaults.standardUserDefaults().arrayForKey_(COLOR_KEY)
    return [float(v) for v in value] if value and len(value) == 4 else None


SWITCHES = (("hide", "Hide grid lines"), ("center", "Center grid lines"))


def label(text, frame, size=11.0, color=None, bold=False):
    field = NSTextField.alloc().initWithFrame_(frame)
    field.setStringValue_(text)
    field.setBezeled_(False)
    field.setDrawsBackground_(False)
    field.setEditable_(False)
    field.setSelectable_(False)
    field.setFont_(NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size))
    if color is not None:
        field.setTextColor_(color)
    field.cell().setWraps_(True)
    field.cell().setLineBreakMode_(NSLineBreakByWordWrapping)
    return field


class Controller(NSObject):
    """Owns the panel and the one piece of state that matters: which mode is on."""

    def init(self):
        self = objc.super(Controller, self).init()
        if self is None:
            return None
        self.mode = None  # None, "hide" or "center"
        self.busy = False
        self.panel = None
        self.switches = {}
        self.popup = None
        self.subdivisions = saved_subdivisions()
        self.color = saved_color()
        self.well = None
        self._color_timer = None
        self.status = None
        self._global_monitor = None
        self._local_monitor = None
        return self

    # ---- window --------------------------------------------------------

    @objc.python_method
    def centre(self, panel):
        """Put the panel in the actual middle of the screen.

        NSWindow's own center() is deliberately high — it lands about a
        quarter of the way down — which does not read as the middle for a
        window this small.
        """
        visible = NSScreen.mainScreen().visibleFrame()
        size = panel.frame().size
        panel.setFrameOrigin_(
            (
                visible.origin.x + (visible.size.width - size.width) / 2.0,
                visible.origin.y + (visible.size.height - size.height) / 2.0,
            )
        )

    @objc.python_method
    def build(self):
        blurb = label("", NSMakeRect(0, 0, WIDTH - 2 * MARGIN, 0))
        blurb.setStringValue_(BLURB)
        blurb.setFrameSize_(
            blurb.cell().cellSizeForBounds_(NSMakeRect(0, 0, WIDTH - 2 * MARGIN, 400))
        )
        blurb_height = blurb.frame().size.height

        # Laid out bottom-up: Dismiss, status line, switch row, then the blurb,
        # whose height depends on how the text wraps at this width.
        dismiss_y = MARGIN
        status_y = dismiss_y + 32 + 12
        switch_y = status_y + STATUS_HEIGHT + 12
        blurb_y = switch_y + 3 * 24 + 2 * 10 + 16
        height = blurb_y + blurb_height + MARGIN

        panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, WIDTH, height),
            NSWindowStyleMaskTitled
            | NSWindowStyleMaskClosable
            | NSWindowStyleMaskUtilityWindow
            | NSWindowStyleMaskNonactivatingPanel,
            NSBackingStoreBuffered,
            False,
        )
        panel.setTitle_("PixPro Grid")
        panel.setLevel_(NSFloatingWindowLevel)
        panel.setHidesOnDeactivate_(False)
        panel.setReleasedWhenClosed_(False)
        panel.setDelegate_(self)
        # setFrameAutosaveName_ reports whether the NAME was accepted, not
        # whether a saved position was found — reading it as the latter left
        # the panel at the origin, in the bottom-left corner. setFrameUsingName_
        # is the one that answers the question, so centre when it finds nothing.
        panel.setFrameAutosaveName_(FRAME_NAME)
        if not panel.setFrameUsingName_(FRAME_NAME):
            self.centre(panel)

        content = panel.contentView()
        blurb.setFrameOrigin_((MARGIN, blurb_y))
        content.addSubview_(blurb)

        for row, (mode, title) in enumerate(SWITCHES):
            y = switch_y + (len(SWITCHES) - row) * 34
            switch = NSSwitch.alloc().initWithFrame_(NSMakeRect(MARGIN, y, 40, 24))
            switch.setTarget_(self)
            switch.setAction_(b"toggled:")
            content.addSubview_(switch)
            self.switches[mode] = switch
            content.addSubview_(
                label(title, NSMakeRect(MARGIN + 52, y + 2, 134, 20), size=13.0, bold=True)
            )

        # On the Center grid lines row, above the grid color row.
        popup = NSPopUpButton.alloc().initWithFrame_pullsDown_(
            NSMakeRect(MARGIN + 190, switch_y + 33, 150, 26), False
        )
        for count in state.SUBDIVISIONS:
            popup.addItemWithTitle_("%d subdivisions" % count)
        popup.selectItemAtIndex_(state.SUBDIVISIONS.index(self.subdivisions))
        popup.setTarget_(self)
        popup.setAction_(b"picked:")
        content.addSubview_(popup)
        self.popup = popup

        content.addSubview_(
            label("Grid color:", NSMakeRect(MARGIN + 52, switch_y + 2, 90, 20), size=13.0)
        )
        well = NSColorWell.alloc().initWithFrame_(NSMakeRect(MARGIN + 142, switch_y, 44, 24))
        well.setColor_(self.well_color())
        well.setTarget_(self)
        well.setAction_(b"colored:")
        content.addSubview_(well)
        self.well = well

        mine = NSButton.alloc().initWithFrame_(NSMakeRect(MARGIN + 190, switch_y - 2, 100, 28))
        mine.setTitle_("Use mine")
        mine.setBezelStyle_(NSBezelStyleRounded)
        mine.setTarget_(self)
        mine.setAction_(b"useMine:")
        content.addSubview_(mine)

        # The Colors panel must not take the front away from Pixelmator Pro,
        # nor hide because this app is never the active one.
        colors = NSColorPanel.sharedColorPanel()
        colors.setStyleMask_(colors.styleMask() | NSWindowStyleMaskNonactivatingPanel)
        colors.setLevel_(NSFloatingWindowLevel)
        colors.setHidesOnDeactivate_(False)
        colors.setShowsAlpha_(False)

        status = label(
            "",
            NSMakeRect(MARGIN, status_y, WIDTH - 2 * MARGIN, STATUS_HEIGHT),
            color=NSColor.secondaryLabelColor(),
        )
        content.addSubview_(status)

        updates = NSButton.alloc().initWithFrame_(
            NSMakeRect(MARGIN, dismiss_y, 96, 32)
        )
        updates.setTitle_("Updates\u2026")
        updates.setBezelStyle_(NSBezelStyleRounded)
        updates.setTarget_(self)
        updates.setAction_(b"checkForUpdates:")
        content.addSubview_(updates)

        dismiss = NSButton.alloc().initWithFrame_(
            NSMakeRect(WIDTH - MARGIN - 90, dismiss_y, 90, 32)
        )
        dismiss.setTitle_("Dismiss")
        dismiss.setBezelStyle_(NSBezelStyleRounded)
        dismiss.setTarget_(self)
        dismiss.setAction_(b"dismiss:")
        content.addSubview_(dismiss)

        self.panel = panel
        self.status = status
        panel.orderFrontRegardless()
        # The same automatic check every PixPro app makes when it opens: once a
        # day at most, silent unless there is a newer release.
        pixpro_updates.announce("pixprogrid", VERSION, self.post)
        return panel

    def checkForUpdates_(self, sender):
        """Ask GitHub what the newest release is. Reports only — see the module."""
        pixpro_updates.check_for_updates(
            "PixProGrid", "pixprogrid", VERSION, NSApp.applicationIconImage())

    # ---- status --------------------------------------------------------

    def setStatus_(self, text):
        self.status.setStringValue_(text)

    @objc.python_method
    def post(self, text):
        """Set the status line from whichever thread is running."""
        self.performSelectorOnMainThread_withObject_waitUntilDone_(b"setStatus:", text, False)

    @objc.python_method
    def show(self):
        """Set the switches to match the mode that is on."""
        for mode, switch in self.switches.items():
            switch.setState_(1 if mode == self.mode else 0)

    @objc.python_method
    def lock(self):
        self.busy = True
        for switch in self.switches.values():
            switch.setEnabled_(False)
        self.popup.setEnabled_(False)

    def finish_(self, args):
        mode, message = args
        self.mode = mode
        self.busy = False
        for switch in self.switches.values():
            switch.setEnabled_(True)
        self.popup.setEnabled_(True)
        self.show()
        self.status.setStringValue_(message)

    @objc.python_method
    def done(self, mode, message):
        self.performSelectorOnMainThread_withObject_waitUntilDone_(
            b"finish:", (mode, message), False
        )

    # ---- actions -------------------------------------------------------

    def toggled_(self, sender):
        if self.busy:
            return
        problem = not_in_front()
        if problem:
            # Nothing is touched: the switch goes back to where it was.
            self.show()
            self.setStatus_(problem[1])
            return
        mode = next(m for m, s in self.switches.items() if s == sender)
        wanted = mode if sender.state() else None
        self.lock()
        self.show_pending(wanted)
        self.setStatus_("Applying edited settings…" if wanted else "Restoring your settings…")
        threading.Thread(target=self._work, args=(wanted,), daemon=True).start()

    @objc.python_method
    def show_pending(self, wanted):
        for mode, switch in self.switches.items():
            switch.setState_(1 if mode == wanted else 0)

    @objc.python_method
    def well_color(self):
        if not self.color:
            return NSColor.grayColor()
        return NSColor.colorWithSRGBRed_green_blue_alpha_(*self.color)

    def colored_(self, sender):
        """Remember the picked color, and apply it if Center is on."""
        color = sender.color().colorUsingColorSpace_(NSColorSpace.sRGBColorSpace())
        if color is None:
            return
        self.color = [
            float(color.redComponent()),
            float(color.greenComponent()),
            float(color.blueComponent()),
            1.0,
        ]
        NSUserDefaults.standardUserDefaults().setObject_forKey_(self.color, COLOR_KEY)
        self.schedule_color()

    def useMine_(self, sender):
        self.color = None
        NSUserDefaults.standardUserDefaults().removeObjectForKey_(COLOR_KEY)
        self.well.deactivate()
        self.well.setColor_(self.well_color())
        self.schedule_color()

    @objc.python_method
    def schedule_color(self):
        # The Colors panel reports every step of a drag, and each apply drives
        # Pixelmator's Settings window, so wait for the choice to settle.
        if self._color_timer is not None:
            self._color_timer.invalidate()
        self._color_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            1.0, self, b"applyColor:", None, False
        )

    def applyColor_(self, _timer):
        self._color_timer = None
        if self.mode != "center" and not self.busy:
            return
        problem = None if self.busy else not_in_front()
        if self.busy or problem:
            if problem:
                self.setStatus_(problem[1])
            self.schedule_color()
            return
        self.lock()
        self.setStatus_("Applying the grid color…")
        threading.Thread(target=self._work, args=("center",), daemon=True).start()

    def picked_(self, sender):
        """Remember the subdivisions, and apply them if Center is on."""
        if self.busy:
            return
        count = state.SUBDIVISIONS[sender.indexOfSelectedItem()]
        if self.mode == "center":
            problem = not_in_front()
            if problem:
                sender.selectItemAtIndex_(state.SUBDIVISIONS.index(self.subdivisions))
                self.setStatus_(problem[1])
                return
        self.subdivisions = count
        NSUserDefaults.standardUserDefaults().setInteger_forKey_(count, SUBDIVISIONS_KEY)
        if self.mode == "center":
            self.lock()
            self.setStatus_("Applying %d subdivisions…" % count)
            threading.Thread(target=self._work, args=("center",), daemon=True).start()

    def dismiss_(self, sender):
        if self.busy:
            return
        if self.mode:
            problem = not_in_front()
            # Restoring drives Pixelmator, so it must be in front. With no
            # Pixelmator open there is nothing to drive: quitting then leaves
            # the snapshot, and the next launch puts the settings back.
            if problem and problem[0] == "behind":
                self.setStatus_(problem[1] + " Dismiss restores your settings in Pixelmator Pro.")
                return
            if problem:
                NSApp().terminate_(self)
                return
            self.lock()
            self.setStatus_("Restoring your settings…")
            threading.Thread(target=self._quit_after_restore, daemon=True).start()
        else:
            NSApp().terminate_(self)

    def windowShouldClose_(self, window):
        self.dismiss_(None)
        return False

    def hotkey_(self, _sender):
        """Flip Hide grid lines as if it had been clicked."""
        if self.busy:
            return
        switch = self.switches["hide"]
        switch.setState_(0 if switch.state() else 1)
        self.toggled_(switch)

    @objc.python_method
    def install_hotkey(self):
        """Watch for ⌃⌥⌘G everywhere, and in our own panel.

        The global monitor only works because the app already holds
        Accessibility access for driving Pixelmator Pro; it observes and never
        swallows the key, so an app that uses the same combination still gets
        it. The monitors are kept on self — dropping the returned tokens stops
        delivery.
        """

        def matches(event):
            typed = event.charactersIgnoringModifiers()
            return (
                typed
                and typed.lower() == HOTKEY_KEY
                and (event.modifierFlags() & HOTKEY_MASK) == HOTKEY_FLAGS
            )

        def globally(event):
            if matches(event):
                self.performSelectorOnMainThread_withObject_waitUntilDone_(
                    b"hotkey:", None, False
                )

        def locally(event):
            if matches(event):
                self.hotkey_(None)
                return None
            return event

        self._global_monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            NSEventMaskKeyDown, globally
        )
        self._local_monitor = NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            NSEventMaskKeyDown, locally
        )

    # ---- work ----------------------------------------------------------

    @objc.python_method
    def _work(self, wanted):
        try:
            if wanted:
                with Settings() as settings:
                    current = settings.read()
                    # Going from one switch to the other keeps the first
                    # snapshot: that one holds the user's own settings.
                    original = state.load_snapshot()
                    if not original:
                        original = current
                        state.save_snapshot(original)
                    settings.write(
                        state.changes(current, original, wanted, self.subdivisions, self.color)
                    )
                self.done(wanted, "%s on in %s." % (dict(SWITCHES)[wanted], _app_name(original)))
            else:
                restored = self._restore()
                self.done(None, "Your settings restored%s." % restored)
        except PixelmatorError as error:
            # A failed restore leaves the snapshot on disk, so the switch stays
            # on to show the settings really are still applied, and the status
            # says how to finish the job rather than leaving it looking done.
            self.done(self.mode, self._trouble(wanted, str(error)))
        except Exception:
            traceback.print_exc()
            self.done(self.mode, self._trouble(wanted, "Unexpected error, see Console."))

    @objc.python_method
    def _trouble(self, wanted, message):
        if wanted or not state.load_snapshot():
            return message
        return "%s Your settings are still applied — try again or click Dismiss." % message

    @objc.python_method
    def _restore(self):
        """Put the snapshot back. Returns a suffix for the status line."""
        snapshot = state.load_snapshot()
        if not snapshot:
            return " (nothing to restore)"
        with Settings() as settings:
            settings.write(snapshot)
        state.clear_snapshot()
        return " to %s" % _app_name(snapshot)

    @objc.python_method
    def _quit_after_restore(self):
        """Dismiss only quits once the settings are verifiably back.

        Quitting on a failed restore would close the one window that says so
        and leave Pixelmator Pro changed, so a failure keeps the panel open
        with the switch still on and the reason on the status line.
        """
        try:
            self._restore()
        except PixelmatorError as error:
            self.done(self.mode, self._trouble(False, str(error)))
            return
        except Exception:
            traceback.print_exc()
            self.done(self.mode, self._trouble(False, "Unexpected error, see Console."))
            return
        self.performSelectorOnMainThread_withObject_waitUntilDone_(b"quit:", None, True)

    def quit_(self, _sender):
        self.mode = None
        NSApp().terminate_(self)

    # ---- availability --------------------------------------------------

    def checkOpen_(self, _timer):
        """Keep the status line honest about whether a Pixelmator Pro is open.

        Only the two idle messages are replaced, so a result or an error from
        an action is never overwritten.
        """
        if self.busy or self.mode:
            return
        shown = str(self.status.stringValue())
        if shown not in ("Ready.", NONE_OPEN):
            return
        try:
            find_app()
            wanted = "Ready."
        except PixelmatorError:
            wanted = NONE_OPEN
        if wanted != shown:
            self.setStatus_(wanted)

    # ---- launch --------------------------------------------------------

    @objc.python_method
    def recover(self):
        """Undo a session that ended without restoring (crash, force-quit)."""
        if not state.load_snapshot():
            self.setStatus_("Ready.")
            return
        self.lock()
        self.setStatus_("Putting settings back from an interrupted session…")

        def work():
            try:
                self._restore()
                self.done(None, "Settings from an interrupted session were put back.")
            except PixelmatorError as error:
                self.done(None, str(error))

        threading.Thread(target=work, daemon=True).start()


NONE_OPEN = "No version of Pixelmator Pro is open. Open Pixelmator Pro first."


def _app_name(snapshot):
    return (
        "Pixelmator Pro Creator Studio"
        if snapshot.get("bundle_id") == "com.apple.pixelmator"
        else "Pixelmator Pro"
    )


class AppDelegate(NSObject):
    def applicationDidFinishLaunching_(self, notification):
        self.controller = Controller.alloc().init()
        self.controller.build()
        if not ax.is_trusted(prompt=True):
            self.controller.setStatus_(
                "Waiting for Accessibility access — grant it in System Settings, then relaunch."
            )
            return
        self.controller.install_hotkey()
        self.controller.recover()
        self.controller.checkOpen_(None)
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            2.0, self.controller, b"checkOpen:", None, True)

    def applicationWillTerminate_(self, notification):
        # Last line of defence: Dismiss and the switch already restore, but a
        # Quit from anywhere else must not leave the edited settings behind.
        if state.load_snapshot() is None:
            return
        try:
            with Settings() as settings:
                settings.write(state.load_snapshot())
            state.clear_snapshot()
        except Exception:
            traceback.print_exc()

    def applicationShouldTerminateAfterLastWindowClosed_(self, sender):
        # False: the panel is a utility panel, which AppKit does not count as a
        # window, so the Updates alert closing looked like "last window closed"
        # and quit the app, restoring the user's settings. Only Dismiss and the
        # panel's close button quit, and both call terminate explicitly.
        return False


def main():
    app = NSApplication.sharedApplication()
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    print("PixProGrid %s" % VERSION)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
