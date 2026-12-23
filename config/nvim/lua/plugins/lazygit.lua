require("telescope").load_extension("lazygit")

vim.keymap.set("n", "<leader>lg", "<cmd>LazyGit<cr>", { desc = "Open lazygit" })
