# PixProGrid 1.9.0

Makes Pixelmator Pro's grid invisible without switching it off, so the canvas
can be screen-grabbed cleanly while the tools that need a grid keep working.
A second switch centers the grid, with lines crossing at the exact middle of
the canvas.

### [⬇︎ Download the latest release](https://github.com/spurious-cox/pixprogrid/releases/latest)

Notarized and stapled by Apple — open the DMG and drag PixProGrid to Applications,
or install it with Homebrew:

```
brew install --cask spurious-cox/tap/pixprogrid
```
Requires Pixelmator Pro. Both the 3.x build and the Creator Studio build work;
the app binds to the active one. Run with only one Pixelmator Pro open at a
time; with both open it can act on the wrong one.
Always finish with Dismiss or the switch: quitting any other way can leave the
edited values in Pixelmator Pro, and repeated closures without Dismiss can lose
your original settings.

## Why it exists

The common use is simply taking a screenshot of the artwork itself — no
gridline segments cutting across it, and no checkerboard behind the transparent
areas. Turning the grid off instead is not an option: the tools that depend on
the grid stop working without it, and the screen grab itself does not happen
with the grid switched off. Making the gridlines invisible while the grid stays
on is the way around both.

## Using it

1. Launch PixProGrid. There is no Dock icon and no menu bar — the panel is the
   app. The first run needs Accessibility access (below).
2. Flip **Hide grid lines** on. Your own settings are snapshotted first, then the
   screenshot settings are applied; the status line reports what happened.
3. Take the screen grab.
4. Flip the switch **off** to put your settings back, or click **Dismiss** to
   restore and quit. **⌃⌥⌘G** flips the switch while PixProGrid is running.
   The switch, the shortcut and Dismiss only act while Pixelmator Pro is the
   front app; otherwise they say so and change nothing.

## Center grid lines

Flip **Center grid lines** on for a gridline every 10%,
which puts a line through the exact center of any canvas, across and down.
The pop-up beside it picks 2, 4, 6, 8 or 10 subdivisions (2 gives a line every
5%, 10 every 1%). **Grid color** picks the color of the gridlines, which helps
if the subdivisions are hard to see; Pixelmator Pro has one color for gridlines
and subdivisions, so they can't differ. **Use mine** goes back to your own
color. Your choices are remembered, and your checkerboard is left as it is. Show the grid in
Pixelmator Pro to see it. Only one of the two switches is on at a time, and
turning it off restores your own settings.

## What Hide grid lines changes

The grid is set to one gridline every 100% with a single subdivision, which
leaves gridlines only on the canvas edges, and its color to light gray. The
transparency checkerboard is switched off and the transparency color set to
light gray, so transparent areas grab as flat gray.

## Accessibility access is required

PixProGrid drives Pixelmator Pro's Settings window through the macOS
Accessibility API, so it needs **System Settings → Privacy & Security →
Accessibility**. Without it the panel's status line says so and nothing else
works.

## The safety net

Your settings are written to a snapshot file *before* anything is changed. If
PixProGrid is force-quit or the Mac restarts while the screenshot settings are
applied, the next launch finds the snapshot, puts the settings back, and says
so. The snapshot is deleted only once the restore has succeeded.

## Building

```
./build.sh
```

The app is signed with a timestamped Developer ID certificate, which keeps
macOS's Automation grant alive across rebuilds, then notarized and stapled.

## Updates

When it opens, PixProGrid asks GitHub whether a newer release exists — at most
once a day, giving up after three seconds — and says nothing if you are up to
date or offline. If there is a newer one, it shows in the status line:

    Update available: X.Y.Z  —  brew upgrade --cask pixprogrid

It only ever reports: nothing is downloaded and nothing replaces itself.

## Problems or suggestions

Open an issue: https://github.com/spurious-cox/pixprogrid/issues

## Keep all the PixPro apps in one place

[Flache](https://github.com/spurious-cox/flache) is a floating dock for the apps you choose, shown and hidden with a hotkey. Make a PixPro panel in it and every PixPro app is one click away while you work in Pixelmator Pro.

## Trademarks

Pixelmator and Pixelmator Pro are trademarks of the Pixelmator Team Ltd. PixPro apps are independent and are not affiliated with, endorsed by or sponsored by Pixelmator or Apple.

## License

MIT. See [LICENSE](LICENSE).
