# Project Purpose

This project serves as a local working environment for configuring and maintaining the current Linux system. The project files hold long-term context about how the system is organized; volatile state must be checked directly on the system before performing tasks.

# System Context

The context is stored in the `system/` directory:

- `system/hardware.md` — significant hardware and its specifics that must be taken into account when configuring the system.
- `system/storage.md` — storage layout: disks, partitions, file systems, encryption, mount points, and the purpose of the data.
- `system/components.md` — the main software components of the system, their purpose, relationships, and paths to their configurations.

Before working with a part of the system, read the related document. These documents describe the long-term structure and decisions made, but they do not replace checking the actual current state.

Do not store passwords, tokens, private keys, or other secrets in the documents.

The `system/` documents describe the current installation and are not stored in chezmoi. If they are missing (for example after a reinstall) or need to be checked against the system, use the `system-survey` skill (`.claude/skills/system-survey/`).

# Chezmoi

The project files that are managed by chezmoi (`AGENTS.md`, `CLAUDE.md`, `files/`, `.claude/skills/system-survey/`) are edited in place. Run `chezmoi re-add` for them only when the user asks; never on your own initiative. `system/`, `tasks/` and `TASKS.md` are not managed by chezmoi.

`files/` holds manual copies of system files outside the home directory, at the same paths as on the system (for example `files/etc/modprobe.d/legion_laptop.conf`). chezmoi does not install them; they are restored by hand.

# Deferred Tasks

The list of deferred tasks is in `TASKS.md`. Before working on a task, read this list and the full task description at the path given in it.

If the user asks to record something as a task:

- save the full description as a separate file in the `tasks/` directory (`tasks/<topic>-task.md`), following the existing ones: the user's requirements, what is already known and done, options considered, open questions, links; state the date it was recorded;
- add an item to `TASKS.md`: a short summary of the task and the path to the file with the full description.
