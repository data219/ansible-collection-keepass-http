# KeePassHTTP lookup for Ansible

A small Ansible collection for reading exact entries from the controller's
paired [keepasshttp-cli](https://github.com/data219/keepasshttp-cli). It does
not open databases itself or install a vault service on your managed hosts.

## Requirements

- Ansible Core 2.19 or newer.
- Linux controller with a Python version supported by the installed Ansible
  Core release and a functioning desktop Secret Service; install and configure
  KeePassHTTP and the CLI as described in the CLI project. The CLI itself
  requires Python 3.10 or newer.
- A trusted loopback listener, the paired CLI executable on the actual
  Ansible controller user's PATH, and an unlocked KeePass database.

The following CLI revision supports exact UUID/JSON lookups; install it in your
controller user's isolated environment (requires uv and Git):

```sh
uv tool install 'git+https://github.com/data219/keepasshttp-cli.git@f02f5396ea6709e36eb6ab741c615b2e81fbb72b'
keepasshttp-cli associate
```

Pairing is deliberately interactive and per user. Do not copy the pairing
credentials between machines. The lookup never pairs or unlocks KeePass.
Pinning source does not lock the CLI's transitive Python dependencies.

## Install a release

Once the version is published, install the collection from its release tag:

```sh
ansible-galaxy collection install 'git+https://github.com/data219/ansible-collection-keepass-http.git,v1.0.0'
```

For a strictly immutable dependency, substitute the release commit SHA for
the tag.

## Install from source

```sh
ansible-galaxy collection build --output-path dist
ansible-galaxy collection install dist/data219-keepass_http-1.0.0.tar.gz
```

## Usage

Set a map in controller-accessible Ansible variables using only logical names
and entry UUIDs, not the secret values:

```yaml
keepass_http_entries:
  example_password: "01234567-89ab-cdef-0123-456789abcdef"
```

```yaml
- name: Fetch password
  ansible.builtin.set_fact:
    application_password: "{{ lookup('data219.keepass_http.keepass_http', 'example_password', require_mapping=true) }}"
  no_log: true
- name: Fetch username from the same entry
  ansible.builtin.set_fact:
    application_username: "{{ lookup('data219.keepass_http.keepass_http', 'example_password', field='username') }}"
  no_log: true
```

The example UUID is fictional. Alternatively, pass exact UUIDs using
`by_uuid=true`. `query()` returns one string per term in the original order;
use `query()` when requesting multiple values. The supported fields are
`password` and `username`. The default timeout is 135 seconds.

Missing or empty mappings return an empty string for compatibility with
optional secrets; use `require_mapping=true` to fail closed. Invalid UUIDs,
failed CLI commands, malformed JSON, and empty returned fields always fail.
The plugin does not trim retrieved strings. A mapped name must contain only
letters, digits and underscores. Neither names nor UUIDs enter a shell.

## Security

The controller executes the lookup, including when a task targets a remote
machine. Protect every consuming task with `no_log: true`, avoid fact
caching and debug output, and do not supply secrets in process arguments or
task-level environment variables. Disable sensitive diffs. The lookup does
not automatically skip check mode; call it only when the play's policy
permits access. Do not set `allow_unsafe=true` or intentionally re-template
secret strings.

KeePassHTTP and the CLI's pairing/keyring are the trust boundary. The local
controller and any executable it resolves through PATH must be trusted.
Do not expose KeePassHTTP to the network. The protocol is a legacy local
bridge, not a fully authenticated modern secrets service. See the CLI
project's security notes. Never expose an unlocked vault indiscriminately to
untrusted agents or workloads.

## Development

Run `python -m unittest discover -s tests -v` with Ansible on PATH.
The tests write a fake executable into a disposable directory and invoke
the real Ansible templater; no real vault is read. The collection can also
be tested with `ansible-test sanity` from its canonical
`ansible_collections/data219/keepass_http` path.

Licensed under GNU General Public License version 3 or (at your option) any later version.
