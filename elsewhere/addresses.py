"""Read what a member typed for a social network into the name its link needs.

Each network links as a URL template with one blank, and members fill the
blank as often with the whole address of their profile as with the name the
template wants, which makes a dead link. This reads an address on a
network's own site down to that name; anything else typed is kept as a name,
with the obvious extras (spaces, an @, a trailing slash, a query) trimmed.

An address that cannot be read as a profile is refused rather than stored as
a dead link: one from another site, or one from the right site that names no
member (a search, a video, a share link).

Where two networks share a site, as Bandcamp's artist and fan pages do, the
address itself says which was meant, and the answer can switch to the other.

Nothing here fetches anything: it reads the shape of the address only.

"""
import re
from collections import namedtuple
from urllib.parse import urlsplit


class AddressError(ValueError):
    """What was typed is an address that cannot be read as a profile.

    kind is 'other-site' when the address is not on the network's site,
    'not-a-profile' when it is on the site but names no member, and
    'youtube-channel' for a YouTube address that has no username or handle.

    """
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


# slug: the network the address belongs to. hosts: the host names its
# addresses use, after a leading www., m. or mobile. is dropped. subdomain: for
# networks whose profiles are name.<subdomain>, that parent domain. pattern:
# matched in full against the path (without its leading slash) and the query,
# with the name in the group "name". reserved: names (their first segment,
# where a name can have several) or subdomains that are pages of the site
# rather than members.
Rule = namedtuple('Rule', 'slug hosts pattern subdomain reserved',
                  defaults=(None, '', frozenset()))

NAME = r'(?P<name>[\w\-]+(?:\.[\w\-]+)*)'
REST = r'(?:[/?#].*)?'


def _rule(slug, hosts, pattern=None, subdomain='', reserved=()):
    return Rule(slug, frozenset(hosts),
                re.compile(pattern, re.IGNORECASE) if pattern else None,
                subdomain, frozenset(reserved))


RULES = [
    _rule('bandcamp', [], subdomain='bandcamp.com',
          reserved=['daily', 'get', 'blog', 'help', 'merch']),
    _rule('bandcampfan', ['bandcamp.com'], NAME + REST,
          reserved=['about', 'artists', 'discover', 'fans', 'help', 'labels',
                    'login', 'search', 'signup', 'tag', 'terms_of_use']),
    _rule('facebook', ['facebook.com', 'facebook', 'fb.com'],
          r'profile\.php\?(?:.*&)?id=(?P<name>\d+)(?:&.*)?'),
    _rule('facebook', ['facebook.com', 'facebook', 'fb.com'],
          r'(?!.*\.php)(?P<name>[\w.\-]+(?:/[\w.\-]+)*)/?(?:[?#].*)?',
          reserved=['groups', 'events', 'hashtag', 'photo', 'photos',
                    'search', 'share', 'sharer', 'story', 'watch']),
    _rule('flickr', ['flickr.com'], r'(?:photos|people)/' + NAME + REST,
          reserved=['tags', 'search']),
    _rule('foursquare', ['foursquare.com'],
          r'user(?:\?(?:.*&)?uid=|/)(?P<name>\d+)' + REST),
    _rule('github', ['github.com'], NAME + REST,
          reserved=['about', 'explore', 'features', 'login', 'marketplace',
                    'search', 'settings', 'topics', 'trending']),
    _rule('goodreads', ['goodreads.com'], r'user/show/' + NAME + REST),
    _rule('lastfm', ['last.fm', 'lastfm.com'], r'user/' + NAME + REST),
    _rule('kofi', ['ko-fi.com'], NAME + REST,
          reserved=['about', 'account', 'album', 'explore', 'home', 'i',
                    'login', 'manage', 'post', 's', 'signup', 'summary']),
    _rule('linkedin', ['linkedin.com'], r'in/' + NAME + REST),
    _rule('mewe', ['mewe.com'], r'i/' + NAME + REST),
    _rule('myspace', ['myspace.com'], NAME + REST,
          reserved=['discover', 'search', 'signin', 'signup']),
    _rule('pandora', ['pandora.com'], r'profile/' + NAME + REST),
    # Patreon's page addresses have moved from /<name> to /c/<name> to
    # /cw/<name>, and each redirects to the last; a page with no name of its
    # own is user?u=<number>, which redirects to it too.
    _rule('patreon', ['patreon.com'], r'(?P<name>user\?u=\d+)(?:&.*)?'),
    _rule('patreon', ['patreon.com'], r'(?:c/|cw/|join/)?' + NAME + REST,
          reserved=['about', 'create', 'explore', 'home', 'login', 'messages',
                    'notifications', 'posts', 'pricing', 'search', 'settings',
                    'signup', 'user']),
    _rule('redbubble', ['redbubble.com'], r'people/' + NAME + REST),
    _rule('reddit', ['reddit.com', 'old.reddit.com', 'new.reddit.com'],
          r'(?:user|u)/' + NAME + REST),
    _rule('soundcloud', ['soundcloud.com'], NAME + REST,
          reserved=['charts', 'discover', 'mobile', 'pages', 'search',
                    'signin', 'stations', 'stream', 'terms-of-use', 'upload',
                    'you']),
    # Share links: on SoundCloud's site, but they name a track, not a member.
    _rule('soundcloud', ['on.soundcloud.com']),
    _rule('tumblr', [], subdomain='tumblr.com',
          reserved=['assets', 'help', 'media', 'staff']),
    _rule('tumblr', ['tumblr.com'], r'(?:blog/view/)?' + NAME + REST,
          reserved=['blog', 'dashboard', 'explore', 'help', 'login',
                    'register', 'search', 'settings', 'tagged']),
    _rule('twitter', ['x.com', 'twitter.com'], NAME + REST,
          reserved=['explore', 'hashtag', 'home', 'i', 'intent', 'login',
                    'messages', 'notifications', 'search', 'settings',
                    'share']),
    _rule('vimeo', ['vimeo.com'], r'(?!\d+(?:[/?#]|$))' + NAME + REST,
          reserved=['blog', 'categories', 'channels', 'features', 'groups',
                    'help', 'log_in', 'ondemand', 'search', 'showcase',
                    'upload', 'watch']),
    _rule('youtube', ['youtube.com', 'youtu.be'], r'(?:user/|@)' + NAME + REST),
]

SLUGS = {rule.slug for rule in RULES}

# Networks whose addresses can be told apart by the address alone, so a
# member who chose one and pasted the other's address meant the other.
SHARED_SITES = [{'bandcamp', 'bandcampfan'}]

# The top-level domains a bare address (one with no https://) is recognised
# by, beyond the hosts the rules know.
COMMON_TLDS = {'com', 'net', 'org', 'io', 'me', 'co', 'fm', 'be', 'ly', 'tv'}

DROPPED_PREFIXES = ('www.', 'm.', 'mobile.')


def _host(netloc):
    host = netloc.lower().rsplit('@', 1)[-1].split(':', 1)[0]
    for prefix in DROPPED_PREFIXES:
        if host.startswith(prefix):
            return host[len(prefix):]
    return host


def _known_host(host):
    return any(host in rule.hosts
               or (rule.subdomain and (host == rule.subdomain
                                       or host.endswith('.' + rule.subdomain)))
               for rule in RULES)


def _as_address(value):
    """The parts of value if it is an address, else None."""
    if re.match(r'^[a-z][a-z0-9+.\-]*://', value, re.IGNORECASE):
        return urlsplit(value)
    first = re.split(r'[/?#]', value, maxsplit=1)[0]
    host = _host(first)
    if '.' not in first:
        return None
    if (first.lower().startswith('www.') or _known_host(host)
            or host.rsplit('.', 1)[-1] in COMMON_TLDS):
        return urlsplit('https://' + value)
    return None


def _match(rule, host, path, query):
    """The name rule reads from an address, or None."""
    if rule.subdomain:
        suffix = '.' + rule.subdomain
        if not host.endswith(suffix):
            return None
        name = host[:-len(suffix)]
        if '.' in name or name in rule.reserved:
            return None
        return name

    if host not in rule.hosts or rule.pattern is None:
        return None
    target = path.lstrip('/') + ('?' + query if query else '')
    match = rule.pattern.fullmatch(target)
    if not match:
        return None
    name = match.group('name')
    if name.split('/', 1)[0].lower() in rule.reserved:
        return None
    return name


def _on_site(slug, host):
    return any(rule.slug == slug and (host in rule.hosts or (
        rule.subdomain and (host == rule.subdomain
                            or host.endswith('.' + rule.subdomain))))
        for rule in RULES)


def _same_site(a, b):
    return a == b or any({a, b} <= shared for shared in SHARED_SITES)


def read(network, value):
    """Return (network, name) for what a member typed against network.

    The network comes back changed only between networks that share a site.
    Raises AddressError for an address that cannot be read as a profile.

    """
    value = value.strip()
    parts = _as_address(value)
    if parts is None:
        name = re.split(r'[?#]', value, maxsplit=1)[0].lstrip('@').rstrip('/')
        return network, name

    if network not in SLUGS:
        # A network added without a rule: nothing to read it by.
        return network, value

    host = _host(parts.netloc)
    for rule in RULES:
        if not _same_site(rule.slug, network):
            continue
        name = _match(rule, host, parts.path, parts.query)
        if name:
            return rule.slug, name

    if not any(_on_site(slug, host) for slug in SLUGS
               if _same_site(slug, network)):
        raise AddressError('other-site')
    if network == 'youtube':
        raise AddressError('youtube-channel')
    raise AddressError('not-a-profile')
