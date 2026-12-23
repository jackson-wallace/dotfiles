{
  flake.modules.homeManager.darwin =
    { lib, link, ... }:
    {
      xdg.configFile = {
        aerospace.source = link "config/aerospace";
        karabiner.source = link "config/karabiner";
      };

      home.sessionPath = lib.mkAfter [ "$HOME/Library/pnpm" ];
      home.sessionVariables.PNPM_HOME = "$HOME/Library/pnpm";

      programs.zsh.profileExtra = ''
        eval "$(/opt/homebrew/bin/brew shellenv zsh)"
        # keep the nix profile ahead of homebrew so nix-managed tools always win
        export PATH="$HOME/.nix-profile/bin:$PATH"
      '';
    };
}
