# Copyright (c) 2026 Jan Markmann
# SPDX-License-Identifier: GPL-3.0-or-later

# GNU General Public License version 3 or later (see LICENSE).
"""Read an exact KeePass entry through a paired controller-local CLI."""

DOCUMENTATION = r"""
name: keepass_http
short_description: Read a KeePass entry with keepasshttp-cli
version_added: "1.0.0"
author: Jan Markmann (@data219)
description:
  - Read an exact KeePass entry from the paired CLI on the Ansible controller.
  - Resolve logical names through O(entries), or supply UUIDs directly using O(by_uuid).
  - Return an empty string when a logical name is not mapped unless O(require_mapping) is enabled.
  - Fail when a configured entry cannot be retrieved. CLI output is never included in an error.
requirements:
  - keepasshttp-cli with JSON and exact UUID support, available on the controller PATH.
  - A paired, unlocked KeePass database served by a trusted local KeePassHTTP listener.
options:
  _terms:
    description: Logical entry names, or explicit UUIDs when O(by_uuid=true).
    required: true
    type: list
    elements: str
  entries:
    description: Map of logical names to exact KeePass UUIDs.
    type: dict
    default: {}
    vars:
      - name: keepass_http_entries
  field:
    description: Entry field to retrieve.
    type: str
    choices: [password, username]
    default: password
  by_uuid:
    description: Treat lookup terms as exact UUIDs rather than logical names.
    type: bool
    default: false
  require_mapping:
    description: Fail when a logical name has no mapping.
    type: bool
    default: false
  timeout:
    description: Maximum CLI execution time in seconds.
    type: int
    default: 135
"""

EXAMPLES = r"""
- name: Set a mapped password
  ansible.builtin.set_fact:
    effective_password: "{{ lookup('data219.keepass_http.keepass_http', 'example_password') }}"
  no_log: true
- name: Retrieve the username from an explicit UUID
  ansible.builtin.set_fact:
    effective_username: "{{ lookup('data219.keepass_http.keepass_http', '01234567-89ab-cdef-0123-456789abcdef', by_uuid=true, field='username') }}"
  no_log: true
"""

RETURN = r"""
_raw:
  description: Field values in term order.
  type: list
  elements: str
"""


import json
import re
import shutil
import subprocess
from collections.abc import Mapping
from uuid import UUID

from ansible.errors import AnsibleError
from ansible.plugins.lookup import LookupBase


def read_secret(entries, term, field="password", by_uuid=False, require_mapping=False, timeout=135):
    """Retrieve a string without putting child output in exceptions."""
    if field not in ("password", "username"):
        raise AnsibleError("KeePassHTTP field must be password or username.")
    if not isinstance(entries, Mapping):
        raise AnsibleError("keepass_http_entries must be a mapping of names to UUIDs.")
    if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout < 1:
        raise AnsibleError("KeePassHTTP timeout must be a positive number of seconds.")
    if by_uuid:
        raw_uuid = term
    else:
        if not isinstance(term, str) or re.fullmatch(r"[a-zA-Z0-9_]+", term) is None:
            raise AnsibleError("KeePassHTTP lookup needs a logical secret name.")
        raw_uuid = entries.get(term)
        if raw_uuid is None or raw_uuid == "":
            if require_mapping:
                raise AnsibleError("KeePassHTTP logical secret is not mapped.")
            return ""
    try:
        if not isinstance(raw_uuid, str):
            raise ValueError
        normalized_uuid = UUID(raw_uuid).hex
    except (TypeError, AttributeError, ValueError):
        raise AnsibleError("Invalid KeePass UUID.") from None

    executable = shutil.which("keepasshttp-cli")
    if executable is None:
        raise AnsibleError("keepasshttp-cli is unavailable on the controller.")
    arguments = [executable, "get", "--uuid", normalized_uuid, "--json"]
    if field == "username":
        arguments += ["--field", "username"]
    try:
        result = subprocess.run(arguments, capture_output=True, check=False, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise AnsibleError("KeePassHTTP CLI could not complete the lookup.") from None
    if result.returncode:
        raise AnsibleError("KeePassHTTP lookup failed. Check pairing, database and UUID.")
    try:
        value = json.loads(result.stdout)
    except (ValueError, UnicodeError):
        raise AnsibleError("KeePassHTTP CLI returned invalid JSON.") from None
    if not isinstance(value, str) or not value:
        raise AnsibleError("KeePassHTTP entry has no usable requested field.")
    return value


class LookupModule(LookupBase):
    """Ansible lookup entry point."""

    def run(self, terms, variables=None, **kwargs):
        self.set_options(var_options=variables, direct=kwargs)
        options = {name: self.get_option(name) for name in (
            "entries", "field", "by_uuid", "require_mapping", "timeout",
        )}
        return [read_secret(term=term, **options) for term in terms]
