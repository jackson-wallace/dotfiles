{
  flake.modules.homeManager.base =
    { pkgs, ... }:
    {
      programs.neovim = {
        enable = true;
        # init.lua lives in config/nvim (live-linked); load HM's generated lua via the wrapper instead
        sideloadInitLua = true;
        withNodeJs = false;
        withPython3 = false;
        withRuby = false;
        plugins = with pkgs.vimPlugins; [
          cmp-nvim-lsp
          cmp_luasnip
          comment-nvim
          friendly-snippets
          gitsigns-nvim
          lazygit-nvim
          luasnip
          markdown-preview-nvim
          mini-icons
          mini-surround
          none-ls-nvim
          nvim-autopairs
          nvim-cmp
          nvim-treesitter.withAllGrammars
          nvim-ts-autotag
          oil-nvim
          plenary-nvim
          telescope-nvim
          telescope-ui-select-nvim
          vague-nvim
        ];
      };
    };
}
