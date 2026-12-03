# Interactive REPL

Running `pea` with no arguments opens the interactive REPL. The banner now
points at `help` and `?`, the two commands people actually try first.

## Commands

| Type | What happens |
| --- | --- |
| `help` or `?` | Show the short REPL command list and starter examples |
| `help <topic>` or `?<topic>` | Show a language topic, for example `help variables` |
| `help()` / `help("topic")` | Call the language builtin exactly as in a program |
| `:vars` | List variables created in this session |
| `:clear` | Reset session state |
| `exit` or `quit` | Leave the REPL |

`:help` and `:?` are accepted as aliases for `help`. Lines containing `(` are
always passed to the interpreter, so the builtin `help()` function is unchanged.

## Example session

```text
PeaLang 5.41.0 interactive REPL - type help or ? for commands, exit to quit
pea> help
... short command list ...
pea> help variables
Variables & bindings
  let x = 5          declare (immutable by convention)
  ...
pea> print 1 + 2
3
pea> let x = 5
pea> x * 2
10
pea> exit
```

Expression statements echo their value, so `x * 2` prints `10`. Declarations and
`print` statements do not echo a second value.

## Short command alias

The installed package exposes three equivalent console commands:

```sh
pea --help
pe --help
pealang --help
```

`pe` is the short form for people who type it by habit. All three run the same
CLI; no new command family is introduced.

## Scope

This is R2d developer-experience work. It changes shell/REPL presentation only:
there is no new language syntax, no new public API symbol, and no change to the
frozen 3.0 core. GA is still `NO-GO`.
