"""Tests for preparing an image for storage, run on real image bytes."""
import unittest
from io import BytesIO
from unittest import mock

from PIL import Image, ImageCms

from core.images.process import ImageRejected, prepare_image
from core.images.utils import orient_image
from core.tests.images.imagemakers import (_gradient, gif_bytes, jpeg_bytes,
                                           opened, oriented_jpeg_bytes,
                                           png_bytes)

GPS = 0x8825


def image_bytes(image_format, size=(400, 300), **options):
    out = BytesIO()
    _gradient(size).save(out, image_format, **options)
    return out.getvalue()


def corner(image):
    """Which corner of a _gradient() is at the top left, by its red and green,
    which grow to the right and downward."""
    red, green = image.convert('RGB').getpixel((2, 2))[:2]
    return red > 127, green > 127


class PrepareImageTests(unittest.TestCase):

    def prepare(self, data, **rules):
        return prepare_image(BytesIO(data), **rules)

    def test_each_format_is_kept(self):
        for image_format, ext in (('JPEG', '.jpg'), ('PNG', '.png'),
                                  ('WEBP', '.webp'), ('GIF', '.gif')):
            with self.subTest(image_format=image_format):
                result = self.prepare(image_bytes(image_format),
                                      max_size=(200, 200), thumb_size=(100, 100))
                image, thumb = opened(result.image), opened(result.thumb)
                self.assertEqual(result.ext, ext)
                self.assertEqual((image.format, image.size),
                                 (image_format, (200, 150)))
                self.assertEqual((thumb.format, thumb.size),
                                 (image_format, (100, 75)))

    def test_alpha_is_kept(self):
        result = self.prepare(png_bytes(), max_size=(200, 200), quality=88)

        low, high = opened(result.image).getchannel('A').getextrema()
        self.assertLess(low, high)

    def test_a_jpeg_holding_several_pictures_is_a_jpeg(self):
        """Phones write these; Pillow calls the format MPO."""
        data = image_bytes('MPO', save_all=True,
                           append_images=[_gradient((80, 60))])
        self.assertEqual(opened(data).format, 'MPO')

        result = self.prepare(data, formats={'JPEG'}, quality=88)

        self.assertEqual((opened(result.image).format, result.ext),
                         ('JPEG', '.jpg'))

    def test_every_orientation_is_turned_upright(self):
        # What is at the top left of the upright picture, as (right, bottom) of
        # the stored one.
        corners = {1: (False, False), 2: (True, False), 3: (True, True),
                   4: (False, True), 5: (False, False), 6: (False, True),
                   7: (True, True), 8: (True, False)}
        for orientation, expected in corners.items():
            with self.subTest(orientation=orientation):
                result = self.prepare(oriented_jpeg_bytes(orientation),
                                      thumb_size=(100, 1000))
                image = opened(result.image)
                turned = orientation >= 5
                self.assertEqual(image.size,
                                 (300, 400) if turned else (400, 300))
                self.assertEqual(corner(image), expected)
                self.assertEqual(opened(result.thumb).size,
                                 (100, 133) if turned else (100, 75))

    def test_the_minimum_applies_to_the_longer_side(self):
        for size in ((640, 100), (100, 640)):
            self.prepare(jpeg_bytes(size), min_long_side=640)
        for size in ((639, 600), (600, 639)):
            with self.subTest(size=size):
                with self.assertRaisesRegex(ImageRejected, 'at least 640'):
                    self.prepare(jpeg_bytes(size), min_long_side=640)

    def test_too_many_pixels_are_refused_before_decoding(self):
        data = jpeg_bytes((400, 300))
        self.prepare(data, max_pixels={'JPEG': 400 * 300})

        with mock.patch('PIL.ImageFile.ImageFile.load') as load:
            with self.assertRaisesRegex(ImageRejected, '400 x 300'):
                self.prepare(data, max_pixels={'JPEG': 400 * 300 - 1})

        load.assert_not_called()

    def test_the_pixel_limit_is_the_formats_own(self):
        limits = {'JPEG': 400 * 300, 'PNG': 400 * 300 - 1}

        self.prepare(jpeg_bytes(), max_pixels=limits)
        with self.assertRaisesRegex(ImageRejected, 'limit for a PNG'):
            self.prepare(png_bytes(), max_pixels=limits)

    def test_a_large_jpeg_is_never_decoded_at_full_size(self):
        decoded = []

        def orient(image):
            image.load()
            decoded.append(image.size)
            return orient_image(image)

        with mock.patch('core.images.process.orient_image', orient):
            for size in ((1600, 1200), (780, 585)):
                data = oriented_jpeg_bytes(size=size)
                result = self.prepare(data, max_size=(300, 400))
                self.assertEqual(max(opened(result.image).size), 400)

        # Half size would leave the second one's 585 short of the 400 it needs.
        self.assertEqual(decoded, [(800, 600), (780, 585)])

    def test_a_format_not_asked_for_is_refused(self):
        with self.assertRaisesRegex(ImageRejected, 'GIF'):
            self.prepare(gif_bytes(), formats={'JPEG', 'PNG'})

    def test_no_thumbnail_unless_asked(self):
        self.assertIsNone(self.prepare(jpeg_bytes()).thumb)

    def test_a_quality_removes_the_metadata_and_keeps_the_color_profile(self):
        profile = ImageCms.ImageCmsProfile(
            ImageCms.createProfile('sRGB')).tobytes()
        exif = Image.Exif()
        exif[0x010F] = 'Camera maker'
        exif.get_ifd(GPS)[1] = 'N'
        for image_format in ('JPEG', 'PNG', 'WEBP'):
            with self.subTest(image_format=image_format):
                data = image_bytes(image_format, exif=exif, icc_profile=profile)
                self.assertTrue(opened(data).getexif().get_ifd(GPS))

                result = self.prepare(data, max_size=(1600, 1600), quality=88,
                                      thumb_size=(100, 100))

                for made in (opened(result.image), opened(result.thumb)):
                    self.assertFalse(made.getexif())
                    self.assertEqual(made.info['icc_profile'], profile)

    def test_without_a_quality_an_image_that_fits_keeps_its_bytes(self):
        data = jpeg_bytes()

        result = self.prepare(data, max_size=(400, 300), thumb_size=(100, 100))

        self.assertEqual(result.image, data)

    def test_the_quality_is_the_one_asked_for(self):
        low, high = (len(self.prepare(jpeg_bytes(), quality=q).image)
                     for q in (40, 88))
        self.assertLess(low, high)
