{
  # caps: esc on tap, ctrl on hold; esc: caps
  flake.modules.nixos.desktop = {
    services.kanata = {
      enable = true;
      keyboards.default.config = builtins.readFile ../config/kanata/kanata.kbd;
      # needed so tap-hold-press sees other keys and triggers ctrl
      keyboards.default.extraDefCfg = "process-unmapped-keys yes";
    };
  };
}
