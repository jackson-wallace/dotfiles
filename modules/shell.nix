{
  flake.modules.nixos.base.programs.zsh.enable = true;

  flake.modules.homeManager.base = {
    programs.zsh = {
      enable = true;
      localVariables = {
        VI_MODE_RESET_PROMPT_ON_CHANGE = true;
        VI_MODE_SET_CURSOR = true;
      };
      oh-my-zsh = {
        enable = true;
        theme = "robbyrussell";
        plugins = [
          "git"
          "vi-mode"
        ];
      };
      shellAliases = {
        ta = "tmux attach";
        tt = "tmux attach -t";
        tl = "tmux list-sessions";
        tn = "tmux new-session -s";
        lg = "lazygit";
        ld = "lazydocker";
        k = "kubectl";
      };
      initContent = ''
        bindkey -v
        bindkey -s ^f "tmux-sessionizer\n"

        hp() {
          local selected
          selected=$(history 1 | awk '{$1="";print substr($0,2)}' | fzf --tac --no-sort --height=40% --reverse --prompt="History > ")
          if [[ -n "$selected" ]]; then
            print -z "$selected"
          fi
        }

        [[ $commands[kubectl] ]] && source <(kubectl completion zsh)
      '';
    };
  };
}
