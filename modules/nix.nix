{
  flake.modules.nixos.base =
    { pkgs, ... }:
    {
      nix.settings.experimental-features = [
        "nix-command"
        "flakes"
      ];
      nix.gc = {
        automatic = true;
        dates = "weekly";
        options = "--delete-older-than 14d";
      };
      environment.systemPackages = [ pkgs.git ];
    };

  flake.modules.homeManager.base =
    { lib, pkgs, ... }:
    {
      nix.package = lib.mkDefault pkgs.nix;
      nix.settings.experimental-features = [
        "nix-command"
        "flakes"
      ];
    };
}
