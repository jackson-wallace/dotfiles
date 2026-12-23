{ inputs, config, ... }:
{
  flake.homeConfigurations."jwallace@Jwallace-Macbook16" =
    inputs.home-manager.lib.homeManagerConfiguration
      {
        pkgs = inputs.nixpkgs.legacyPackages.aarch64-darwin;
        modules = with config.flake.modules.homeManager; [
          base
          darwin
          work
          { home.username = "jwallace"; }
        ];
      };
}
