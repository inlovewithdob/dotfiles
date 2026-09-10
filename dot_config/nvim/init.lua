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

local external_change_stamps = {}

local function get_external_change_stamp(path)
    local stat = vim.uv.fs_stat(path)

    if not stat or stat.type ~= "file" then
        return nil
    end

    return table.concat({
        stat.dev or "",
        stat.ino or "",
        stat.size or "",
        stat.mtime.sec or "",
        stat.mtime.nsec or "",
    }, ":")
end

local function remember_external_change_stamp(buf)
    if not vim.api.nvim_buf_is_valid(buf)
        or vim.bo[buf].buftype ~= ""
    then
        return
    end

    local path = vim.api.nvim_buf_get_name(buf)

    if path == "" then
        return
    end

    external_change_stamps[buf] =
        get_external_change_stamp(path)
end

local external_change_timer = vim.uv.new_timer()

external_change_timer:start(
    1000,
    1000,
    vim.schedule_wrap(function()
        local buf = vim.api.nvim_get_current_buf()

        if not vim.api.nvim_buf_is_valid(buf)
            or vim.bo[buf].buftype ~= ""
            or vim.api.nvim_buf_get_name(buf) == ""
        then
            return
        end

        local path = vim.api.nvim_buf_get_name(buf)
        local current_stamp = get_external_change_stamp(path)
        local previous_stamp = external_change_stamps[buf]

        if not current_stamp then
            return
        end

        if not previous_stamp then
            external_change_stamps[buf] = current_stamp
            return
        end

        if current_stamp == previous_stamp
            or vim.bo[buf].modified
        then
            return
        end

        local view = vim.fn.winsaveview()
        local ok = pcall(
            vim.cmd,
            "silent keepjumps keepalt edit!"
        )

        if ok then
            remember_external_change_stamp(buf)
            vim.fn.winrestview(view)
        end
    end)
)

local external_change_group = vim.api.nvim_create_augroup(
    "ExternalChangeReload",
    { clear = true }
)

vim.api.nvim_create_autocmd({
    "BufReadPost",
    "BufWritePost",
}, {
    group = external_change_group,
    callback = function(event)
        remember_external_change_stamp(event.buf)
    end,
})

vim.api.nvim_create_autocmd({
    "BufDelete",
    "BufWipeout",
}, {
    group = external_change_group,
    callback = function(event)
        external_change_stamps[event.buf] = nil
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
MiniIcons.mock_nvim_web_devicons()
require("theme_ui").setup()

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

vim.keymap.set("n", "<leader>fr", builtin.registers, {
    desc = "Find registers",
})

vim.keymap.set("n", "<leader>ti", "<cmd>InspectTree<CR>", {
    desc = "Inspect Tree-sitter tree",
})

local function open_project_oil_split(split_command)
    local root = require("project_state").get_root()

    vim.cmd(split_command)

    if not root
        or vim.fn.isdirectory(
            vim.fs.joinpath(root, ".nvim")
        ) ~= 1
    then
        return
    end

    vim.cmd("Oil " .. vim.fn.fnameescape(root))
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

vim.keymap.set("n", "<Esc>", function()
    if close_floats() then
        return
    end

    vim.cmd("quit")
end, {
    desc = "Close popup or window",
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
local pending_terminal_state = nil
local terminal_last_cwd = nil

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

local function terminal_cwd()
  if not terminal_job_is_running() then
    return nil
  end

  local job = vim.b[terminal_buf].terminal_job_id
  local ok, process = pcall(vim.fn.jobpid, job)

  if not ok or type(process) ~= "number" or process <= 0 then
    return nil
  end

  local cwd = vim.uv.fs_readlink("/proc/" .. process .. "/cwd")

  if not cwd then
    return nil
  end

  local root = require("project_state").get_root()

  if not root then
    return nil
  end

  return vim.fs.relpath(root, vim.fs.normalize(cwd))
end

local function resolve_terminal_cwd(relative)
  local root = require("project_state").get_root()

  if not root or type(relative) ~= "string" then
    return root
  end

  local absolute = vim.fs.normalize(vim.fs.joinpath(root, relative))

  if not vim.fs.relpath(root, absolute)
      or vim.fn.isdirectory(absolute) ~= 1
  then
    return root
  end

  return absolute
end

local function open_terminal(options, use_current_window)
  options = options or {}

  if use_current_window then
    terminal_win = vim.api.nvim_get_current_win()
  else
    vim.cmd("botright split")
    terminal_win = vim.api.nvim_get_current_win()
  end

  if terminal_job_is_running() then
    vim.api.nvim_win_set_buf(terminal_win, terminal_buf)
  else
    if terminal_buf and vim.api.nvim_buf_is_valid(terminal_buf) then
      pcall(vim.api.nvim_buf_delete, terminal_buf, { force = true })
    end

    local cwd = resolve_terminal_cwd(options.cwd)

    terminal_last_cwd = options.cwd or "."

    vim.cmd("enew")

    local command = { vim.o.shell }
    local output_file

    if type(options.output) == "table" and #options.output > 0 then
      local lines = {}

      for _, line in ipairs(options.output) do
        if type(line) == "string" then
          table.insert(lines, line)
        end
      end

      if #lines > 0 then
        output_file = vim.fn.tempname()

        local ok_write = pcall(
          vim.fn.writefile,
          lines,
          output_file
        )

        if ok_write then
          command = {
            "/bin/sh",
            "-c",
            [[cat -- "$1"; rm -f -- "$1"; exec "$2"]],
            "nvim-terminal-restore",
            output_file,
            vim.o.shell,
          }
        else
          output_file = nil
        end
      end
    end

    local job = vim.fn.jobstart(command, {
      term = true,
      cwd = cwd,
    })

    if job <= 0 then
      if output_file then
        vim.fn.delete(output_file)
      end

      vim.notify(
        "Could not start terminal",
        vim.log.levels.ERROR
      )
    end

    terminal_buf = vim.api.nvim_get_current_buf()
  end

  if not use_current_window then
    vim.cmd("startinsert")
  end
end

local function toggle_terminal()
  -- Terminal is currently visible -> hide its window.
  terminal_win = find_terminal_window()

  if terminal_win then
    vim.api.nvim_win_hide(terminal_win)
    terminal_win = nil
    return
  end

  local options = pending_terminal_state or {}
  pending_terminal_state = nil
  open_terminal(options, false)
end

local function terminal_output()
  if not terminal_buf or not vim.api.nvim_buf_is_valid(terminal_buf) then
    return {}
  end

  local lines = vim.api.nvim_buf_get_lines(
    terminal_buf,
    0,
    -1,
    false
  )

  -- Empty screen rows at the bottom are layout, not terminal output.
  while #lines > 0 and lines[#lines] == "" do
    table.remove(lines)
  end

  return lines
end

local function save_terminal_state()
  if not terminal_buf or not vim.api.nvim_buf_is_valid(terminal_buf) then
    if pending_terminal_state then
      return {
        cwd = pending_terminal_state.cwd,
        output = pending_terminal_state.output,
      }
    end

    return nil
  end

  terminal_last_cwd = terminal_cwd() or terminal_last_cwd or "."

  return {
    cwd = terminal_last_cwd,
    output = terminal_output(),
  }
end

local function restore_terminal_state(state)
  if type(state) ~= "table" then
    return
  end

  pending_terminal_state = {
    cwd = state.cwd,
    output = type(state.output) == "table" and state.output or {},
  }
end

local function is_terminal_buffer(buf)
  return terminal_buf == buf
      and vim.api.nvim_buf_is_valid(buf)
end

local function restore_terminal_window()
  local options = pending_terminal_state or {}

  pending_terminal_state = nil
  open_terminal(options, true)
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

require("project_state").setup({
  terminal = {
    save = save_terminal_state,
    restore = restore_terminal_state,
    is_buffer = is_terminal_buffer,
    open_window = restore_terminal_window,
  },
})
