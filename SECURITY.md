# Security policy

Report suspected vulnerabilities privately through GitHub private vulnerability
reporting (if enabled) or the repository owner's private contact. Do not submit
secrets, live vault data, pairings or credential-bearing logs.

The collection operates within the controller user's existing KeePassHTTP
trust boundary. Keep Ansible, Python, the CLI and KeePass maintained. Use
`no_log: true` and never publish real credentials in bug reports. Test with
synthetic entries only.
