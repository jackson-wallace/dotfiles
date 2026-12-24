{
  flake.modules.homeManager.firefox =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      inherit (pkgs.stdenv.hostPlatform) isDarwin;
      amo = slug: "https://addons.mozilla.org/firefox/downloads/latest/${slug}/latest.xpi";
      home = config.home.homeDirectory;
      profileDir = "${home}/${lib.removePrefix "${home}/" config.programs.firefox.profilesPath}/default";

      # selectors come from the train-hopped newtab add-on (see docs/research/firefox-newtab.md);
      # mozilla ships it out of band, so expect them to break every few releases
      userContent = pkgs.writeText "userContent.css" ''
        @-moz-document url("about:newtab"), url("about:home") {
          .logo-and-wordmark-wrapper,
          .widgets-title-container,
          .widgets-add-button,
          .widgets-row-toggle,
          .personalizeButtonWrapper,
          .clocks-widget .widget-toolbar,
          .weather-context-menu-wrapper {
            display: none !important;
          }
          /* position:fixed resolves against a contained ancestor, so pin the height */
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
      '';
    in
    {
      # copied, not linked: the macOS content sandbox only reads <profile>/chrome,
      # and a /nix/store symlink resolves outside it
      home.activation.firefoxUserContent = lib.hm.dag.entryAfter [ "linkGeneration" ] ''
        run mkdir -p "${profileDir}/chrome"
        run install -m 644 ${userContent} "${profileDir}/chrome/userContent.css"
      '';

      # after linkGeneration so the profile exists before Firefox's first launch;
      # Firefox self-updates, so never upgrade here
      home.activation.firefoxCask = lib.mkIf isDarwin (
        lib.hm.dag.entryAfter [ "linkGeneration" ] ''
          if [ ! -d /Applications/Firefox.app ]; then
            run /opt/homebrew/bin/brew install --cask firefox
          fi
        ''
      );

      programs.firefox = {
        enable = true;
        # darwin uses Mozilla's build from the brew cask
        package = lib.mkIf isDarwin null;
        configPath = lib.mkIf (!isDarwin) "${config.xdg.configHome}/mozilla/firefox";

        policies = {
          DisableTelemetry = true;
          DisableFirefoxStudies = true;
          DisablePocket = true;
          DisableFirefoxAccounts = true;
          DisableProfileImport = true;
          DontCheckDefaultBrowser = true;
          PasswordManagerEnabled = false;
          OfferToSaveLogins = false;
          AIControls.SidebarChatbot = {
            Value = "blocked";
            Locked = true;
          };
          FirefoxHome = {
            Search = false;
            TopSites = false;
            SponsoredTopSites = false;
            Highlights = false;
            Pocket = false;
            Stories = false;
            SponsoredPocket = false;
            SponsoredStories = false;
            Snippets = false;
            Locked = true;
          };
          UserMessaging = {
            ExtensionRecommendations = false;
            FeatureRecommendations = false;
            MoreFromMozilla = false;
            SkipOnboarding = true;
            UrlbarInterventions = false;
          };
          ExtensionSettings = {
            "uBlock0@raymondhill.net" = {
              install_url = amo "ublock-origin";
              installation_mode = "force_installed";
            };
            "{d634138d-c276-4fc8-924b-40a0ea21d284}" = {
              install_url = amo "1password-x-password-manager";
              installation_mode = "force_installed";
            };
            # "Dark" theme
            "{7cbdf3df-936d-4b13-811f-320bf981f801}" = {
              install_url = amo "nicedarktheme";
              installation_mode = "force_installed";
            };
          };
        };

        profiles.default = {
          isDefault = true;

          # no pref hides the macOS traffic lights; aerospace manages windows
          userChrome = lib.mkIf isDarwin ''
            .titlebar-buttonbox-container,
            .titlebar-spacer[type="pre-tabs"] {
              display: none !important;
            }
          '';

          search = {
            force = true;
            default = "google";
            order = [
              "google"
              "ddg"
            ];
            engines = builtins.listToAttrs (
              map
                (id: {
                  name = id;
                  value.metaData.hidden = true;
                })
                [
                  "bing"
                  "amazondotcom-us"
                  "ebay"
                  "wikipedia"
                  "perplexity"
                ]
            );
          };

          settings = {
            # dark
            "extensions.activeThemeID" = "{7cbdf3df-936d-4b13-811f-320bf981f801}";
            "layout.css.prefers-color-scheme.content-override" = 0;

            # horizontal tabs; set explicitly since prefs.js keeps the old vertical values
            "sidebar.verticalTabs" = false;
            "sidebar.visibility" = "hide-sidebar";

            # declutter
            "browser.compactmode.show" = true;
            "browser.uidensity" = 1;
            # macOS: tabs share the titlebar with the traffic lights; sway: no client-side decorations
            "browser.tabs.inTitlebar" = if isDarwin then 1 else 0;
            "browser.toolbars.bookmarks.visibility" = "never";
            "browser.tabs.firefox-view" = false;
            "browser.aboutwelcome.enabled" = false;
            "browser.shell.checkDefaultBrowser" = false;
            "browser.newtabpage.activity-stream.showSponsored" = false;
            "browser.newtabpage.activity-stream.showSponsoredTopSites" = false;
            "browser.urlbar.suggest.quicksuggest.sponsored" = false;
            "browser.urlbar.suggest.quicksuggest.nonsponsored" = false;

            # startup: restore session
            "browser.startup.page" = 3;
            "browser.startup.homepage" = "about:blank";

            # new tab: clock and weather only
            "browser.newtabpage.enabled" = true;
            "browser.newtabpage.activity-stream.showSearch" = false;
            "browser.newtabpage.activity-stream.feeds.section.topstories" = false;
            "browser.newtabpage.activity-stream.feeds.topsites" = false;
            "browser.newtabpage.activity-stream.showWeather" = true;
            "browser.newtabpage.activity-stream.system.showWeather" = true;
            "browser.newtabpage.activity-stream.weather.temperatureUnits" = "f";
            "browser.newtabpage.activity-stream.widgets.enabled" = true;
            "browser.newtabpage.activity-stream.widgets.system.enabled" = true;
            "browser.newtabpage.activity-stream.widgets.clocks.enabled" = true;
            "browser.newtabpage.activity-stream.widgets.system.clocks.enabled" = true;
            "browser.newtabpage.activity-stream.widgets.clocks.size" = "large";
            "browser.newtabpage.activity-stream.widgets.weather.enabled" = true;
            # small moves weather into the right sidebar
            "browser.newtabpage.activity-stream.widgets.weather.size" = "large";
            "browser.newtabpage.activity-stream.widgets.order" = "clocks,weather";
            # the logowordmark pref is ignored by the current newtab layout
            "browser.newtabpage.activity-stream.hideLogo" = true;
          }
          # firefox rolls out new widgets enabled, so turn off every widget except clocks and weather
          // lib.genAttrs (map (w: "browser.newtabpage.activity-stream.widgets.${w}.enabled") [
            "crossword"
            "focusTimer"
            "horoscopes"
            "lists"
            "pictureOfTheDay"
            "privacy"
            "recentSearches"
            "solitaire"
            "sportsWidget"
            "stocks"
            "travel"
            "wrexhamAFC"
          ]) (_: false)
          // {

            # privacy
            "browser.contentblocking.category" = "strict";
            "dom.security.https_only_mode" = true;
            "dom.private-attribution.submission.enabled" = false;
            "browser.crashReports.unsubmittedCheck.autoSubmit2" = false;
            "breakpad.reportURL" = "";

            # passwords handled by 1password
            "signon.rememberSignons" = false;
            "signon.autofillForms" = false;
            "signon.generation.enabled" = false;
          };
        };
      };
    };
}
