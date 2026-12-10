#!/usr/bin/python
# Makes Chrome hold one profile per context (see chrome_files). Chrome must be closed: it
# keeps Local State and Preferences in memory and writes them back on quit. Supports check
# mode, which the role uses to decide whether to quit Chrome.
import json
import os
import shutil
import time

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.chrome_files import merge_local_state, merge_preferences, wanted_profiles

DOCUMENTATION = r"""
module: chrome_profiles
short_description: Ensure a named, colored Chrome profile per context
options:
  user_data_dir: {type: path, required: true, description: Chrome's user data directory}
  contexts: {type: list, elements: dict, required: true, description: "the Zen contexts: name, color, container"}
  palette: {type: dict, required: true, description: "color name -> {hex, container}"}
  aliases: {type: dict, description: "profile name -> names an existing profile may carry"}
"""


def write_json(path, data):
    tmp = path + ".ansible-tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def main():
    module = AnsibleModule(
        argument_spec=dict(
            user_data_dir=dict(type="path", required=True),
            contexts=dict(type="list", elements="dict", required=True),
            palette=dict(type="dict", required=True),
            aliases=dict(type="dict", default={}),
        ),
        supports_check_mode=True,
    )
    root = module.params["user_data_dir"]
    state_file = os.path.join(root, "Local State")
    # Chrome writes Local State (with its encryption key reference) on first start
    if not os.path.exists(state_file):
        module.fail_json(msg="%s missing, start Chrome once first" % state_file)
    with open(state_file) as f:
        state = json.load(f)

    profiles = wanted_profiles(module.params["contexts"], module.params["palette"], module.params["aliases"])
    new_state, dirs, changes, fresh = merge_local_state(state, profiles)

    prefs_out = {}
    for profile in profiles:
        path = os.path.join(root, dirs[profile["name"]], "Preferences")
        prefs = {}
        if os.path.exists(path):
            with open(path) as f:
                prefs = json.load(f)
        new_prefs, changed = merge_preferences(prefs, profile, set_color=profile["name"] in fresh)
        if changed:
            prefs_out[path] = new_prefs
            if not any(c.startswith(profile["name"] + ":") for c in changes):
                changes.append("%s: name in its preferences" % profile["name"])

    if changes and not module.check_mode:
        backup_dir = os.path.join(root, "local-state-ansible")
        os.makedirs(backup_dir, mode=0o700, exist_ok=True)
        shutil.copy2(state_file, os.path.join(backup_dir, "Local State-%s" % time.strftime("%Y%m%d-%H%M%S")))
        for path, prefs in prefs_out.items():
            os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
            write_json(path, prefs)
        write_json(state_file, new_state)

    module.exit_json(changed=bool(changes), changes=changes, profiles=dirs)


if __name__ == "__main__":
    main()
