{
  flake.modules.homeManager.base =
    { config, lib, pkgs, ... }:
    {
      # live symlink into the repo so edits apply without a switch
      _module.args.link =
        path: config.lib.file.mkOutOfStoreSymlink "${config.home.homeDirectory}/repos/dotfiles/${path}";

      home.homeDirectory =
        if pkgs.stdenv.hostPlatform.isDarwin then
          "/Users/${config.home.username}"
        else
          "/home/${config.home.username}";
      home.stateVersion = "25.11";

      programs.home-manager.enable = true;

      nix.package = lib.mkDefault pkgs.nix;
      nix.settings.experimental-features = [ "nix-command" "flakes" ];
    };
}
