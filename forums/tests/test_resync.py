"""
Tests that a delete leaves the Redis datastore in forums.latest agreeing with
the database.

The RSS feeds, the cached posts they hold and the homepage's latest topics are
kept up to date one new post at a time. Deleting posts used to leave them
describing the deleted posts until newer posts pushed those out. Every delete
path now ends in resync(), so after each one verify() should find nothing.

Posts go through process_new_post and topics through process_new_topic, as the
Celery tasks run them, so each test starts from the state a live site would
be in. The caps are patched down to 3 so that a handful of posts fills the
feeds, and a delete has to bring an older post back in.

These run against the real Redis the suite already uses (test db 14).
"""
import datetime
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

import forums.latest
from core.services import get_redis_connection
from forums.latest import (ALL_FORUMS_RSS_KEY, POST_COUNT_KEY,
                           UPDATED_TOPIC_KEY,
                           process_new_post, process_new_topic, resync,
                           verify)
from forums.models import Forum, Post, Topic
from forums.tools import delete_user_posts
from forums.views.main import _bulk_delete, delete_single_post


CAP = 3


def clear_forums_redis(conn):
    keys = conn.keys('forums:*')
    if keys:
        conn.delete(*keys)


class ResyncTestCase(TestCase):
    fixtures = ['forums.json']

    def setUp(self):
        self.conn = get_redis_connection()
        clear_forums_redis(self.conn)
        self.addCleanup(clear_forums_redis, self.conn)
        cache.clear()
        self.addCleanup(cache.clear)

        for name in ('MAX_POSTS', 'MAX_UPDATED_TOPICS'):
            patcher = patch.object(forums.latest, name, CAP)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.alice = User.objects.create_user('alice', '', 'pw')
        self.bob = User.objects.create_user('bob', '', 'pw')
        self.shallow = Forum.objects.get(slug='shallow-end')
        self.gear = Forum.objects.get(slug='gear')
        self.minutes = 0

    def new_topic(self, forum, user):
        topic = Topic.objects.create(forum=forum, name='topic', user=user)
        process_new_topic(topic.id)
        return self.reply(topic, user)

    def reply(self, topic, user, process=True):
        """
        A post, created and then processed as the new-post task does. Each is
        a minute after the last: the updated topics are scored in whole
        seconds, and Redis orders a tie by comparing the IDs as strings.

        """
        post = Post.objects.create(topic=topic, user=user, body='body')
        self.minutes += 1
        when = timezone.now() + datetime.timedelta(minutes=self.minutes)
        Post.objects.filter(pk=post.pk).update(creation_date=when,
                                               update_date=when)
        # The receiver chose last_post by date before this one was moved on.
        Topic.objects.filter(pk=topic.pk).update(last_post=post,
                                                 update_date=when)
        post.refresh_from_db()
        if process:
            process_new_post(post.id)
        return post

    def feed(self, key):
        return [int(n) for n in self.conn.lrange(key, 0, -1)]

    def assertInSync(self):
        self.assertEqual(verify(self.conn), [])


class DeleteResyncTests(ResyncTestCase):
    """After each way of deleting posts, Redis matches the database."""

    def setUp(self):
        super().setUp()
        # More posts than the caps in each feed and in the topics, so every
        # delete below takes something that has to be refilled.
        self.old = self.new_topic(self.shallow, self.alice)
        self.gear_post = self.new_topic(self.gear, self.alice)
        self.thread = self.new_topic(self.shallow, self.alice)
        self.middle = self.reply(self.thread.topic, self.bob)
        self.newest = self.reply(self.thread.topic, self.bob)
        self.lone = self.new_topic(self.shallow, self.bob)
        self.assertInSync()

    def test_deleting_a_post(self):
        delete_single_post(Post.objects.get(pk=self.middle.pk))

        self.assertInSync()

    def test_a_deleted_post_leaves_the_feeds(self):
        delete_single_post(Post.objects.get(pk=self.middle.pk))

        self.assertNotIn(self.middle.id, self.feed(ALL_FORUMS_RSS_KEY))
        self.assertIsNone(self.conn.get(forums.latest.POST_KEY %
                                        self.middle.id))

    def test_deleting_a_topics_newest_post(self):
        """The topic stays listed, now by the post before (#68)."""
        delete_single_post(Post.objects.get(pk=self.newest.pk))

        self.assertInSync()
        entry = self.conn.get(UPDATED_TOPIC_KEY % self.thread.topic_id)
        self.assertIn('"author": "bob"', entry)
        when = int(self.middle.creation_date.timestamp())
        self.assertIn('"date": %d' % when, entry)
        # And it is placed by that post's time. Its place among these topics
        # happens not to change, which verify() alone would not notice.
        self.assertEqual(self.conn.zscore(forums.latest.UPDATED_TOPICS_SET_KEY,
                                          self.thread.topic_id), when)

    def test_deleting_a_topics_only_post(self):
        delete_single_post(Post.objects.get(pk=self.lone.pk))

        self.assertInSync()

    def test_a_moderator_deleting_a_topic(self):
        moderator = User.objects.create_superuser('mod', '', 'pw')
        self.client.force_login(moderator)

        self.client.post(reverse('forums-mod_topic_delete',
                                 args=[self.thread.topic_id]))

        self.assertFalse(Topic.objects.filter(
            pk=self.thread.topic_id).exists())
        self.assertInSync()

    def test_a_bulk_delete(self):
        _bulk_delete(self.shallow, [self.thread.topic_id, self.lone.topic_id])

        self.assertInSync()

    def test_deleting_a_spammers_posts(self):
        """Bob's topic goes; Alice's thread survives without his replies."""
        delete_user_posts(self.bob)

        self.assertTrue(Topic.objects.filter(
            pk=self.thread.topic_id).exists())
        self.assertInSync()


class ResyncRaceTests(ResyncTestCase):
    """A new post's task can run while a resync is in progress."""

    def setUp(self):
        super().setUp()
        self.first = self.new_topic(self.shallow, self.alice)
        self.assertInSync()

    def test_a_post_processed_during_a_resync_is_kept(self):
        """The resync read the database before the post existed. Without the
        WATCH it would write back feeds that leave the post out.

        """
        real = forums.latest._expected_feeds
        arrived = []

        def post_arrives_after_the_read(public_forums):
            feeds = real(public_forums)
            if not arrived:
                arrived.append(self.reply(self.first.topic, self.bob))
            return feeds

        with patch.object(forums.latest, '_expected_feeds',
                          post_arrives_after_the_read):
            resync()

        self.assertIn(arrived[0].id, self.feed(ALL_FORUMS_RSS_KEY))
        self.assertInSync()

    def test_a_post_processed_after_a_resync_is_held_once(self):
        """The resync found the post in the database before its task ran, so
        the task finds it already in the feeds.

        """
        post = self.reply(self.first.topic, self.bob, process=False)
        resync()
        process_new_post(post.id)

        self.assertEqual(self.feed(ALL_FORUMS_RSS_KEY).count(post.id), 1)
        # The post count is the exception: the resync counted the post and
        # its task then counts it again, one over until the next delete.
        problems = [p for p in verify(self.conn)
                    if not p.startswith(POST_COUNT_KEY)]
        self.assertEqual(problems, [])

    def test_processing_a_post_twice_holds_it_once(self):
        """As when Celery runs a task again after a worker dies."""
        post = self.reply(self.first.topic, self.bob)
        process_new_post(post.id)

        self.assertEqual(self.feed(ALL_FORUMS_RSS_KEY).count(post.id), 1)
        # Counted twice, as the second run cannot tell it has seen the post.
        problems = [p for p in verify(self.conn)
                    if not p.startswith(POST_COUNT_KEY)]
        self.assertEqual(problems, [])
