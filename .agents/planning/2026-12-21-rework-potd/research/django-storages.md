# Research: `django-storages` for the POTD bucket

Checked 2026-12-21 against PyPI, the project's docs and changelog, and the
source of the released wheel (`django_storages-1.14.6-py3-none-any.whl`,
downloaded into a scratch directory and read, not installed).

Sources:
- <https://pypi.org/project/django-storages/>
- <https://django-storages.readthedocs.io/en/latest/backends/amazon-S3.html>
- <https://github.com/jschneier/django-storages/blob/master/CHANGELOG.rst>

## Release status: Django 5.2 isn't officially supported yet

| | |
|---|---|
| Latest release | **1.14.6**, 2025-04-01. `pip index versions` lists nothing newer on 2026-12-21, **about 20 months without a release**. |
| Django classifiers | 3.2, 4.1, 4.2, 5.0, 5.1 |
| Django 5.2 | appears only in the changelog's **unreleased** section ("Add support for Django 5.2") |
| Python 3.12 | supported since 1.14.3 |

**What the code depends on**, read from the wheel: `s3.py` (717 lines),
`utils.py`, `base.py`. Its Django imports are `Storage`, `File`,
`FileProxyMixin`, `validate_file_name`, `deconstructible`, `filepath_to_uri`,
`force_bytes`, `make_naive`, `ImproperlyConfigured`, `SuspiciousOperation`,
`SuspiciousFileOperation` and `ManifestFilesMixin` (that last for the static
variant only). These are all long-stable public APIs with nothing deprecated in
5.2. So the missing 5.2 classifier looks like a packaging gap, not a code
incompatibility. **The deprecation gate would show otherwise on the first
suite run.**

Two `DeprecationWarning`s exist in its `__init__`, both only for options we
wouldn't set (`config`, `use_threads=False`). One `datetime.utcnow()`, which is
deprecated in 3.12, sits on the CloudFront-signed-URL path we wouldn't use.

## How it would be configured

Named storage via Django's `STORAGES` setting, backend
`"storages.backends.s3.S3Storage"`, with lowercase `OPTIONS` keys:

| Option | Value for POTD | Why |
|---|---|---|
| `bucket_name` | the new bucket | |
| `region_name` | the bucket's region | |
| `access_key` / `secret_key` | credentials from the environment | names inside `OPTIONS`; it also falls back to `AWS_S3_ACCESS_KEY_ID`, `AWS_ACCESS_KEY_ID`, … |
| `querystring_auth` | `False` | unsigned public URLs; `url()` then uses an unsigned client and makes no network call |
| `default_acl` | unset (`None`) | objects are made public by a **bucket policy** with Object Ownership "bucket owner enforced" (ACLs disabled). The docs don't cover that combination; leaving the ACL unset is the safe choice. |
| `file_overwrite` | `False` | Django's `get_available_name()` then appends characters on a collision, costing one `HEAD` (`exists()`) per save; negligible at 3–4 a month |
| `object_parameters` | e.g. `{"CacheControl": "max-age=31536000, immutable"}` | a key never changes content (same reasoning as the Apache `/media/` comment) |
| `custom_domain` | unset, unless a CDN or our own hostname is wanted later | |

`ContentType` comes from `mimetypes.guess_type(name)`, then the uploaded file's
`content_type`, then a default (`_get_write_parameters`). Fine for `.jpg`,
`.png`, `.webp`.

`delete()` treats a 404 as success. `exists()` is a `HEAD`; non-404 errors are
raised.

## Dev and tests

Neither the docs nor the changelog says anything about testing. Django itself
provides what's needed: the field takes `storage=` as a **callable**
(supported since Django 3.1, and migrations record the callable, not the
backend), e.g. `lambda: storages["potd"]`. Then:

- **production** settings: `"potd"` → `S3Storage`
- **dev** settings: `"potd"` → `FileSystemStorage` under `MEDIA_ROOT`, or S3 if
  `.env` provides a dev bucket
- **test** settings: `"potd"` → `InMemoryStorage` (Django 4.2+), so no boto3
  mocks and no disk files

## The alternative: our own `Storage` subclass

Q1's reasons for `django-storages` were all **Django `Storage` API** benefits:
`ImageField` semantics, the admin widget, same-key migration, storage chosen in
settings. They don't need `django-storages` specifically. A `Storage` subclass
in `core/` over the existing `core.s3.S3Bucket` needs about five methods:

| Method | Backed by |
|---|---|
| `_save(name, content)` | `S3Bucket.upload_from_file` (exists) |
| `_open(name)` | a `get_object` (new; needed so `generate_thumb()` and the admin's "regenerate thumbs" can read the photo back) |
| `delete(name)` | `delete_object` (or the existing batch delete) |
| `exists(name)` | `head_object` (new) |
| `url(name)` | `core.s3.bucket_url_prefix()` + key (exists) |

That's an estimated 60–100 lines plus tests, no new dependency, and the same
`STORAGES` wiring. The trade-off is owning that code against depending on a
package whose last release predates the Django version we run.

| | `django-storages` 1.14.6 | Own `Storage` over `core.s3` |
|---|---|---|
| New dependency | yes, and pinned to a release without official 5.2 support | no |
| Code to own | settings only | ~60–100 lines + tests |
| Edge cases handled | many (multipart, gzip, CloudFront, signed URLs) that we don't need | only ours |
| Consistency | two ways to talk to S3 in the repo | one: `core.s3` |
| Future `user_photos` move to `Storage` | either works | either works |
