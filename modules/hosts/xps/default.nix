{ inputs, config, ... }:
let
  inherit (config.flake.modules) nixos homeManager;
in
{
  flake.nixosConfigurations.xps = inputs.nixpkgs.lib.nixosSystem {
    modules = [
      nixos.base
      nixos.desktop
      ./_hardware-configuration.nix
      inputs.nixos-hardware.nixosModules.dell-xps-13-7390
      inputs.home-manager.nixosModules.home-manager
      (
        { pkgs, ... }:
        {
          boot.loader.systemd-boot.enable = true;
          boot.loader.efi.canTouchEfiVariables = true;

          networking.hostName = "xps";
          networking.networkmanager.enable = true;
          hardware.bluetooth.enable = true;

          services.automatic-timezoned.enable = true;
          i18n.defaultLocale = "en_US.UTF-8";

          users.users.jackson = {
            isNormalUser = true;
            extraGroups = [
              "wheel"
              "networkmanager"
              "video"
            ];
            shell = pkgs.zsh;
            openssh.authorizedKeys.keys = [
              # paste Rex public key here
            ];
          };

          home-manager.users.jackson.imports = with homeManager; [
            base
            desktop
            firefox
            claude-auto
          ];
          home-manager.backupFileExtension = "hm-bak";

          # match the nixos release the installer used; never bump after install
          system.stateVersion = "26.05";
        }
      )
    ];
  };
}
