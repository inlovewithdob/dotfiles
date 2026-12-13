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

    "https://github.com/nvim-lualine/lualine.nvim",

    "https://github.com/akinsho/bufferline.nvim",

    "https://github.com/rmagatti/auto-session",

    "https://github.com/christoomey/vim-tmux-navigator",

    "https://github.com/mfussenegger/nvim-dap",

    "https://github.com/leoluz/nvim-dap-go",

    "https://github.com/igorlfs/nvim-dap-view",

    "https://github.com/nvim-neotest/nvim-nio",

    "https://github.com/nvim-neotest/neotest",

    {
        src = "https://github.com/fredrikaverpil/neotest-golang",
        version = vim.version.range("*"),
    },

    "https://github.com/folke/trouble.nvim",
})

-- configuration --

vim.opt.fillchars:append({
    eob = " ",
})

vim.opt.number = true
vim.opt.relativenumber = true
vim.opt.cursorline = true
vim.opt.clipboard = "unnamedplus"

vim.opt.autoread = true
vim.opt.splitbelow = true
vim.opt.splitright = true

-- Project sessions --

-- Project mode exists only for `nvim <directory>`.
local project_root = nil

if #vim.v.argf == 1 and vim.fn.isdirectory(vim.v.argf[1]) == 1 then
    project_root = vim.fs.normalize(vim.v.argf[1])

    -- auto-session creates a new session only when cwd matches the directory.
    vim.api.nvim_set_current_dir(project_root)
end

-- Terminal buffers are not restored.
vim.opt.sessionoptions:remove("terminal")

-- Plain `nvim` also uses the session of the current directory,
-- except in the home and root directories.
local session_enabled = project_root ~= nil

if #vim.v.argf == 0 then
    local cwd = vim.fs.normalize(vim.fn.getcwd())
    session_enabled = cwd ~= vim.fs.normalize("~") and cwd ~= "/"
end

require("auto-session").setup({
    enabled = session_enabled,
})

-- Reload files changed on disk (e.g. by an agent). Neovim checks files only
-- on events, so poll :checktime once a second; with 'autoread' it reloads
-- every buffer without unsaved changes.
local external_change_timer = vim.uv.new_timer()

external_change_timer:start(
    1000,
    1000,
    vim.schedule_wrap(function()
        -- Only in Normal mode; otherwise retry on the next tick.
        if vim.api.nvim_get_mode().mode ~= "n" then
            return
        end

        pcall(vim.cmd, "checktime")
    end)
)

local external_change_group = vim.api.nvim_create_augroup(
    "ExternalChangeReload",
    { clear = true }
)

-- A deleted file is reported by every check, so notify about it once.
local deleted_notified = {}

-- Replaces the blocking prompt for changes that 'autoread' does not handle.
vim.api.nvim_create_autocmd("FileChangedShell", {
    group = external_change_group,
    callback = function(event)
        local name = vim.fn.fnamemodify(event.file, ":~:.")
        local reason = vim.v.fcs_reason

        if reason ~= "deleted" then
            deleted_notified[event.buf] = nil
        end

        if reason == "conflict" then
            vim.notify(
                name .. " changed on disk; unsaved changes kept (:e! loads disk version)",
                vim.log.levels.WARN
            )
        elseif reason == "deleted" then
            if not deleted_notified[event.buf] then
                deleted_notified[event.buf] = true
                vim.notify(name .. " was deleted on disk.", vim.log.levels.WARN)
            end
        elseif reason == "changed" then
            vim.v.fcs_choice = "reload"
        end
    end,
})

vim.api.nvim_create_autocmd({ "BufReadPost", "BufWritePost", "BufWipeout" }, {
    group = external_change_group,
    callback = function(event)
        deleted_notified[event.buf] = nil
    end,
})

vim.api.nvim_create_autocmd("VimLeavePre", {
    group = external_change_group,
    callback = function()
        if external_change_timer:is_active() then
            external_change_timer:stop()
        end

        if not external_change_timer:is_closing() then
            external_change_timer:close()
        end
    end,
})

dofile(vim.fn.expand(
    "~/.config/theme/generated/neovim/cyberpunk-dark.lua"
))

require("telescope").setup({})

require("gitsigns").setup({
    -- Hunk keymaps exist only in buffers tracked by git.
    on_attach = function(bufnr)
        local gitsigns = require("gitsigns")

        local function map(lhs, rhs, desc)
            vim.keymap.set("n", lhs, rhs, {
                buffer = bufnr,
                desc = desc,
            })
        end

        map("]h", function()
            gitsigns.nav_hunk("next")
        end, "Git: next hunk")

        map("[h", function()
            gitsigns.nav_hunk("prev")
        end, "Git: previous hunk")

        map("<leader>hp", gitsigns.preview_hunk, "Git: preview hunk")
        map("<leader>hs", gitsigns.stage_hunk, "Git: stage / unstage hunk")
        map("<leader>hr", gitsigns.reset_hunk, "Git: reset hunk")
        map("<leader>hS", gitsigns.stage_buffer, "Git: stage file")

        map("<leader>hb", function()
            gitsigns.blame_line({ full = true })
        end, "Git: blame line")

        map("<leader>hd", gitsigns.diffthis, "Git: diff file against index")
    end,
})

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

-- Make lua_ls aware of the Neovim API (recommended setup from nvim-lspconfig),
-- unless the project has its own .luarc.json.
vim.lsp.config("lua_ls", {
    on_init = function(client)
        if client.workspace_folders then
            local path = client.workspace_folders[1].name

            if path ~= vim.fn.stdpath("config")
                and (vim.uv.fs_stat(path .. "/.luarc.json")
                    or vim.uv.fs_stat(path .. "/.luarc.jsonc"))
            then
                return
            end
        end

        client.config.settings.Lua = vim.tbl_deep_extend("force", client.config.settings.Lua, {
            runtime = {
                version = "LuaJIT",
                path = {
                    "lua/?.lua",
                    "lua/?/init.lua",
                },
            },
            workspace = {
                checkThirdParty = false,
                library = {
                    vim.env.VIMRUNTIME,
                },
            },
        })
    end,
    settings = {
        Lua = {},
    },
})

-- pyright (1.1.412 with Nvim 0.12.5) answers pull diagnostics with empty results
-- until the first edit; without the pull capability it pushes them on open.
vim.lsp.config("pyright", {
    capabilities = {
        textDocument = {
            diagnostic = vim.NIL,
        },
    },
})

vim.lsp.enable({
    "gopls",
    "lua_ls",
    "bashls",
    "pyright",
    "ruff",
    "taplo",
    "yamlls",
    "jsonls",
    "marksman",
    "ts_ls",
    "clangd",
})

require("nvim-treesitter").setup({})

vim.api.nvim_create_autocmd("FileType", {
    pattern = {
        "go",
        "lua",
        "sh",
        "bash",
        "python",
        "toml",
        "yaml",
        "json",
        "markdown",
        "javascript",
        "c",
    },
    callback = function()
        vim.treesitter.start()
    end,
})

-- Only Go is formatted on save; the rest only by \cf.
require("conform").setup({
    formatters_by_ft = {
        go = { "gofmt" },
        lua = { "stylua" },
        sh = { "shfmt" },
        bash = { "shfmt" },
        python = { "ruff_format" },
        toml = { "taplo" },
        json = { "prettier" },
        yaml = { "prettier" },
        markdown = { "prettier" },
        javascript = { "prettier" },
        c = { "clang_format" },
    },
})

require("mini.icons").setup()
MiniIcons.mock_nvim_web_devicons()
require("theme_ui").setup()

require("oil").setup({
    columns = {
        "icon",
    },

    view_options = {
        show_hidden = true,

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

    -- Same size and border as the default Telescope window.
    float = {
        max_width = 0.8,
        max_height = 0.9,
        border = "rounded",
    },
})

local group = vim.api.nvim_create_augroup("GoSavePipeline", {
    clear = true,
})

-- Organize imports through gopls, then format through Conform.
-- Runs before saving a .go file and by \cf.
local function format_go_buffer(bufnr)
    local client = vim.lsp.get_clients({
        bufnr = bufnr,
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
            bufnr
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
        bufnr = bufnr,
        async = false,
        timeout_ms = 3000,
        lsp_format = "never",
    })
end

vim.api.nvim_create_autocmd("BufWritePre", {
    group = group,
    pattern = "*.go",

    callback = function(args)
        format_go_buffer(args.buf)
    end,
})

-- Conform stays silent when no formatter is configured for the filetype.
local function format_with_conform()
    if #require("conform").list_formatters(0) == 0 then
        local filetype = vim.bo.filetype ~= "" and vim.bo.filetype or "this buffer"

        vim.notify("No formatter for " .. filetype, vim.log.levels.WARN)
        return
    end

    require("conform").format({
        async = false,
        timeout_ms = 3000,
        lsp_format = "never",
    })
end

-- Format without saving: the whole file (for Go, the same as on save)
-- or, in Visual mode, only the selection.
vim.keymap.set("n", "<leader>cf", function()
    if vim.bo.filetype == "go" then
        format_go_buffer(vim.api.nvim_get_current_buf())
    else
        format_with_conform()
    end
end, {
    desc = "Format file",
})

vim.keymap.set("x", "<leader>cf", format_with_conform, {
    desc = "Format selection",
})

-- Debugging --

local dap = require("dap")

-- Go configurations for delve (`dlv` must be installed).
require("dap-go").setup()

require("dap-view").setup({
    -- Open the panel when a session starts and keep it after the end:
    -- delve sends the program's output to the REPL section.
    auto_toggle = "open",

    -- Show variable values inline in the code.
    virtual_text = {
        enabled = true,

        -- Keep long values (e.g. structs) on one short line.
        format = function(variable)
            local value = variable.value:gsub("%s+", " ")

            if vim.fn.strchars(value) > 40 then
                value = vim.fn.strcharpart(value, 0, 40) .. "…"
            end

            return " " .. value
        end,
    },
})

vim.keymap.set("n", "<F5>", dap.continue, {
    desc = "Debug: start / continue",
})

-- Shift+F5 arrives as <S-F5> or, in some terminals, as <F17>.
for _, lhs in ipairs({ "<S-F5>", "<F17>" }) do
    vim.keymap.set("n", lhs, dap.terminate, {
        desc = "Debug: stop",
    })
end

vim.keymap.set("n", "<F9>", dap.toggle_breakpoint, {
    desc = "Debug: toggle breakpoint",
})

vim.keymap.set("n", "<F10>", dap.step_over, {
    desc = "Debug: step over",
})

vim.keymap.set("n", "<F11>", dap.step_into, {
    desc = "Debug: step into",
})

vim.keymap.set("n", "<F12>", dap.step_out, {
    desc = "Debug: step out",
})

vim.keymap.set("n", "<leader>dv", "<cmd>DapViewToggle<CR>", {
    desc = "Debug: toggle panel",
})

vim.keymap.set("n", "<leader>dt", function()
    require("dap-go").debug_test()
end, {
    desc = "Debug: test under cursor",
})

-- Tests --

local neotest = require("neotest")

neotest.setup({
    adapters = {
        -- Default runner: `go test -json` (gotestsum is not installed).
        require("neotest-golang")({}),
    },
})

vim.keymap.set("n", "<leader>tt", function()
    neotest.run.run()
end, {
    desc = "Test: nearest",
})

vim.keymap.set("n", "<leader>tf", function()
    neotest.run.run(vim.fn.expand("%"))
end, {
    desc = "Test: file",
})

vim.keymap.set("n", "<leader>ta", function()
    neotest.run.run(vim.fn.getcwd())
end, {
    desc = "Test: project",
})

vim.keymap.set("n", "<leader>tl", function()
    neotest.run.run_last()
end, {
    desc = "Test: repeat last run",
})

vim.keymap.set("n", "<leader>ts", function()
    neotest.summary.toggle()
end, {
    desc = "Test: toggle summary",
})

vim.keymap.set("n", "<leader>to", function()
    neotest.output.open({ enter = true })
end, {
    desc = "Test: output of nearest",
})

vim.keymap.set("n", "<leader>tx", function()
    neotest.run.stop()
end, {
    desc = "Test: stop",
})

-- Project diagnostics --

require("trouble").setup({})

vim.keymap.set("n", "<leader>e", "<cmd>Trouble diagnostics toggle<CR>", {
    desc = "Toggle project diagnostics",
})

-- Hotkeys --

vim.keymap.set("n", "-", "<CMD>Oil<CR>", {
    desc = "Open parent directory",
})

vim.keymap.set("n", "<C-w>t", function()
    require("oil").open_float(vim.fn.getcwd())
end, {
    desc = "Open project root in floating Oil",
})

local builtin = require("telescope.builtin")

local function launch_target()
    local args = vim.v.argf

    if #args ~= 1 then
        return nil
    end

    return args[1]
end

local telescope_actions = require("telescope.actions")
local telescope_state = require("telescope.actions.state")

-- Create the file typed in the prompt (with missing directories) and open it.
-- An existing file is opened as is.
local function create_prompt_file(prompt_bufnr, base)
    local input = vim.trim(telescope_state.get_current_line())

    if input == "" then
        return
    end

    local path = vim.fs.normalize(input)

    if not vim.startswith(path, "/") then
        path = vim.fs.normalize(vim.fs.joinpath(base, path))
    end

    if vim.endswith(input, "/") or vim.fn.isdirectory(path) == 1 then
        vim.notify("Not a file path: " .. input, vim.log.levels.WARN)
        return
    end

    if not vim.uv.fs_stat(path) then
        local ok = pcall(vim.fn.mkdir, vim.fs.dirname(path), "p")
            and pcall(vim.fn.writefile, {}, path)

        if not ok or not vim.uv.fs_stat(path) then
            vim.notify("Could not create " .. path, vim.log.levels.ERROR)
            return
        end
    end

    telescope_actions.close(prompt_bufnr)
    vim.cmd("edit " .. vim.fn.fnameescape(path))
end

-- Files for path completion: the same set as the search (.gitignore respected),
-- including hidden ones, which are offered only for a prefix starting with a dot.
local function list_project_files(base)
    local ok, result = pcall(function()
        return vim.system(
            { "rg", "--files", "--hidden", "--glob", "!.git", "--color", "never" },
            { cwd = base, text = true }
        ):wait()
    end)

    -- rg exits with 1 when there are no files.
    if not ok or result.code > 1 then
        return nil
    end

    return vim.split(result.stdout, "\n", { trimempty = true })
end

-- Names directly inside `dir` that start with `prefix`; directories end with "/".
local function path_candidates(files, dir, prefix)
    local seen = {}
    local dirs = {}
    local names = {}
    local show_hidden = vim.startswith(prefix, ".")

    for _, file in ipairs(files) do
        if vim.startswith(file, dir) then
            local name, slash = file:sub(#dir + 1):match("^([^/]+)(/?)")
            local entry = name .. slash

            if vim.startswith(name, prefix)
                and (show_hidden or not vim.startswith(name, "."))
                and not seen[entry]
            then
                seen[entry] = true
                table.insert(slash == "/" and dirs or names, entry)
            end
        end
    end

    table.sort(dirs)
    table.sort(names)

    return vim.list_extend(dirs, names)
end

local function find_or_create_files(opts)
    opts = opts or {}

    local base = opts.cwd or vim.fn.getcwd()

    opts.attach_mappings = function(prompt_bufnr, map)
        -- Enter with no matches creates the typed file.
        telescope_actions.select_default:replace_if(function()
            return telescope_state.get_selected_entry() == nil
        end, function()
            create_prompt_file(prompt_bufnr, base)
        end)

        -- Shift+Enter creates the typed file even when there are matches.
        -- Alacritty sends Shift+Enter as ESC + Enter, which Nvim reads as <M-CR>.
        for _, lhs in ipairs({ "<S-CR>", "<M-CR>" }) do
            map({ "i", "n" }, lhs, function()
                create_prompt_file(prompt_bufnr, base)
            end, {
                desc = "Create typed file",
            })
        end

        -- Tab / Shift+Tab complete the last path segment from project
        -- files and directories, cycling through the candidates.
        local files
        local cycle

        local function complete_path(step)
            local line = telescope_state.get_current_line()

            if not cycle
                or cycle.text ~= line
                or #cycle.candidates == 1
            then
                files = files or list_project_files(base)

                if not files then
                    vim.notify("Could not list project files", vim.log.levels.ERROR)
                    return
                end

                local dir = line:match("^(.*/)") or ""
                local candidates = path_candidates(files, dir, line:sub(#dir + 1))

                if #candidates == 0 then
                    return
                end

                cycle = {
                    stem = dir,
                    candidates = candidates,
                    index = step > 0 and 0 or #candidates + 1,
                }
            end

            cycle.index = (cycle.index + step - 1) % #cycle.candidates + 1
            cycle.text = cycle.stem .. cycle.candidates[cycle.index]

            telescope_state.get_current_picker(prompt_bufnr):set_prompt(cycle.text)
        end

        map({ "i", "n" }, "<Tab>", function()
            complete_path(1)
        end, {
            desc = "Complete path",
        })

        map({ "i", "n" }, "<S-Tab>", function()
            complete_path(-1)
        end, {
            desc = "Complete path (previous)",
        })

        return true
    end

    builtin.find_files(opts)
end

vim.keymap.set("n", "<leader>ff", function()
    local target = launch_target()

    if not target then
        find_or_create_files()
        return
    end

    if vim.fn.isdirectory(target) == 1 then
        find_or_create_files({
            cwd = target,
        })
    else
        find_or_create_files({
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

vim.keymap.set("n", "<leader>fr", builtin.registers, {
    desc = "Find registers",
})

vim.keymap.set("n", "<leader>ti", "<cmd>InspectTree<CR>", {
    desc = "Inspect Tree-sitter tree",
})

for index = 1, 9 do
    vim.keymap.set("n", "<leader>" .. index, "<cmd>BufferLineGoToBuffer " .. index .. "<CR>", {
        desc = "Go to buffer " .. index,
    })
end

-- Close the current tab: its windows show a neighbouring tab,
-- or Oil in cwd when it was the last one.
local function close_current_tab()
    local buf = vim.api.nvim_get_current_buf()

    if not vim.bo[buf].buflisted then
        return
    end

    if vim.bo[buf].modified then
        local choice = vim.fn.confirm(
            string.format("Save changes to %q?", vim.fn.bufname(buf)),
            "&Yes\n&No\n&Cancel"
        )

        if choice == 1 then
            local ok = pcall(vim.cmd, "write")

            if not ok or vim.bo[buf].modified then
                vim.notify("Could not save the buffer", vim.log.levels.ERROR)
                return
            end
        elseif choice ~= 2 then
            return
        end
    end

    local elements = require("bufferline").get_elements().elements
    local neighbour

    for index, element in ipairs(elements) do
        if element.id == buf then
            local other = elements[index + 1] or elements[index - 1]
            neighbour = other and other.id
            break
        end
    end

    for _, win in ipairs(vim.fn.win_findbuf(buf)) do
        if neighbour then
            vim.api.nvim_win_set_buf(win, neighbour)
        else
            vim.api.nvim_win_call(win, function()
                vim.cmd("Oil " .. vim.fn.fnameescape(vim.fn.getcwd()))
            end)
        end
    end

    vim.cmd("bdelete! " .. buf)
end

vim.keymap.set("n", "<leader>x", close_current_tab, {
    desc = "Close tab",
})

local function open_project_oil_split(split_command)
    vim.cmd(split_command)

    if not project_root then
        return
    end

    vim.cmd("Oil " .. vim.fn.fnameescape(project_root))
end

local function run_split_command(split_command, args)
    if args ~= "" then
        vim.cmd(split_command .. " " .. args)
        return
    end

    open_project_oil_split(split_command)
end

vim.api.nvim_create_user_command("ProjectOilSplit", function(options)
    run_split_command("split", options.args)
end, {
    nargs = "*",
    complete = "file",
})

vim.api.nvim_create_user_command("ProjectOilVsplit", function(options)
    run_split_command("vsplit", options.args)
end, {
    nargs = "*",
    complete = "file",
})

vim.cmd([[
cnoreabbrev <expr> split getcmdtype() ==# ':' && getcmdline() ==# 'split' ? 'ProjectOilSplit' : 'split'
cnoreabbrev <expr> vsplit getcmdtype() ==# ':' && getcmdline() ==# 'vsplit' ? 'ProjectOilVsplit' : 'vsplit'
]])

for _, lhs in ipairs({ "<C-w>s", "<C-w><C-s>" }) do
    vim.keymap.set("n", lhs, function()
        open_project_oil_split("split")
    end, {
        desc = "Split with project Oil",
    })
end

for _, lhs in ipairs({ "<C-w>v", "<C-w><C-v>" }) do
    vim.keymap.set("n", lhs, function()
        open_project_oil_split("vsplit")
    end, {
        desc = "Vsplit with project Oil",
    })
end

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

vim.keymap.set("n", "<Esc>", close_floats, {
    desc = "Close popups",
})

vim.keymap.set("n", [[\q<CR>]], "<cmd>qa<CR>", {
    desc = "Quit Neovim",
})

vim.keymap.set("n", [[\q!<CR>]], "<cmd>qa!<CR>", {
    desc = "Force quit Neovim",
})

vim.keymap.set("n", [[\wq<CR>]], "<cmd>wqa<CR>", {
    desc = "Save all and quit Neovim",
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

local function find_terminal_window()
  if not terminal_buf or not vim.api.nvim_buf_is_valid(terminal_buf) then
    return nil
  end

  for _, win in ipairs(vim.fn.win_findbuf(terminal_buf)) do
    if vim.api.nvim_win_is_valid(win) then
      return win
    end
  end

  return nil
end

local function terminal_job_is_running()
  if not terminal_buf or not vim.api.nvim_buf_is_valid(terminal_buf) then
    return false
  end

  local job = vim.b[terminal_buf].terminal_job_id

  if type(job) ~= "number" then
    return false
  end

  local ok, statuses = pcall(vim.fn.jobwait, { job }, 0)

  return ok and statuses[1] == -1
end

local function open_terminal()
  vim.cmd("botright split")
  terminal_win = vim.api.nvim_get_current_win()

  if terminal_job_is_running() then
    vim.api.nvim_win_set_buf(terminal_win, terminal_buf)
  else
    if terminal_buf and vim.api.nvim_buf_is_valid(terminal_buf) then
      pcall(vim.api.nvim_buf_delete, terminal_buf, { force = true })
    end

    vim.cmd("enew")

    local job = vim.fn.jobstart({ vim.o.shell }, {
      term = true,
      cwd = project_root,
    })

    if job <= 0 then
      vim.notify(
        "Could not start terminal",
        vim.log.levels.ERROR
      )
    end

    terminal_buf = vim.api.nvim_get_current_buf()

    -- Keep the terminal out of bufferline, :ls and ]b/[b.
    vim.bo[terminal_buf].buflisted = false
  end

  vim.cmd("startinsert")
end

-- The last non-floating window of the last tab page cannot be hidden.
local function is_last_window(win)
  if vim.fn.tabpagenr("$") > 1 then
    return false
  end

  for _, other in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
    if other ~= win and vim.api.nvim_win_get_config(other).relative == "" then
      return false
    end
  end

  return true
end

local function last_used_listed_buffer()
  local last

  for _, info in ipairs(vim.fn.getbufinfo({ buflisted = 1 })) do
    if not last or info.lastused > last.lastused then
      last = info
    end
  end

  return last and last.bufnr
end

local function toggle_terminal()
  -- Terminal is currently visible -> hide its window.
  terminal_win = find_terminal_window()

  if terminal_win then
    if is_last_window(terminal_win) then
      -- Show the last used tab (or Oil in cwd) instead; the terminal keeps running.
      local buf = last_used_listed_buffer()

      if buf then
        vim.api.nvim_win_set_buf(terminal_win, buf)
      else
        vim.api.nvim_win_call(terminal_win, function()
          vim.cmd("Oil " .. vim.fn.fnameescape(vim.fn.getcwd()))
        end)
      end
    else
      vim.api.nvim_win_hide(terminal_win)
    end

    terminal_win = nil
    return
  end

  open_terminal()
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

-- Lazygit in a floating window (same size as Telescope); closes when lazygit exits.
local function open_lazygit()
  if vim.fn.executable("lazygit") ~= 1 then
    vim.notify("lazygit is not installed", vim.log.levels.ERROR)
    return
  end

  local width = math.floor(vim.o.columns * 0.8)
  local height = math.floor(vim.o.lines * 0.9)
  local buf = vim.api.nvim_create_buf(false, true)
  local win = vim.api.nvim_open_win(buf, true, {
    relative = "editor",
    width = width,
    height = height,
    row = math.floor((vim.o.lines - height) / 2),
    col = math.floor((vim.o.columns - width) / 2),
    border = "rounded",
  })

  vim.fn.jobstart({ "lazygit" }, {
    term = true,
    cwd = vim.fn.getcwd(),
    on_exit = function()
      if vim.api.nvim_win_is_valid(win) then
        vim.api.nvim_win_close(win, true)
      end

      if vim.api.nvim_buf_is_valid(buf) then
        vim.api.nvim_buf_delete(buf, { force = true })
      end
    end,
  })

  vim.cmd("startinsert")
end

vim.keymap.set("n", "<leader>gg", open_lazygit, {
  desc = "Git: lazygit",
})
