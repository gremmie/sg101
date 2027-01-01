"""Prepares an uploaded image for storage, wherever it is going to be stored."""
from dataclasses import dataclass
from io import BytesIO

from PIL import Image

from .utils import orient_image


EXTENSIONS = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp', 'GIF': '.gif'}


class ImageRejected(ValueError):
    """The image breaks one of the caller's rules; the message is for the
    person who uploaded it."""


@dataclass
class PreparedImage:
    image: bytes
    thumb: bytes | None
    ext: str


def exceeds(size, limit):
    """True if either side of a (width, height) size is over the limit's.

    Not size > limit: tuples compare lexicographically, which would look only
    at the widths unless they were equal.
    """
    width, height = size
    max_width, max_height = limit
    return width > max_width or height > max_height


def prepare_image(fp, *, max_size=None, thumb_size=None, min_long_side=None,
                  max_pixels=None, formats=None, quality=None):
    """Orient, shrink and thumbnail an image, and return a PreparedImage.

    Parameters:
        fp - A binary file object holding the image.
        max_size - If not None, the (width, height) the image must fit within.
        thumb_size - If not None, the (width, height) to fit a thumbnail within.
        min_long_side - If not None, reject an image whose longer side is
                        shorter than this.
        max_pixels - If not None, a dict of the most pixels to accept in each
                     format, by Pillow format name.
        formats - If not None, the Pillow format names to accept.
        quality - If not None, always re-encode the image, at this quality. That
                  drops its metadata, which can include where a photo was
                  taken, but keeps its color profile. If None, an image that
                  needs no other change keeps its bytes, metadata and all.

    Raises ImageRejected if the image breaks one of these rules, and whatever
    Pillow raises, usually an OSError, if it can't be read.
    """
    # This reads only the header, so the checks before the first use of the
    # pixels are what protect us from decoding something enormous.
    image = Image.open(fp)

    # MPO is a JPEG with more pictures after the first, as phones write for
    # depth and HDR. Only the first is wanted, and that is a plain JPEG.
    # Captured here because an image that has been oriented has no format.
    image_format = 'JPEG' if image.format == 'MPO' else image.format

    if formats is not None and image_format not in formats:
        raise ImageRejected("%s images aren't accepted." % image_format)
    width, height = image.size
    limit = (max_pixels or {}).get(image_format)
    if limit is not None and width * height > limit:
        raise ImageRejected(
            'That image is %d x %d pixels. The limit for a %s is %d '
            'megapixels.' % (width, height, image_format, limit // 1_000_000))
    if min_long_side is not None and max(width, height) < min_long_side:
        raise ImageRejected(
            'That image is %d x %d pixels. Its longer side must be at least '
            '%d.' % (width, height, min_long_side))

    options = {}
    if quality is not None:
        options = {'quality': quality,
                   'icc_profile': image.info.get('icc_profile')}

    def encode(img):
        out = BytesIO()
        img.save(out, format=image_format, **options)
        return out.getvalue()

    if max_size is not None:
        # A JPEG can be decoded at a half, a quarter or an eighth of its size.
        # This asks for the smallest that is no smaller than we need, so that a
        # large photo is never in memory whole. It does nothing for the others.
        # The image may be on its side, so the longer limit goes for both.
        image.draft(None, (max(max_size), max(max_size)))
    changed, image = orient_image(image)
    if max_size is not None and exceeds(image.size, max_size):
        image.thumbnail(max_size, Image.Resampling.LANCZOS)
        changed = True

    if changed or quality is not None:
        data = encode(image)
    else:
        fp.seek(0)
        data = fp.read()

    thumb = None
    if thumb_size is not None:
        image.thumbnail(thumb_size, Image.Resampling.LANCZOS)
        thumb = encode(image)

    return PreparedImage(data, thumb, EXTENSIONS.get(
        image_format, '.' + image_format.lower()))
