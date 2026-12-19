"""Tests that no page still links to the retired MoinMoin wiki.

`wiki.surfguitar101.com` outlives this branch: it keeps running on the old host
until that host is retired, so the links were live right up to the moment they
were removed here. What must not happen is the new site launching with menu
entries pointing at a hostname that is about to stop resolving.

These render real pages rather than grepping the templates, for the same reason
the calendar's navigation tests do -- a template is only a claim about what a
page contains until something renders it. Every page wears `v3/base.html`, so
the home page stands for the site's menu.

The wiki's content is archived under `archive/wiki/`.

"""
from django.test import TestCase
from django.urls import reverse


class NoWikiLinksTestCase(TestCase):

    def _assert_no_wiki_link(self, url_name):
        response = self.client.get(reverse(url_name))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'wiki.surfguitar101.com')

    def test_the_menu_has_no_wiki_link(self):
        """`v3/base.html`, which carried it under Surf Music."""
        self._assert_no_wiki_link('home')

    def test_the_contact_page_does_not_send_people_to_the_wiki_faq(self):
        """The contact form pointed at the wiki's `Sg101Faq`; it points at
        the site's own FAQ page now."""
        self._assert_no_wiki_link('contact-form')


class FaqLinksTestCase(TestCase):

    def test_the_footer_links_to_the_faq(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, f'href="{reverse("faq")}"')

    def test_the_contact_page_links_to_the_faq(self):
        response = self.client.get(reverse('contact-form'))
        self.assertContains(response, 'site FAQ')
        self.assertContains(response, f'href="{reverse("faq")}"', count=2)
