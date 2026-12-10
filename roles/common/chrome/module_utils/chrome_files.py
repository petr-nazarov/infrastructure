"""Chrome profiles, one per context: the entries in Local State and each profile's Preferences.

Chrome keeps both in memory and writes them back on quit, so they are only edited with
Chrome closed. No ansible imports: the tests load this file directly.
"""
import copy
import time

AVATAR = "chrome://theme/IDR_PROFILE_AVATAR_26"


def argb(hex_color):
    """#rrggbb as the signed 32-bit ARGB int Chrome stores colors as."""
    value = 0xFF000000 | int(hex_color.lstrip("#"), 16)
    return value - (1 << 32) if value >= (1 << 31) else value


def wanted_profiles(contexts, palette, aliases=None):
    """One profile per login jar: a context's container, or Personal for those without one."""
    aliases = aliases or {}
    out, seen = [], set()
    for context in contexts:
        name = context.get("container") or "Personal"
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({"name": name, "color": palette[context["color"]]["hex"],
                    "aliases": list(aliases.get(name) or [])})
    return out


def _find(cache, profile):
    names = [n.lower() for n in [profile["name"]] + profile["aliases"]]
    for directory, info in cache.items():
        if (info.get("name") or "").lower() in names or directory.lower() == profile["name"].lower():
            return directory
    return None


def merge_local_state(state, profiles, now=None):
    """Make Local State list every profile. Existing ones are found by name, alias or
    directory and keep their directory (and so their logins); new ones get a directory named
    after the profile. Profiles nothing names stay. Returns (state, {name: directory}, changes,
    names of the profiles that were created or adopted in this call).
    """
    state = copy.deepcopy(state)
    changes, dirs, fresh = [], {}, set()
    section = state.setdefault("profile", {})
    cache = section.setdefault("info_cache", {})
    order = section.setdefault("profiles_order", list(cache))
    for profile in profiles:
        directory = _find(cache, profile)
        color = argb(profile["color"])
        if directory is None:
            directory = profile["name"]
            # Every key Chrome itself writes for a new profile: it crashes on start
            # (bad_optional_access) when an entry lacks some of them
            metrics = section.setdefault("metrics", {})
            bucket = metrics.get("next_bucket_index", len(cache) + 1)
            metrics["next_bucket_index"] = bucket + 1
            section["profiles_created"] = section.get("profiles_created", len(cache)) + 1
            cache[directory] = {
                "name": profile["name"], "is_using_default_name": False, "avatar_icon": AVATAR,
                "is_using_default_avatar": True, "is_ephemeral": False, "managed_user_id": "",
                "user_name": "", "gaia_id": "", "background_apps": False,
                "is_consented_primary_account": False, "force_signin_profile_locked": False,
                "signin.with_credential_provider": False, "metrics_bucket_index": bucket,
                "active_time": now if now is not None else time.time(),
                "profile_color_seed": color, "profile_highlight_color": color,
                "default_avatar_fill_color": color, "default_avatar_stroke_color": argb("#202124"),
            }
            changes.append("%s: new profile" % profile["name"])
            fresh.add(profile["name"])
        else:
            info = cache[directory]
            # The color is given once, when the profile is adopted: Chrome maps it to its own
            # tones afterwards, so comparing it again would find a difference on every run
            if info.get("name") != profile["name"]:
                changes.append("%s: renamed from %r, color %s" % (profile["name"], info.get("name"),
                                                                 profile["color"]))
                info["name"] = profile["name"]
                info["is_using_default_name"] = False
                info.update(profile_color_seed=color, profile_highlight_color=color,
                            default_avatar_fill_color=color)
                fresh.add(profile["name"])
        if directory not in order:
            order.append(directory)
        dirs[profile["name"]] = directory
    return state, dirs, changes, fresh


def merge_preferences(prefs, profile, set_color=False):
    """The profile's own name, and with set_color its color theme, in its Preferences.
    Returns (prefs, changed)."""
    new = copy.deepcopy(prefs)
    p = new.setdefault("profile", {})
    p["name"] = profile["name"]
    p["using_default_name"] = False
    p.setdefault("avatar_index", 26)
    if set_color:
        theme = new.setdefault("browser", {}).setdefault("theme", {})
        theme["user_color2"] = argb(profile["color"])
        theme.setdefault("color_variant2", 1)
        theme.setdefault("color_scheme2", 0)
        new.setdefault("extensions", {}).setdefault("theme", {})["id"] = "user_color_theme_id"
    return new, new != prefs
