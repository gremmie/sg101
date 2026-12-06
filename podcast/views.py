"""
Views for the podcast application.

"""
import os.path
from urllib.parse import urlparse

from django.shortcuts import render
from django.shortcuts import get_object_or_404

from podcast.models import Channel
from podcast.models import Item


def get_ext_from_url(url):
     """
     This function returns the extension part of the path from the given
     url.
     """
     ext = os.path.splitext(urlparse(url).path)[1]
     if ext.startswith('.'):
          ext = ext[1:]
     return ext


def audio_sources(ext, url, alt_ext, alt_url):
     """
     Returns the episode's media URLs in the order the player should try them:
     an m4a before an mp3, the order the site's players have always used.
     """
     sources = [url]
     if alt_url:
          if alt_ext == "m4a" and ext != "m4a":
               sources.insert(0, alt_url)
          else:
               sources.append(alt_url)
     return sources


def index(request):
    try:
        channel = Channel.objects.get(pk=1)
    except Channel.DoesNotExist:
        channel = None

    return render(request, 'podcast/index.html', {
        'channel': channel,
        })


def detail(request, id):
    podcast = get_object_or_404(Item.objects.select_related(), pk=id)

    ext = get_ext_from_url(podcast.enclosure_url)
    alt_ext = None
    if podcast.alt_enclosure_url:
        alt_ext = get_ext_from_url(podcast.alt_enclosure_url)

    sources = audio_sources(ext, podcast.enclosure_url, alt_ext,
                            podcast.alt_enclosure_url)

    return render(request, 'podcast/detail.html', {
        'channel': podcast.channel,
        'podcast': podcast,
        'ext': ext,
        'alt_ext': alt_ext,
        'sources': sources,
        })


def feed(request):
    try:
        channel = Channel.objects.get(pk=1)
    except Channel.DoesNotExist:
        channel = None

    if channel:
        channel.items = Item.objects.filter(channel=channel)

    return render(request, 'podcast/feed.xml', {
        'channel': channel,
        })
