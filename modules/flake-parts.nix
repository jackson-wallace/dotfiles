{ inputs, ... }:
{
  imports = [
    inputs.flake-parts.flakeModules.modules
    inputs.home-manager.flakeModules.home-manager
  ];

  systems = [
    "aarch64-darwin"
    "x86_64-linux"
  ];

  # declared empty so hosts can import them before any feature writes to them
  flake.modules.homeManager = {
    base = { };
    darwin = { };
    work = { };
    desktop = { };
    claude-auto = { };
  };
  flake.modules.nixos = {
    base = { };
    desktop = { };
  };
}
