"""
Module loader — pure functions, no Django dependency.

load_module_settings(module_paths)
    Iterates each module's conf.py and merges INSTALLED_APPS, MIDDLEWARE,
    AUTHENTICATION_BACKENDS, and any MODULE_SETTINGS dict into one result dict.

load_module_urls(module_paths)
    Returns a list of (url_prefix, urlconf_dotted_path) for each module
    that has a urls.py, using the URL_PREFIX attribute defined there.
"""
import importlib


def load_module_settings(module_paths: list) -> dict:
    """
    Merge settings from each module's conf.py into a single dict.

    For each path in module_paths, imports ``<path>.conf`` and appends its
    INSTALLED_APPS, MIDDLEWARE, and AUTHENTICATION_BACKENDS lists to the
    result, then merges any key/value pairs declared in MODULE_SETTINGS.
    Modules that lack a conf.py are silently skipped.

    Returns a dict with at least the keys INSTALLED_APPS, MIDDLEWARE,
    and AUTHENTICATION_BACKENDS (each a list) plus any extra keys from
    MODULE_SETTINGS (e.g. LOGIN_URL, RATELIMIT_USE_CACHE).
    """
    result: dict = {
        'INSTALLED_APPS': [],
        'MIDDLEWARE': [],
        'AUTHENTICATION_BACKENDS': [],
    }
    for path in module_paths:
        path = path.strip()
        if not path:
            continue
        try:
            conf = importlib.import_module(f'{path}.conf')
        except ImportError:
            continue
        for key in ('INSTALLED_APPS', 'MIDDLEWARE', 'AUTHENTICATION_BACKENDS'):
            # Several modules may need the same Django app (e.g. django.contrib.admin);
            # keep the first occurrence so Django doesn't see duplicate labels.
            result[key] += [item for item in getattr(conf, key, []) if item not in result[key]]
        for k, v in getattr(conf, 'MODULE_SETTINGS', {}).items():
            result[k] = v
    return result


def load_module_urls(module_paths: list) -> list:
    """
    Collect (url_prefix, urlconf_dotted_path) pairs for each enabled module.

    For each path in module_paths, imports ``<path>.urls`` and reads its
    URL_PREFIX attribute (defaults to '' if absent). Modules that lack a
    urls.py are silently skipped.

    Returns a list of (prefix, urlconf) tuples ready to be passed to
    django.urls.include() inside core/urls.py.
    """
    routes = []
    for path in module_paths:
        path = path.strip()
        if not path:
            continue
        urlconf = f'{path}.urls'
        try:
            urls_module = importlib.import_module(urlconf)
        except ImportError:
            continue
        prefix = getattr(urls_module, 'URL_PREFIX', '')
        routes.append((prefix, urlconf))
    return routes
