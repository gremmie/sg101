"""
Unit tests for the bio flag utility.

"""
from django.test import TestCase


class FlagsTestCase(TestCase):
    def test_flag_loading(self):
        import bio.flags

        # Just make sure we have data and didn't blow up.
        self.assertNotEqual(len(bio.flags.FLAG_DATA), 0)
        self.assertNotEqual(len(bio.flags.FLAG_CHOICES), 0)
        self.assertEqual(len(bio.flags.FLAG_DATA), len(bio.flags.FLAG_CHOICES))



class FlagIconTagTestCase(TestCase):
    """The flag_icon template tag, rendered as a page renders it."""

    def render(self, code, size='small'):
        from django.template import Context, Template
        template = Template('{% load bio_tags %}{% flag_icon code size %}')
        return template.render(Context({'code': code, 'size': size}))

    def test_a_known_code_shows_its_flag(self):
        html = self.render('us')
        self.assertIn('flags/24/us.png', html)
        self.assertIn('alt="United States"', html)

    def test_a_known_code_shows_its_name_in_the_large_size(self):
        html = self.render('us', 'large')
        self.assertIn('flags/64/us.png', html)
        self.assertIn('United States', html)

    def test_an_unknown_code_shows_no_flag(self):
        # The flag data's keys are lowercase, so 'US' is not among them.
        for code in ('US', 'zz', ''):
            for size in ('small', 'large'):
                with self.subTest(code=code, size=size):
                    self.assertNotIn('<img', self.render(code, size))
