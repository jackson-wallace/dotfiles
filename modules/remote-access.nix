{ inputs, ... }:
{
  # rex over tailscale; key-only ssh
  flake.modules.nixos.base = {
    imports = [ inputs.rex.nixosModules.default ];

    services.openssh = {
      enable = true;
      settings = {
        PasswordAuthentication = false;
        KbdInteractiveAuthentication = false;
        PermitRootLogin = "no";
      };
    };
    services.tailscale.enable = true;

    services.rex.loginServer = {
      enable = true;
      accounts.jackson.principals = [ "tailscale:jackson-wallace@github" ];
      tailscaleServe.enable = true;
    };
  };
}
