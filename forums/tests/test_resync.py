"""
Tests that deleting, moving or splitting leaves the Redis datastore in
forums.latest agreeing with the database.

The RSS feeds, the cached posts they hold and the homepage's latest topics are
kept up to date one new post at a time. Deleting, moving or splitting posts
used to leave them describing the posts as they were until newer posts pushed
those out. Each of those paths now ends in resync(), so after each one
verify() should find nothing.

Posts go through process_new_post and topics through process_new_topic, as the
Celery tasks run them, so each test starts from the state a live site would
be in. The caps are patched down to 3 so that a handful of posts fills the
feeds, and a delete has to bring an older post back in.

These run against the real Redis the suite already uses (test db 14).
"""
import datetime
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

import forums.latest
from core.services import get_redis_connection
from forums.latest import (ALL_FORUMS_RSS_KEY, POST_COUNT_KEY, POST_KEY,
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


class MoveSplitResyncTests(ResyncTestCase):
    """After moving a topic or splitting one, Redis matches the database."""

    def setUp(self):
        super().setUp()
        self.old = self.new_topic(self.shallow, self.alice)
        self.gear_post = self.new_topic(self.gear, self.alice)
        self.thread = self.new_topic(self.shallow, self.alice)
        self.middle = self.reply(self.thread.topic, self.bob)
        self.newest = self.reply(self.thread.topic, self.bob)
        self.assertInSync()

        self.client.force_login(User.objects.create_superuser('mod', '', 'pw'))

    def move(self, topic, forum):
        self.client.post(reverse('forums-mod_topic_move', args=[topic.id]),
                         {'forums': forum.id})
        self.assertEqual(Topic.objects.get(pk=topic.id).forum, forum)

    def split(self, posts, forum, split_at=False):
        data = {'name': 'Split off', 'forums': forum.id,
                'post_ids': [str(post.id) for post in posts]}
        if split_at:
            data['split-at'] = 'on'
        self.client.post(reverse('forums-mod_topic_split',
                                 args=[self.thread.topic_id]), data)
        return Topic.objects.get(name='Split off')

    def test_moving_a_topic(self):
        self.move(self.thread.topic, self.gear)

        self.assertInSync()

    def test_a_moved_post_still_in_a_feed_names_its_new_forum(self):
        """The newest post stays in the combined feed, so its cached copy is
        not one the resync writes for a post coming back into a feed.

        """
        self.move(self.thread.topic, self.gear)

        self.assertIn('"forum_name": "%s"' % self.gear.name,
                      self.conn.get(POST_KEY % self.newest.id))

    def test_moving_a_topic_into_a_private_forum(self):
        self.gear.category.groups.add(Group.objects.create(name='Inner'))
        cache.clear()

        self.move(self.thread.topic, self.gear)

        self.assertNotIn(self.newest.id, self.feed(ALL_FORUMS_RSS_KEY))
        self.assertInSync()

    def test_a_bulk_move(self):
        self.client.post(reverse('forums-mod_forum', args=[self.shallow.slug]),
                         {'topic_ids': [str(self.thread.topic_id),
                                        str(self.old.topic_id)],
                          'move': '1', 'forums': str(self.gear.id)})

        self.assertEqual(Topic.objects.get(pk=self.old.topic_id).forum,
                         self.gear)
        self.assertInSync()

    def test_splitting_selected_posts(self):
        self.split([self.middle, self.newest], self.gear)

        self.assertInSync()

    def test_splitting_at_a_post(self):
        """The thread stays listed, now by the post before the split."""
        new_topic = self.split([self.newest], self.shallow, split_at=True)

        self.assertInSync()
        self.assertEqual(new_topic.posts.get(), self.newest)
        self.assertIn('"date": %d' % int(self.middle.creation_date.timestamp()),
                      self.conn.get(UPDATED_TOPIC_KEY % self.thread.topic_id))

    def test_a_split_counts_its_new_topic_once(self):
        """The suite runs tasks at once, inside the request. A worker runs
        them after, which is when a new-topic task counting the split's topic
        would count it a second time. Defer them to model that.

        """
        queued = []
        with patch('forums.tasks.new_topic_task.delay', queued.append):
            self.split([self.newest], self.shallow, split_at=True)
        for topic_id in queued:
            process_new_topic(topic_id)

        self.assertInSync()
