{ inputs, config, ... }:
{
  flake.homeConfigurations."jacks@mac" = inputs.home-manager.lib.homeManagerConfiguration {
    pkgs = inputs.nixpkgs.legacyPackages.aarch64-darwin;
    modules = with config.flake.modules.homeManager; [
      base
      darwin
      firefox
      { home.username = "jacks"; }
    ];
  };
}
