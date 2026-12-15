# Security policy

## Supported versions

Only the latest release gets fixes.

## What to report

preslice reads files that other people send you: STL, 3MF and G-code from customers. Please report anything that lets such a file:

- run code, or read or write files outside the ones you passed,
- make preslice hang, or use an amount of memory or disk out of proportion to the file,
- change a quote without that showing in the output.

The MCP server only reads the files an agent asks for and never writes. A way around that is also a security issue.

## How to report

Please don't put the details in a public issue. Use GitHub's private vulnerability reporting (the **Security** tab, then **Report a vulnerability**). If that isn't available, open an issue that only asks for a private contact.

You'll get an answer within a week. Once a fix is released, you'll be credited in the changelog unless you'd rather not be.
