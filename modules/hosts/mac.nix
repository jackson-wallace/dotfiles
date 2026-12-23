{ inputs, ... }:
{
  flake.homeConfigurations."jacks@mac" = inputs.home-manager.lib.homeManagerConfiguration {
    pkgs = inputs.nixpkgs.legacyPackages.aarch64-darwin;
    modules = [ ../../home ];
    extraSpecialArgs = {
      username = "jacks";
      isWork = false;
      claudeAutoMode = false;
    };
  };
}
