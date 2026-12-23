{
  flake.modules.nixos.base = {
    virtualisation.docker.enable = true;
    users.users.jackson.extraGroups = [ "docker" ];
  };
}
