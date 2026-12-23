{
  flake.modules.nixos.desktop =
    { pkgs, ... }:
    {
      programs.sway = {
        enable = true;
        wrapperFeatures.gtk = true;
        extraPackages = [ ];
      };

      services.greetd = {
        enable = true;
        settings.default_session.command = "${pkgs.tuigreet}/bin/tuigreet --time --remember --cmd sway";
      };
    };

  flake.modules.homeManager.desktop =
    { pkgs, link, ... }:
    {
      home.packages = with pkgs; [
        # desktop
        fuzzel
        i3status-rust
        mako
        libnotify
        swaylock
        swayidle
        grim
        slurp
        wl-clipboard
        brightnessctl
        bluetuith

        # apps
        ghostty
        nerd-fonts.jetbrains-mono
      ];

      fonts.fontconfig.enable = true;

      xdg.configFile = {
        sway.source = link "config/sway";
        fuzzel.source = link "config/fuzzel";
        i3status-rust.source = link "config/i3status-rust";
        mako.source = link "config/mako";
      };
    };
}
