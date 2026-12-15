# Security

What this tool can and cannot do, stated plainly so an agent operator
does not have to guess.

## MCP server

- Read-only. Every tool declares `readOnlyHint` and none of them
  writes files, sends messages or changes state.
- No file access. Buyer and profile data arrive inline as JSON
  arguments, never as file paths, so the server cannot be used to
  read files off disk.
- No network. The server speaks JSON-RPC on stdio only and makes no
  outbound connections.
- Arguments are validated against the advertised schema before a tool
  runs: wrong types, unknown arguments, oversized text and
  out-of-range numbers are rejected with a plain error.
- Output is computed from the arguments only. Sample data in `data/`
  is fictional; the tools ship with no real company or customer data.

## CLI

- Reads only the files you name on the command line. `pi -o` writes
  only the file you name.
- No network calls anywhere in the package; standard library only.
- Bad input exits 2 with a one-line error (see README, Exit codes).

## Reporting

Open a GitHub issue for anything that contradicts the above. Do not
paste real customer data into an issue; a fictional example that
reproduces the problem is enough.
