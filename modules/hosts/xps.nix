{ inputs, ... }:
{
  flake.nixosConfigurations.xps = inputs.nixpkgs.lib.nixosSystem {
    modules = [
      ../../hosts/xps/configuration.nix
      inputs.nixos-hardware.nixosModules.dell-xps-13-7390
      inputs.rex.nixosModules.default
      inputs.home-manager.nixosModules.home-manager
      {
        home-manager.users.jackson.imports = [
          ../../home
          ../../home/sway.nix
        ];
        home-manager.extraSpecialArgs = {
          username = "jackson";
          isWork = false;
          claudeAutoMode = true;
        };
        home-manager.backupFileExtension = "hm-bak";
      }
    ];
  };
}
