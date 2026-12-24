# Firefox new tab: only a big clock and the weather, centered

Researched 2026-12-23 against Firefox 162.0.2 (brew cask) with the train-hopped newtab add-on 164.0.20261204.220424. Facts cite Firefox source (`mozilla-firefox/firefox` main), the 164 XPI in the profile (paths are relative to `<profile>/extensions/newtab@mozilla.org.xpi`), the 162 `omni.ja`, or official Mozilla docs. "Tested" means I checked it in a throwaway headless Firefox 162 instance driven over WebDriver BiDi. That instance used a temp profile seeded with copies of this profile's `prefs.js`, `user.js` and `extensions/`. The real profile was never touched.

## Question

Can the Firefox new tab page show only a big clock (left) and the local weather (right), centered, managed declaratively from home-manager on macOS? Why does `userContent.css` appear not to apply to about:newtab?

## TL;DR

**Keep the built-in widgets. Hide the logo with a pref, and do the rest with a `userContent.css` that is copied into the profile, not symlinked.**

- **Why userContent.css "didn't work":** the cause is the content-process sandbox, not about:newtab.
  - Firefox applies `userContent.css` to every non-chrome document, about:newtab included.
  - On macOS the content-process sandbox can read only `$PROFILE/chrome` and `$PROFILE/extensions`. A home-manager symlink into `/nix/store` resolves outside that path, so the load is silently denied.
  - Tested: a real file applied to about:newtab, and the same file as a symlink to a path outside the profile did not.
  - The copy-based version should have worked. Tested with a copy of this profile's prefs and the 164 XPI, it does.
  - Also, the 18:29 home-manager switch left `<profile>/chrome/` with only `userChrome.css`. The current `modules/firefox.nix` no longer installs `userContent.css` at all.
- **Prefs alone can't center the cards or hide the header and pencil.** They can:
  - hide the logo: `browser.newtabpage.activity-stream.hideLogo = true`, tested;
  - set the order: `widgets.order` already puts clocks before weather;
  - set the sizes.
- **The Nova layout is on and locked in 162.** The selectors below target its DOM. Tested end to end: clock left, weather right, both centered; no logo, header, "+" tile or pencil.
- **A custom new tab extension is the fallback** if Mozilla's layout churn gets annoying. It uses `chrome_url_overrides.newtab` with Open-Meteo, signed unlisted on AMO and force-installed from a `file://` XPI via `ExtensionSettings`. It's fully declarative and doesn't depend on newtab class names. The cost is a one-time AMO signing round trip per version.
- **Autoconfig and custom widgets are dead ends:**
  - autoconfig is sandboxed on release, and editing the signed app bundle doesn't survive updates;
  - extension widgets on New Tab are limited to privileged (Mozilla-signed) extensions.

## Findings

### Nova is the active layout

- 162 ships `pref("browser.newtabpage.activity-stream.nova.enabled", true, locked)` and `pref("browser.nova.enabled", true, locked)` in `omni.ja` `defaults/preferences/firefox.js`. The add-on default is `false` (`lib/ActivityStream.sys.mjs`, `"nova.enabled"`), but the locked app default wins.
- `Base.render()` (`data/content/activity-stream.bundle.js`, search `if (novaEnabled) {`) renders the Nova layout:
  - `.nova-outer-wrapper > .container.nova-enabled`;
  - `aside.sidebar-inline-start`, which holds the Logo unless `prefs.hideLogo`;
  - `aside.sidebar-inline-end`, which holds `WidgetsSidebar`;
  - `main.content-main > .content` and `.content-full-width`, where the widgets live;
  - `menu.personalizeButtonWrapper.nova-enabled`, the pencil.
- The classic `showLogo: noSectionsEnabled || …` path the user found only applies when Nova is off.

### Option 1: built-in prefs

All names below are under `browser.newtabpage.activity-stream.`. Definitions are in `lib/ActivityStream.sys.mjs` (`PREFS_CONFIG`) and semantics in `common/WidgetsRegistry.mjs`.

| Pref | Semantics |
|---|---|
| `hideLogo` (bool, default false) | "Hide the Firefox logo on new tab". Nova checks `!prefs.hideLogo` before rendering `<Logo>`. **Tested: removes the logo.** |
| `logowordmark.alwaysVisible` | Classic only. |
| `widgets.enabled`, `widgets.system.enabled` | Master user and system gates. `FirefoxHome.Widgets.Enabled` sets the first (`Policies.sys.mjs`). |
| `widgets.clocks.enabled`, `widgets.system.clocks.enabled` | Clock widget, `defaultSize: "medium"`, `hasSidebar: false`. |
| `widgets.weather.enabled`, `widgets.system.weather.enabled` | Nova weather widget, `defaultSize: "small"`, `hasSidebar: true`. `FirefoxHome.Weather` sets this and `showWeather` (`Policies.sys.mjs`, comment "The Nova layout … binds the weather toggle to a different pref"). |
| `widgets.<id>.size` | `small`, `medium` or `large`. A user value beats trainhop beats `defaultSize` (`resolveWidgetSize`). **A `small` weather widget moves to the right-hand sidebar** (`resolveSidebarWidget`), so keep weather `medium` or `large` to keep it in the row next to the clock. |
| `widgets.order` | CSV of widget ids. The saved ids come first, then the rest in registry order (`getWidgetOrder`). The current value already has `clocks,weather`, so **the clock is already on the left** (tested). |
| `widgets.maximized`, `widgets.system.maximized` | Header expand toggle state. No layout control. |
| `weather.temperatureUnits` (`c`/`f`), `weather.display` (`simple`/`detailed`), `weather.query`, `weather.locationSearchEnabled` | Weather data and display. |
| `widgets.clocks.zones`, `widgets.clocks.hourFormat` | Clock content. |

What prefs can't do:

- **Header.** `.widgets-title-container` (the "Widgets" h1, expand button and ⋯ menu) renders whenever any widget is in the row. Search `className: "widgets-title-container"`; there's no pref.
- **The "+" add tile.** `widgets-add-button` renders unless `allWidgetsAdded`.
- **Pencil.** `.personalizeButtonWrapper` always renders.
- **Centering.** The row is a grid starting at the left of `.content-full-width`.

So prefs get you to "no logo, clock and weather side by side, left-aligned". Anything more needs CSS.

### Option 2: userContent.css, why it failed and how to fix it

The pipeline, from source:

1. The parent loads `<profile>/chrome/userContent.css` if `toolkit.legacyUserProfileCustomizations.stylesheets` is true and you're not in safe mode: `GlobalStyleSheetCache::InitFromProfile`, [layout/style/GlobalStyleSheetCache.cpp](https://github.com/mozilla-firefox/firefox/blob/main/layout/style/GlobalStyleSheetCache.cpp).
2. The parent passes the sheet's **file URL** to each content process: "Content processes have no permission to access profile directory, so we send the file URL instead." See [dom/ipc/ContentParent.cpp ~L2826-2833](https://github.com/mozilla-firefox/firefox/blob/main/dom/ipc/ContentParent.cpp). The child stores it via `GlobalStyleSheetCache::SetUserContentCSSURL` ([dom/ipc/ContentChild.cpp ~L1413-1417](https://github.com/mozilla-firefox/firefox/blob/main/dom/ipc/ContentChild.cpp)) and loads it itself. A failure is only logged (`FailureAction::LogToConsole`).
3. Every document outside a chrome docshell gets it: `MaybeAppend(IsInChromeDocShell() ? cache->GetUserChromeSheet() : cache->GetUserContentSheet())` in `Document::FillStyleSetUserAndUASheets`, [dom/base/Document.cpp ~L3509](https://github.com/mozilla-firefox/firefox/blob/main/dom/base/Document.cpp). **There is no exception for about:newtab, the privileged-about process, or train-hopped pages.**
4. The macOS content sandbox, at level 3, has no global read access. It allows only `(profile-subpath "/extensions")` and `(profile-subpath "/chrome")`: [security/sandbox/mac/SandboxPolicyContent.h ~L290-316](https://github.com/mozilla-firefox/firefox/blob/main/security/sandbox/mac/SandboxPolicyContent.h). The profile dir is passed as `-profile` and normalized: [Sandbox.mm ~L654](https://github.com/mozilla-firefox/firefox/blob/main/security/sandbox/mac/Sandbox.mm), [GeckoChildProcessHost.cpp ~L1215-1223](https://github.com/mozilla-firefox/firefox/blob/main/ipc/glue/GeckoChildProcessHost.cpp).
   - home-manager's `profiles.<name>.userContent` writes a `home.file` **symlink into /nix/store** ([mkFirefoxModule.nix ~L1209](https://github.com/nix-community/home-manager/blob/master/modules/programs/firefox/mkFirefoxModule.nix)). The content process is denied the read.
   - `userChrome.css` works as a symlink because the parent process isn't sandboxed.

Tests (headless 162):

- **Real file in `chrome/`** (`html,body{background:red!important}`): applied to `data:` pages, about:newtab, about:home and about:robots. It also applied with the profile under `~/Library/Application Support/…` (a path with a space), and with copies of this profile's prefs plus the 164 XPI.
- **The same file as a symlink to a path outside the profile:** not applied anywhere.
- **Widgets are light DOM.** The only `attachShadow` in the bundle is `ExternalComponentWrapper` (ASRouter messages and search). The only iframes belong to framed widgets (crossword, horoscopes, travel, solitaire).
- **Cascade.** User `!important` beats author `!important`, so the newtab CSS can't override these rules.

The fix is what the earlier `home.activation.firefoxUserContent` did: `install -m 644` a real file into `<profile>/chrome/`, then restart Firefox. The sheet is read once per process start. If it still seems to do nothing, add a canary rule (`html{outline:4px solid red!important}`) and check the Browser Console for a sheet load error.

Selectors, from the 164 bundle and `data/css/nova/activity-stream.css`. Rendered DOM (tested):

```
.widgets-section-container
  .widgets-title-container        (h1 "Widgets", #toggle-widgets-size-button, .widgets-header-context-menu ⋯)
  #widgets-container.widgets-container      (grid; children wrapped in display:contents divs)
    .widget-wrapper.large-widget[data-widget-id="clocks"]  > article.clocks-widget   (.widget-toolbar, .clocks-time)
    .widget-wrapper.large-widget[data-widget-id="weather"] > article.weather-widget  (.weather-context-menu-wrapper, .forecast-row, .forecast-footer)
    button.widgets-add-button
  moz-button.widgets-row-toggle
menu.personalizeButtonWrapper.nova-enabled
```

**Tested CSS.** Result: two 338×288 cards centered at 1440×900, clock left.

```css
@-moz-document url("about:newtab"), url("about:home") {
  .logo-and-wordmark-wrapper,
  .widgets-title-container,
  .widgets-add-button,
  .widgets-row-toggle,
  .personalizeButtonWrapper {
    display: none !important;
  }
  /* position:fixed resolves against a contained ancestor (container-type), so pin the height */
  .widgets-section-container {
    position: fixed !important;
    inset: 0 !important;
    height: 100vh !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
  }
  .widgets-container {
    grid-template-columns: repeat(2, calc(4 * var(--col-width) + 3 * var(--space-medium))) !important;
  }
  .widgets-container .widget-wrapper { grid-column: auto !important; }
  .widget-wrapper[data-widget-id="clocks"] { order: 1 !important; }
  .widget-wrapper[data-widget-id="weather"] { order: 2 !important; }
}
```

Optional additions, all tested:

- **Per-card menus:** hide `.clocks-widget .widget-toolbar` and `.weather-context-menu-wrapper`.
- **Hourly forecast:** hide `.weather-widget .forecast-row` and `.weather-widget .forecast-footer`. This leaves the weather card mostly empty at `large`.
- **Bigger time:** `.clocks-widget .clocks-time { font-size: … !important }`. At 5.5rem, "7:22 PM" overflowed the 338px card, so stay at about 4.5rem or below.
- **`@-moz-document`** is still allowed in user sheets. It worked in the test and keeps these generic class names off other sites.

Caveat: these class names come from a train-hopped add-on that Mozilla updates out of band. Expect breakage every few releases.

### Option 3: replace the new tab page

- **`browser.newtab.url`** was removed in Firefox 41 ([bug 1118285](https://bugzilla.mozilla.org/show_bug.cgi?id=1118285)). Today the URL is only settable from chrome JS via `AboutNewTab.newTabURL` ([browser/modules/AboutNewTab.sys.mjs ~L148-162](https://github.com/mozilla-firefox/firefox/blob/main/browser/modules/AboutNewTab.sys.mjs)).
- **Policies:**
  - `NewTabPage` only does `setAndLockPref("browser.newtabpage.enabled", param)`, which is on or blank (162 `Policies.sys.mjs`).
  - `Homepage` (`URL`, `StartPage`, `Locked`, …) covers the home page only, not new tabs.
  - No policy sets a new tab URL.
- **Extension (`chrome_url_overrides.newtab`):**
  - The page must be bundled; remote URLs aren't allowed. It gets normal web page powers ([MDN](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/manifest.json/chrome_url_overrides)).
  - Firefox sets `AboutNewTab.newTabURL` ([ext-url-overrides.js](https://github.com/mozilla-firefox/firefox/blob/main/browser/components/extensions/parent/ext-url-overrides.js)).
  - The first new tab shows a "keep changes?" doorhanger once. `userHasConfirmed` only skips it for distribution add-ons, or when there's no preferences location and disabling is forbidden. Newtab has a preferences location, so even force-installed add-ons get it once ([ExtensionControlledPopup.sys.mjs ~L118-136](https://github.com/mozilla-firefox/firefox/blob/main/browser/components/extensions/ExtensionControlledPopup.sys.mjs)).
  - **Signing:** release and beta require Mozilla signing. `xpinstall.signatures.required` only works on Developer Edition, Nightly and ESR. Self-distributed ("unlisted") add-ons go through automated validation and get signed. `web-ext sign` (v8+) handles unlisted submissions ([Extension Workshop](https://extensionworkshop.com/documentation/publish/signing-and-distribution-overview/)).
  - **Install:** `ExtensionSettings.install_url` accepts a `file:///` URL. "Firefox will update or re-install the extension whenever the XPI file at that path changes." `force_installed` prevents removal ([admin reference](https://firefox-admin-docs.mozilla.org/reference/policies/extensionsettings/)).
  - home-manager's `extensions.packages` only symlinks XPIs into the profile, so it still needs a signed XPI.
- **Weather source: Open-Meteo.** `https://api.open-meteo.com/v1/forecast?latitude=…&longitude=…&current=temperature_2m,weather_code&temperature_unit=fahrenheit&timezone=auto`. No API key for non-commercial use ([docs](https://open-meteo.com/en/docs)).
- **Autoconfig:**
  - `general.config.sandbox_enabled` defaults to true on beta and release ([nsReadConfig.cpp ~L152-156](https://github.com/mozilla-firefox/firefox/blob/main/extensions/pref/autoconfig/src/nsReadConfig.cpp)). A sandboxed cfg only gets pref functions, so you can't reach `AboutNewTab` without also flipping that default pref in the app bundle.
  - Both files live inside `/Applications/Firefox.app`. That breaks the bundle's code signature, and Mozilla's self-updater or `brew upgrade` can replace them. It's not declarative from home-manager with `package = null`. **Rejected.**
- **Verdict:** the extension is the only supported, update-proof replacement. It costs an AMO account and a signing round trip per change. The rest (the `file://` XPI, `force_installed`) is declarative.

### Option 4: custom, framed and extension widgets

- **Framed widgets** (`widgets.framed.endpoint.prod|stage`, `widgets.framed.allowedHostSuffixes` = `.mozgcp.net,.mozilla.com`, `widgets.framed.environment`). The document URLs come from Mozilla's Merino endpoint, and frames are restricted to those host suffixes and the page's `frame-src` CSP (`lib/ActivityStream.sys.mjs`, `lib/Widgets/FramedWidgetsFeed.sys.mjs`). They're for Mozilla-hosted widgets like crossword and solitaire, **not for user content**.
- **Extension widgets.**
  - `lib/Widgets/ExtensionWidgetsFeed.sys.mjs` shows widgets registered with toolkit `WidgetManager` (160+).
  - Registration comes from the manifest key `builtin_widget`, which is "available to privileged extensions", or `generated_widget`, for generated widget extensions only ([ext-builtin-widget.js](https://github.com/mozilla-firefox/firefox/blob/main/toolkit/components/extensions/parent/ext-builtin-widget.js)).
  - A self-signed AMO extension isn't privileged, so this path is closed for now. Bug [2070189](https://bugzilla.mozilla.org/show_bug.cgi?id=2070189), fixed in 161, made moz-extension widget frames possible.
  - Bug [2083959](https://bugzilla.mozilla.org/show_bug.cgi?id=2083959), fixed in 162, landed "Allow unprivileged WebExtensions to embed widgets in New Tab (by policy - API not exposed yet)". **Watch it:** once a public manifest key ships, a signed self-made extension could add a real clock or weather widget to New Tab.
- **Generated widgets and `AIControls.CustomWidgets`.**
  - The policy maps to `browser.ai.control.generatedWidgets` (162 `Policies.sys.mjs` L188).
  - The widgets are AI-generated from a prompt and stored as zips in `<profile>/generated-widgets/` (main `toolkit/components/widgets/GeneratedWidgetsProvider.sys.mjs`). They're gated by `widgets.generated.enabled` (default false).
  - The provider isn't in the 162 `omni.ja`, and it isn't a supported way to ship your own HTML. **Not usable.**

## Recommended implementation (home-manager)

Add this to `modules/firefox.nix`. It's a sketch: the prefs and CSS are the tested values.

```nix
let
  userContent = pkgs.writeText "userContent.css" ''
    @-moz-document url("about:newtab"), url("about:home") {
      .logo-and-wordmark-wrapper, .widgets-title-container, .widgets-add-button,
      .widgets-row-toggle, .personalizeButtonWrapper,
      .clocks-widget .widget-toolbar, .weather-context-menu-wrapper {
        display: none !important;
      }
      .widgets-section-container {
        position: fixed !important; inset: 0 !important; height: 100vh !important;
        display: flex !important; align-items: center !important; justify-content: center !important;
      }
      .widgets-container {
        grid-template-columns: repeat(2, calc(4 * var(--col-width) + 3 * var(--space-medium))) !important;
      }
      .widgets-container .widget-wrapper { grid-column: auto !important; }
      .widget-wrapper[data-widget-id="clocks"] { order: 1 !important; }
      .widget-wrapper[data-widget-id="weather"] { order: 2 !important; }
    }
  '';
in
{
  # copied, not linked: the macOS content sandbox only reads $PROFILE/chrome, and a /nix/store symlink resolves outside it
  home.activation.firefoxUserContent = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
    run mkdir -p "${profileDir}/chrome"
    run install -m 644 ${userContent} "${profileDir}/chrome/userContent.css"
  '';

  programs.firefox.profiles.default.settings = {
    "toolkit.legacyUserProfileCustomizations.stylesheets" = true;
    "browser.newtabpage.activity-stream.hideLogo" = true;
    "browser.newtabpage.activity-stream.widgets.enabled" = true;
    "browser.newtabpage.activity-stream.widgets.clocks.enabled" = true;
    "browser.newtabpage.activity-stream.widgets.clocks.size" = "large";
    "browser.newtabpage.activity-stream.widgets.weather.enabled" = true;
    # small would move weather into the right sidebar
    "browser.newtabpage.activity-stream.widgets.weather.size" = "large";
    "browser.newtabpage.activity-stream.weather.temperatureUnits" = "f";
    "browser.newtabpage.activity-stream.widgets.order" = "clocks,weather";
  };
}
```

Don't set `programs.firefox.profiles.default.userContent`: it creates a symlink. To turn off every other widget, either keep the existing `widgets.<id>.enabled = false` list or use `FirefoxHome.Widgets.Blocked = [ … ]`. `Blocked` sets locked default prefs (162 `Policies.sys.mjs`, `param.Widgets.Blocked`).

## Open questions

- I couldn't reproduce "a real file had no effect". The likely explanations are that Firefox was started while the file was still a symlink, or an earlier generation removed or overwrote the file. Confirm with the canary rule after the next switch and restart.
- The `.widgets-section-container` fixed overlay covers the whole page. Nothing else is visible, so that's fine, but clicks on the empty area hit the container. Hidden menus aren't reachable, so change settings via prefs.
- Weather location comes from Mozilla's IP geolocation via Merino. The test instance showed "Barberton" and the real one shows "Birmingham". If it's wrong, set `weather.query` (and possibly `weather.locationSearchEnabled`).
- Class names may change with the next train-hop (`browser.newtabpage.trainhopAddonDeployment.version`). Re-check this note when the version moves.
