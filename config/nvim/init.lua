-- Plugins are installed by nix (modules/neovim.nix); lua/plugins/*.lua only configures them

require("options")
require("keybinds")

for _, file in ipairs(vim.fn.glob(vim.fn.stdpath("config") .. "/lua/plugins/*.lua", false, true)) do
  require("plugins." .. vim.fn.fnamemodify(file, ":t:r"))
end

-- Enable every LSP configured in lsp/
local servers = {}
for _, file in ipairs(vim.fn.glob(vim.fn.stdpath("config") .. "/lsp/*.lua", false, true)) do
  table.insert(servers, vim.fn.fnamemodify(file, ":t:r"))
end
vim.lsp.enable(servers)
