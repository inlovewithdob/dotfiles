local M = {}

local root
local state_dir
local state_file
local lock_file

local active = false
local last_active_file
local terminal_state

-- Cursor positions collected during the current session.
local positions = {}

-- Cursor positions loaded from state.json.
-- Each one is applied only on the first visit to that buffer.
local pending_positions = {}

local pid = vim.uv.os_getpid()

local function notify(message)
    vim.notify("[project-state] " .. message, vim.log.levels.WARN)
end

local function get_relative_file(buf)
    if not root then
        return nil
    end

    if not vim.api.nvim_buf_is_valid(buf) then
        return nil
    end

    -- Only normal listed file buffers.
    if not vim.bo[buf].buflisted or vim.bo[buf].buftype ~= "" then
        return nil
    end

    local name = vim.api.nvim_buf_get_name(buf)

    if name == "" then
        return nil
    end

    local absolute = vim.fs.normalize(vim.fs.abspath(name))
    local relative = vim.fs.relpath(root, absolute)

    -- File is outside the project.
    if not relative then
        return nil
    end

    -- Only real files on disk.
    local stat = vim.uv.fs_stat(absolute)

    if not stat or stat.type ~= "file" then
        return nil
    end

    return relative
end

local function get_absolute_file(relative)
    if type(relative) ~= "string" or relative == "" then
        return nil
    end

    local absolute = vim.fs.normalize(
        vim.fs.joinpath(root, relative)
    )

    -- Security/sanity check:
    -- state.json cannot escape project root using ../../...
    local checked_relative = vim.fs.relpath(root, absolute)

    if not checked_relative then
        return nil
    end

    local stat = vim.uv.fs_stat(absolute)

    if not stat or stat.type ~= "file" then
        return nil
    end

    return absolute, checked_relative
end

local function save_cursor(buf)
    local relative = get_relative_file(buf)

    if not relative then
        return
    end

    for _, win in ipairs(vim.api.nvim_list_wins()) do
        if vim.api.nvim_win_is_valid(win)
            and vim.api.nvim_win_get_buf(win) == buf
        then
            local cursor = vim.api.nvim_win_get_cursor(win)

            positions[relative] = {
                line = cursor[1],
                col = cursor[2],
            }

            return
        end
    end
end

local function restore_cursor(buf, position)
    local line_count = vim.api.nvim_buf_line_count(buf)

    local line = math.max(1, position.line or 1)
    line = math.min(line, line_count)

    local text = vim.api.nvim_buf_get_lines(
        buf,
        line - 1,
        line,
        false
    )[1] or ""

    local col = math.max(0, position.col or 0)
    col = math.min(col, #text)

    pcall(
        vim.api.nvim_win_set_cursor,
        0,
        { line, col }
    )
end

local function get_relative_oil_directory(buf)
    if vim.bo[buf].filetype ~= "oil" then
        return nil
    end

    local ok, directory = pcall(
        require("oil").get_current_dir,
        buf
    )

    if not ok or type(directory) ~= "string" then
        return nil
    end

    return vim.fs.relpath(
        root,
        vim.fs.normalize(directory)
    )
end

local function serialize_window(win)
    local buf = vim.api.nvim_win_get_buf(win)
    local cursor = vim.api.nvim_win_get_cursor(win)

    local saved = {
        kind = "empty",
        line = cursor[1],
        col = cursor[2],
        width = vim.api.nvim_win_get_width(win),
        height = vim.api.nvim_win_get_height(win),
        current = win == vim.api.nvim_get_current_win(),
    }

    local relative = get_relative_file(buf)

    if relative then
        saved.kind = "file"
        saved.path = relative
        return saved
    end

    if terminal_state
        and type(terminal_state.is_buffer) == "function"
    then
        local ok, is_terminal = pcall(
            terminal_state.is_buffer,
            buf
        )

        if ok and is_terminal then
            saved.kind = "terminal"
            return saved
        end
    end

    local oil_directory = get_relative_oil_directory(buf)

    if oil_directory then
        saved.kind = "oil"
        saved.path = oil_directory
    end

    return saved
end

local function serialize_layout(layout)
    if type(layout) ~= "table" then
        return nil
    end

    if layout[1] == "leaf" then
        local win = layout[2]

        if not vim.api.nvim_win_is_valid(win) then
            return nil
        end

        return {
            type = "leaf",
            window = serialize_window(win),
        }
    end

    if layout[1] ~= "row" and layout[1] ~= "col" then
        return nil
    end

    local children = {}

    for _, child in ipairs(layout[2] or {}) do
        local serialized = serialize_layout(child)

        if serialized then
            table.insert(children, serialized)
        end
    end

    if #children == 0 then
        return nil
    end

    return {
        type = layout[1],
        children = children,
    }
end

local function read_state()
    if vim.fn.filereadable(state_file) ~= 1 then
        return nil
    end

    local ok, lines = pcall(vim.fn.readfile, state_file)

    if not ok then
        notify("Could not read .nvim/state.json")
        return nil
    end

    local ok_decode, state = pcall(
        vim.json.decode,
        table.concat(lines, "\n")
    )

    if not ok_decode or type(state) ~= "table" then
        notify("Invalid .nvim/state.json")
        return nil
    end

    return state
end

local function save_state()
    if not active then
        return
    end

    -- Update positions for all currently visible file buffers.
    for _, win in ipairs(vim.api.nvim_list_wins()) do
        if vim.api.nvim_win_is_valid(win) then
            save_cursor(vim.api.nvim_win_get_buf(win))
        end
    end

    local buffers = {}
    local existing = {}

    for _, buf in ipairs(vim.api.nvim_list_bufs()) do
        local relative = get_relative_file(buf)

        if relative and not existing[relative] then
            local position = positions[relative] or {
                line = 1,
                col = 0,
            }

            table.insert(buffers, {
                path = relative,
                line = position.line,
                col = position.col,
            })

            existing[relative] = true
        end
    end

    table.sort(buffers, function(a, b)
        return a.path < b.path
    end)

    local current_file =
        get_relative_file(vim.api.nvim_get_current_buf())

    local active_file =
        current_file or last_active_file

    if active_file and not existing[active_file] then
        active_file = nil
    end

    if not active_file and buffers[1] then
        active_file = buffers[1].path
    end

    local state = {
        version = 4,
        active_file = active_file,
        buffers = buffers,
        layout = serialize_layout(vim.fn.winlayout()),
    }

    if terminal_state
        and type(terminal_state.save) == "function"
    then
        local ok_terminal, saved_terminal = pcall(
            terminal_state.save
        )

        if ok_terminal and type(saved_terminal) == "table" then
            state.terminal = saved_terminal
        elseif not ok_terminal then
            notify("Could not collect terminal state")
        end
    end

    local ok_encode, json = pcall(
        vim.json.encode,
        state
    )

    if not ok_encode then
        notify("Could not encode project state")
        return
    end

    -- Write to a temporary file first, then replace state.json.
    local temp_file = state_file .. ".tmp"

    local ok_write = pcall(
        vim.fn.writefile,
        { json },
        temp_file
    )

    if not ok_write then
        notify("Could not write .nvim/state.json")
        return
    end

    local ok_rename = os.rename(
        temp_file,
        state_file
    )

    if not ok_rename then
        vim.fn.delete(temp_file)
        notify("Could not replace .nvim/state.json")
    end
end

local function get_absolute_directory(relative)
    if type(relative) ~= "string" or relative == "" then
        return nil
    end

    local absolute = vim.fs.normalize(
        vim.fs.joinpath(root, relative)
    )

    if not vim.fs.relpath(root, absolute) then
        return nil
    end

    if vim.fn.isdirectory(absolute) ~= 1 then
        return nil
    end

    return absolute
end

local function valid_layout(layout, count)
    if type(layout) ~= "table" then
        return false
    end

    if layout.type == "leaf" then
        count.value = count.value + 1

        return count.value <= 100
            and type(layout.window) == "table"
    end

    if layout.type ~= "row" and layout.type ~= "col" then
        return false
    end

    if type(layout.children) ~= "table"
        or #layout.children == 0
    then
        return false
    end

    for _, child in ipairs(layout.children) do
        if not valid_layout(child, count) then
            return false
        end
    end

    return true
end

local function create_layout(layout, win, leaves)
    if layout.type == "leaf" then
        table.insert(leaves, {
            win = win,
            saved = layout.window,
        })

        return
    end

    local child_windows = { win }
    local split_command = layout.type == "row"
        and "rightbelow vsplit"
        or "rightbelow split"

    for index = 2, #layout.children do
        vim.api.nvim_set_current_win(
            child_windows[index - 1]
        )
        vim.cmd(split_command)
        child_windows[index] = vim.api.nvim_get_current_win()
    end

    for index, child in ipairs(layout.children) do
        create_layout(child, child_windows[index], leaves)
    end
end

local function show_empty_window(win)
    vim.api.nvim_set_current_win(win)
    vim.cmd("enew")
end

local function restore_window(leaf)
    local win = leaf.win
    local saved = leaf.saved

    vim.api.nvim_set_current_win(win)

    if saved.kind == "file" then
        local absolute = get_absolute_file(saved.path)

        if absolute then
            local buf = vim.fn.bufadd(absolute)

            vim.fn.bufload(buf)
            vim.api.nvim_win_set_buf(win, buf)
            restore_cursor(buf, saved)
            return
        end
    elseif saved.kind == "oil" then
        local directory = get_absolute_directory(saved.path)

        if directory then
            local ok = pcall(
                vim.cmd,
                "Oil " .. vim.fn.fnameescape(directory)
            )

            if ok then
                return
            end
        end
    elseif saved.kind == "terminal"
        and terminal_state
        and type(terminal_state.open_window) == "function"
    then
        local ok = pcall(terminal_state.open_window)

        if ok then
            return
        end
    end

    show_empty_window(win)
end

local function restore_layout(layout)
    if not valid_layout(layout, { value = 0 }) then
        return
    end

    vim.cmd("silent! only")

    local leaves = {}
    create_layout(
        layout,
        vim.api.nvim_get_current_win(),
        leaves
    )

    local current_win

    for _, leaf in ipairs(leaves) do
        restore_window(leaf)

        if leaf.saved.current then
            current_win = leaf.win
        end
    end

    -- Applying both dimensions twice lets nested split groups settle.
    for _ = 1, 2 do
        for _, leaf in ipairs(leaves) do
            local width = tonumber(leaf.saved.width)
            local height = tonumber(leaf.saved.height)

            if width and width > 0 then
                pcall(vim.api.nvim_win_set_width, leaf.win, width)
            end

            if height and height > 0 then
                pcall(vim.api.nvim_win_set_height, leaf.win, height)
            end
        end
    end

    if current_win and vim.api.nvim_win_is_valid(current_win) then
        vim.api.nvim_set_current_win(current_win)
    end
end

local function restore_state()
    local state = read_state()

    if not state or type(state.buffers) ~= "table" then
        return
    end

    local restored = {}
    local ordered = {}

    for _, item in ipairs(state.buffers) do
        if type(item) == "table" then
            local absolute, relative =
                get_absolute_file(item.path)

            if absolute and not restored[relative] then
                restored[relative] = absolute

                pending_positions[relative] = {
                    line = tonumber(item.line) or 1,
                    col = tonumber(item.col) or 0,
                }

                table.insert(ordered, {
                    absolute = absolute,
                    relative = relative,
                })

                vim.cmd(
                    "badd " .. vim.fn.fnameescape(absolute)
                )
            end
        end
    end

    local active_absolute

    if type(state.active_file) == "string" then
        local absolute, relative =
            get_absolute_file(state.active_file)

        if absolute and restored[relative] then
            active_absolute = absolute
            last_active_file = relative
        end
    end

    -- Fallback if the previously active file was deleted.
    if not active_absolute and ordered[1] then
        active_absolute = ordered[1].absolute
        last_active_file = ordered[1].relative
    end

    if active_absolute then
        vim.cmd(
            "edit " .. vim.fn.fnameescape(active_absolute)
        )
    end

    if type(state.terminal) == "table"
        and terminal_state
        and type(terminal_state.restore) == "function"
    then
        local ok_terminal = pcall(
            terminal_state.restore,
            state.terminal
        )

        if not ok_terminal then
            notify("Could not restore terminal state")
        end
    end

    restore_layout(state.layout)
end

local function read_lock_pid()
    if vim.fn.filereadable(lock_file) ~= 1 then
        return nil
    end

    local ok, lines = pcall(vim.fn.readfile, lock_file)

    if not ok or not lines[1] then
        return nil
    end

    return tonumber(lines[1])
end

local function process_exists(other_pid)
    if not other_pid or other_pid == pid then
        return false
    end

    local ok, result = pcall(
        vim.uv.kill,
        other_pid,
        0
    )

    return ok and result == 0
end

local function write_lock()
    local ok = pcall(
        vim.fn.writefile,
        { tostring(pid) },
        lock_file
    )

    if not ok then
        notify("Could not create .nvim/session.lock")
    end
end

local function remove_own_lock()
    -- Do not delete a lock that belongs to another Nvim instance.
    if read_lock_pid() == pid then
        vim.fn.delete(lock_file)
    end
end

local function restore_after_startup_explorer()
    local buf = vim.api.nvim_get_current_buf()
    local name = vim.api.nvim_buf_get_name(buf)

    local is_oil =
        vim.bo[buf].filetype == "oil"
        or name:match("^oil://") ~= nil

    -- Oil вообще не участвует в запуске.
    if not is_oil then
        restore_state()
        return
    end

    -- Oil уже успел полностью загрузиться.
    if vim.b[buf].oil_ready then
        vim.schedule(restore_state)
        return
    end

    -- Ждём, пока именно стартовый Oil-buffer закончит загрузку.
    local autocmd_id

    autocmd_id = vim.api.nvim_create_autocmd("User", {
        pattern = "OilEnter",

        callback = function(args)
            local oil_buf =
                args.data and args.data.buf

            if oil_buf ~= buf then
                return
            end

            vim.api.nvim_del_autocmd(autocmd_id)

            -- Даём обработчикам самого Oil полностью завершиться.
            vim.schedule(restore_state)
        end,
    })
end

local function start_project()
    active = true

    vim.api.nvim_set_current_dir(root)

    write_lock()
    restore_after_startup_explorer()
end

function M.setup(options)
    options = options or {}
    terminal_state = options.terminal

    -- Project mode exists only for:
    --
    -- nvim <directory>
    --
    -- nvim file.go does nothing here.
    local args = vim.v.argf

    if #args ~= 1 then
        return
    end

    local argument = args[1]

    if vim.fn.isdirectory(argument) ~= 1 then
        return
    end

    root = vim.fs.normalize(argument)

    state_dir = vim.fs.joinpath(
        root,
        ".nvim"
    )

    state_file = vim.fs.joinpath(
        state_dir,
        "state.json"
    )

    lock_file = vim.fs.joinpath(
        state_dir,
        "session.lock"
    )

    -- vim.fs.mkdir() arrives only in Nvim 0.13,
    -- so for Nvim 0.12 use mkdir().
    pcall(vim.fn.mkdir, state_dir, "p")

    if vim.fn.isdirectory(state_dir) ~= 1 then
        notify("Could not create project .nvim directory")
        return
    end

    local group = vim.api.nvim_create_augroup(
        "ProjectState",
        { clear = true }
    )

    vim.api.nvim_create_autocmd("BufEnter", {
        group = group,

        callback = function(event)
            if not active then
                return
            end

            local relative =
                get_relative_file(event.buf)

            if not relative then
                return
            end

            last_active_file = relative

            local pending =
                pending_positions[relative]

            if pending then
                restore_cursor(
                    event.buf,
                    pending
                )

                -- Restore it only once.
                pending_positions[relative] = nil
            end
        end,
    })

    vim.api.nvim_create_autocmd("BufLeave", {
        group = group,

        callback = function(event)
            if active then
                save_cursor(event.buf)
            end
        end,
    })

    vim.api.nvim_create_autocmd("VimLeavePre", {
        group = group,

        callback = function()
            if not active then
                return
            end

            save_state()
            remove_own_lock()
        end,
    })

    vim.api.nvim_create_autocmd("VimEnter", {
        group = group,
        once = true,

        callback = function()
            vim.schedule(function()
                local other_pid =
                    read_lock_pid()

                if process_exists(other_pid) then
                    vim.ui.select(
                        { "No", "Yes" },
                        {
                            prompt =
                                "This project already has an active Neovim session. Open the project anyway?",
                        },
                        function(choice)
                            if choice == "Yes" then
                                start_project()
                            else
                                vim.cmd("qa!")
                            end
                        end
                    )

                    return
                end

                -- Dead/stale lock.
                if other_pid then
                    vim.fn.delete(lock_file)
                end

                start_project()
            end)
        end,
    })
end

function M.get_root()
    if active then
        return root
    end

    return nil
end

return M
