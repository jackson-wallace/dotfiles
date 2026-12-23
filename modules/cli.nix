{
  flake.modules.homeManager.base =
    { pkgs, link, ... }:
    {
      home.packages = with pkgs; [
        btop
        fastfetch
        fd
        fzf
        gh
        git
        grpcurl
        kubectl
        kubernetes-helm
        lazygit
        oras
        ripgrep
        skopeo
        tmux
        tree
        yq-go
        tree-sitter
      ];

      xdg.configFile = {
        nvim.source = link "config/nvim";
        ghostty.source = link "config/ghostty";
        git.source = link "config/git";
        tmux.source = link "config/tmux";
      };

      home.file.".local/scripts".source = link "scripts";

      home.sessionPath = [
        "$HOME/bin"
        "$HOME/.local/bin"
        "$HOME/.local/scripts"
        "$HOME/go/bin"
      ];
    };
}
