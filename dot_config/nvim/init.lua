vim.pack.add({
    "https://github.com/nvim-lua/plenary.nvim",

    "https://github.com/stevearc/oil.nvim",

    "https://github.com/nvim-telescope/telescope.nvim",

    "https://github.com/neovim/nvim-lspconfig",

    {
        src = "https://github.com/Saghen/blink.cmp",
        version = "v1",
    },

    "https://github.com/nvim-treesitter/nvim-treesitter",

    "https://github.com/lewis6991/gitsigns.nvim",

    "https://github.com/stevearc/conform.nvim",

    "https://github.com/nvim-mini/mini.icons",
})

-- configuration --

vim.opt.fillchars:append({
    eob = " ",
})

vim.opt.number = true
vim.opt.relativenumber = true
vim.opt.cursorline = true

vim.api.nvim_set_hl(0, "CursorLineNr", {
    fg = "#FF6B00",
    bold = true,
})

vim.api.nvim_set_hl(0, "CursorLine", {
    bg = "#1F1712",
})

require("telescope").setup({})

require("gitsigns").setup()

require("blink.cmp").setup({
    keymap = {
        preset = "super-tab",
    },

    fuzzy = {
        implementation = "lua",
    },
})

vim.lsp.config("*", {
    capabilities = require("blink.cmp").get_lsp_capabilities(),
})

vim.lsp.enable("gopls")

require("nvim-treesitter").setup({})

vim.api.nvim_create_autocmd("FileType", {
    pattern = { "go" },
    callback = function()
        vim.treesitter.start()
    end,
})

require("conform").setup({
    formatters_by_ft = {
        go = { "gofmt" },
    },
})

require("mini.icons").setup()

require("oil").setup({
    columns = {
        "icon",
    },

    view_options = {
        show_hidden = false,

        is_hidden_file = function(name, bufnr)
            if name == ".." then
                return false
            end

            return name:match("^%.") ~= nil
        end,

        natural_order = true,
        case_insensitive = true,

        sort = {
            { "type", "asc" },
            { "name", "asc" },
        },
    },
})

local group = vim.api.nvim_create_augroup("GoSavePipeline", {
    clear = true,
})

vim.api.nvim_create_autocmd("BufWritePre", {
    group = group,
    pattern = "*.go",

    callback = function(args)
        local client = vim.lsp.get_clients({
            bufnr = args.buf,
            name = "gopls",
        })[1]

        -- 1. Organize imports through gopls
        if client and client:supports_method("textDocument/codeAction") then
            local params = vim.lsp.util.make_range_params(
                0,
                client.offset_encoding
            )

            params.context = {
                only = { "source.organizeImports" },
                diagnostics = {},
            }

            local response, err = client:request_sync(
                "textDocument/codeAction",
                params,
                3000,
                args.buf
            )

            if err then
                vim.notify(
                    "gopls organize imports failed: " .. err,
                    vim.log.levels.WARN
                )
            else
                for _, action in ipairs((response and response.result) or {}) do
                    if action.edit then
                        vim.lsp.util.apply_workspace_edit(
                            action.edit,
                            client.offset_encoding
                        )
                    end
                end
            end
        end

        -- 2. Format through Conform
        require("conform").format({
            bufnr = args.buf,
            async = false,
            timeout_ms = 3000,
            lsp_format = "never",
        })
    end,
})

vim.api.nvim_create_autocmd("BufWritePre", {
    group = group,
    pattern = "*.go",

    callback = function(args)
        local client = vim.lsp.get_clients({
            bufnr = args.buf,
            name = "gopls",
        })[1]

        if not client then
            return
        end

        if not client:supports_method("textDocument/codeAction") then
            return
        end

        local params = vim.lsp.util.make_range_params(
            0,
            client.offset_encoding
        )

        params.context = {
            only = { "source.organizeImports" },
            diagnostics = {},
        }

        local response, err = client:request_sync(
            "textDocument/codeAction",
            params,
            3000,
            args.buf
        )

        if err then
            vim.notify(
                "gopls organize imports failed: " .. err,
                vim.log.levels.WARN
            )
            return
        end

        for _, action in ipairs((response and response.result) or {}) do
            if action.edit then
                vim.lsp.util.apply_workspace_edit(
                    action.edit,
                    client.offset_encoding
                )
            end
        end
    end,
})

-- Hotkeys --

vim.keymap.set("n", "-", "<CMD>Oil<CR>", {
    desc = "Open parent directory",
})

local builtin = require("telescope.builtin")

local function launch_target()
    local args = vim.v.argf

    if #args ~= 1 then
        return nil
    end

    return args[1]
end

vim.keymap.set("n", "<leader>ff", function()
    local target = launch_target()

    if not target then
        builtin.find_files()
        return
    end

    if vim.fn.isdirectory(target) == 1 then
        builtin.find_files({
            cwd = target,
        })
    else
        builtin.find_files({
            search_dirs = { target },
        })
    end
end, {
    desc = "Find files",
})

vim.keymap.set("n", "<leader>fg", function()
    local target = launch_target()

    if not target then
        builtin.live_grep()
        return
    end

    if vim.fn.isdirectory(target) == 1 then
        builtin.live_grep({
            cwd = target,
        })
    else
        builtin.live_grep({
            search_dirs = { target },
        })
    end
end, {
    desc = "Find text",
})

vim.keymap.set("n", "<leader>fb", builtin.buffers, {
    desc = "Find buffers",
})

vim.keymap.set("n", "<leader>fr", builtin.registers, {
    desc = "Find registers",
})

vim.keymap.set("n", "<leader>ti", "<cmd>InspectTree<CR>", {
    desc = "Inspect Tree-sitter tree",
})

local function close_floats()
    local closed = false

    for _, win in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
        if vim.api.nvim_win_is_valid(win) then
            local config = vim.api.nvim_win_get_config(win)

            if config.relative ~= "" then
                pcall(vim.api.nvim_win_close, win, false)
                closed = true
            end
        end
    end

    return closed
end

vim.keymap.set("n", "<Esc>", function()
    if close_floats() then
        return
    end

    vim.cmd("quit")
end, {
    desc = "Close popup or window",
})

-- Save
vim.keymap.set({ "n", "i" }, "<C-s>", function()
    vim.cmd("write")
end, {
    desc = "Save file",
})

-- Undo
vim.keymap.set("n", "<C-z>", "u", {
    desc = "Undo",
})

vim.keymap.set("i", "<C-z>", "<C-o>u", {
    desc = "Undo",
})

-- Redo
vim.keymap.set("n", "<C-y>", "<C-r>", {
    desc = "Redo",
})

vim.keymap.set("i", "<C-y>", "<C-o><C-r>", {
    desc = "Redo",
})

local terminal_buf = nil
local terminal_win = nil

local function toggle_terminal()
  -- Terminal is currently visible -> hide its window.
  if terminal_win and vim.api.nvim_win_is_valid(terminal_win) then
    vim.api.nvim_win_hide(terminal_win)
    terminal_win = nil
    return
  end

  -- Create a new bottom split.
  vim.cmd("botright split")
  terminal_win = vim.api.nvim_get_current_win()

  -- Reuse the existing terminal buffer if it is still alive.
  if terminal_buf and vim.api.nvim_buf_is_valid(terminal_buf) then
    vim.api.nvim_win_set_buf(terminal_win, terminal_buf)
  else
    vim.cmd("terminal")
    terminal_buf = vim.api.nvim_get_current_buf()
  end

  vim.cmd("startinsert")
end

vim.api.nvim_create_user_command("ToggleTerminal", toggle_terminal, {})

-- Open terminal from Normal mode.
vim.keymap.set(
  "n",
  "<S-Tab>",
  "<cmd>ToggleTerminal<CR>",
  { desc = "Toggle terminal" }
)

-- Close terminal while typing inside it.
vim.keymap.set(
  "t",
  "<S-Tab>",
  [[<C-\><C-n><cmd>ToggleTerminal<CR>]],
  { desc = "Toggle terminal" }
)

-- My plugins --

require("project_state").setup()
