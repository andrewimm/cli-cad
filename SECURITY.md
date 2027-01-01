# Security

Please report a vulnerability privately through
[GitHub's private vulnerability reporting](https://github.com/andrewimm/cli-cad/security/advisories/new),
not in a public issue. Include what it affects, how to reproduce it, and the cad version (`cad --version`).

Only the latest release gets fixes. Keep in mind what cad is: it runs the Python model scripts you give it
with your own permissions, so a model script from someone you don't trust is untrusted code. Its daemon
listens on a Unix socket in a per-user directory that only you can open.
