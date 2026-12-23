{ inputs, config, ... }:
{
  flake.homeConfigurations."jacks@mac" = inputs.home-manager.lib.homeManagerConfiguration {
    pkgs = inputs.nixpkgs.legacyPackages.aarch64-darwin;
    modules = [ ../../home ] ++ (with config.flake.modules.homeManager; [ base darwin ]);
    extraSpecialArgs = {
      username = "jacks";
      isWork = false;
      claudeAutoMode = false;
    };
  };
}
