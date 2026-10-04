local M = {}

local function line_location()
    return string.format(
        "LN %d/%d",
        vim.fn.line("."),
        vim.fn.line("$")
    )
end

local function diagnostics_indicator(_, _, diagnostics)
    local result = {}

    local values = {
        { "error", "󰅚" },
        { "warning", "󰀪" },
        { "info", "󰋽" },
        { "hint", "󰌶" },
    }

    for _, item in ipairs(values) do
        local count = diagnostics[item[1]] or 0

        if count > 0 then
            table.insert(result, item[2] .. " " .. count)
        end
    end

    return #result > 0 and " " .. table.concat(result, " ") or ""
end

local function lualine_theme(colors)
    local common = {
        b = { fg = colors.foreground, bg = colors.surface },
        c = { fg = colors.foreground_muted, bg = colors.surface },
    }

    return {
        normal = {
            a = { fg = colors.background, bg = colors.accent, gui = "bold" },
            b = common.b,
            c = common.c,
        },
        insert = {
            a = { fg = colors.background, bg = colors.success, gui = "bold" },
            b = common.b,
            c = common.c,
        },
        visual = {
            a = { fg = colors.background, bg = colors.accent_secondary, gui = "bold" },
            b = common.b,
            c = common.c,
        },
        replace = {
            a = { fg = colors.background, bg = colors.error, gui = "bold" },
            b = common.b,
            c = common.c,
        },
        command = {
            a = { fg = colors.background, bg = colors.info, gui = "bold" },
            b = common.b,
            c = common.c,
        },
        inactive = {
            a = { fg = colors.foreground_muted, bg = colors.surface },
            b = { fg = colors.foreground_muted, bg = colors.surface },
            c = { fg = colors.foreground_muted, bg = colors.surface },
        },
    }
end

local function setup_lualine(colors)
    require("lualine").setup({
        options = {
            icons_enabled = true,
            theme = lualine_theme(colors),
            component_separators = {
                left = "│",
                right = "│",
            },
            section_separators = {
                left = "",
                right = "",
            },
            globalstatus = true,
            always_divide_middle = true,
        },

        sections = {
            lualine_a = {
                {
                    "mode",
                    fmt = string.upper,
                    padding = { left = 1, right = 1 },
                },
            },
            lualine_b = {
                {
                    "filename",
                    path = 0,
                    symbols = {
                        modified = " ●",
                        readonly = " ",
                        unnamed = "[No Name]",
                        newfile = "[New]",
                    },
                },
            },
            lualine_c = {
                {
                    "filetype",
                    colored = false,
                },
                {
                    "encoding",
                    fmt = string.lower,
                },
                {
                    "branch",
                    icon = "",
                    color = { fg = colors.accent_secondary },
                },
            },
            lualine_x = {
                {
                    "diagnostics",
                    sources = { "nvim_diagnostic" },
                    sections = {
                        "error",
                        "warn",
                        "info",
                        "hint",
                    },
                    diagnostics_color = {
                        error = { fg = colors.error },
                        warn = { fg = colors.warning },
                        info = { fg = colors.info },
                        hint = { fg = colors.purple },
                    },
                    symbols = {
                        error = "󰅚 ",
                        warn = "󰀪 ",
                        info = "󰋽 ",
                        hint = "󰌶 ",
                    },
                    colored = true,
                    update_in_insert = false,
                },
            },
            lualine_y = {
                { "progress" },
            },
            lualine_z = {
                {
                    line_location,
                    color = {
                        fg = colors.accent,
                        bg = colors.surface,
                        gui = "bold",
                    },
                },
            },
        },

        inactive_sections = {
            lualine_a = {},
            lualine_b = {
                { "filename", path = 0 },
            },
            lualine_c = {},
            lualine_x = {},
            lualine_y = {},
            lualine_z = {},
        },

        tabline = {},
        winbar = {},
        inactive_winbar = {},
        extensions = {},
    })
end

local function setup_bufferline(colors)
    require("bufferline").setup({
        options = {
            mode = "buffers",
            numbers = "ordinal",
            diagnostics = "nvim_lsp",
            diagnostics_indicator = diagnostics_indicator,
            separator_style = "thin",
            always_show_bufferline = true,
            show_buffer_close_icons = true,
            show_close_icon = false,
            buffer_close_icon = "×",
            modified_icon = "●",
            close_icon = "×",
            color_icons = false,
            enforce_regular_tabs = true,
            tab_size = 18,
            max_name_length = 24,
        },

        highlights = {
            fill = { bg = colors.surface },
            background = {
                fg = colors.foreground_muted,
                bg = colors.surface,
            },
            buffer_visible = {
                fg = colors.foreground_muted,
                bg = colors.surface,
            },
            buffer_selected = {
                fg = colors.accent,
                bg = colors.surface_alt,
                bold = true,
                italic = false,
            },
            indicator_selected = {
                fg = colors.accent,
                bg = colors.surface_alt,
            },
            separator = {
                fg = colors.border,
                bg = colors.surface,
            },
            separator_visible = {
                fg = colors.border,
                bg = colors.surface,
            },
            separator_selected = {
                fg = colors.accent,
                bg = colors.surface_alt,
            },
            close_button = {
                fg = colors.foreground_muted,
                bg = colors.surface,
            },
            close_button_visible = {
                fg = colors.foreground_muted,
                bg = colors.surface,
            },
            close_button_selected = {
                fg = colors.accent,
                bg = colors.surface_alt,
            },
            modified = {
                fg = colors.warning,
                bg = colors.surface,
            },
            modified_visible = {
                fg = colors.warning,
                bg = colors.surface,
            },
            modified_selected = {
                fg = colors.warning,
                bg = colors.surface_alt,
            },
            diagnostic = {
                fg = colors.foreground_muted,
                bg = colors.surface,
            },
            diagnostic_visible = {
                fg = colors.foreground_muted,
                bg = colors.surface,
            },
            diagnostic_selected = {
                fg = colors.foreground,
                bg = colors.surface_alt,
                bold = true,
                italic = false,
            },
            error = { fg = colors.error, bg = colors.surface },
            error_visible = { fg = colors.error, bg = colors.surface },
            error_selected = {
                fg = colors.error,
                bg = colors.surface_alt,
                bold = true,
                italic = false,
            },
            warning = { fg = colors.warning, bg = colors.surface },
            warning_visible = { fg = colors.warning, bg = colors.surface },
            warning_selected = {
                fg = colors.warning,
                bg = colors.surface_alt,
                bold = true,
                italic = false,
            },
            info = { fg = colors.info, bg = colors.surface },
            info_visible = { fg = colors.info, bg = colors.surface },
            info_selected = {
                fg = colors.info,
                bg = colors.surface_alt,
                bold = true,
                italic = false,
            },
            hint = { fg = colors.purple, bg = colors.surface },
            hint_visible = { fg = colors.purple, bg = colors.surface },
            hint_selected = {
                fg = colors.purple,
                bg = colors.surface_alt,
                bold = true,
                italic = false,
            },
        },
    })
end

function M.setup()
    local colors = vim.g.cyberpunk_colors

    assert(type(colors) == "table", "cyberpunk theme colors are not loaded")

    vim.o.laststatus = 3
    vim.o.showmode = false

    local virtual_text_icons = {
        [vim.diagnostic.severity.ERROR] = "󰅚  ",
        [vim.diagnostic.severity.WARN] = "󰀪  ",
        [vim.diagnostic.severity.INFO] = "󰋽  ",
        [vim.diagnostic.severity.HINT] = "󰌶  ",
    }

    vim.diagnostic.config({
        severity_sort = true,
        virtual_lines = false,
        virtual_text = {
            spacing = 4,
            source = false,
            virt_text_pos = "eol",
            hl_mode = "combine",
            prefix = function(diagnostic)
                return virtual_text_icons[diagnostic.severity] or "●  "
            end,
            format = function(diagnostic)
                return diagnostic.message:gsub("\n", " ")
            end,
        },
        signs = {
            text = {
                [vim.diagnostic.severity.ERROR] = "󰅚 ",
                [vim.diagnostic.severity.WARN] = "󰀪 ",
                [vim.diagnostic.severity.INFO] = "󰋽 ",
                [vim.diagnostic.severity.HINT] = "󰌶 ",
            },
        },
    })

    setup_lualine(colors)
    setup_bufferline(colors)
end

return M
