-- parsers come prebuilt from nix (nvim-treesitter.withAllGrammars), so nothing to install here.
-- the main branch of nvim-treesitter doesn't start highlighting itself; start it per buffer
vim.api.nvim_create_autocmd("FileType", {
  callback = function(args)
    if pcall(vim.treesitter.start, args.buf) then
      vim.bo[args.buf].indentexpr = "v:lua.require'nvim-treesitter'.indentexpr()"
    end
  end,
})
