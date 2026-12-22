# Rough idea: Rework photo of the day

Source: GitHub issue #38, "Rework photo of the day" (labels: enhancement, POTD).

I think these features / changes should be considered:

- Give the user a screen to upload a photo, provide a title & caption.
    - The photo will be resized if too big and rejected if too small
    - The upload creates a pending entry that must be approved by an admin in Django admin
    - When the admin approves, the photo is scheduled to be the next photo of the day (e.g. tomorrow). Consider creating the thumbnail at this point.
    - The admin should be able to reject the upload, which deletes the photo and pending entry
- Consider uploading to a new S3 bucket dedicated to POTD
- Review the current POTD app and models. This was an early app and there may be better ways to store shuffled list of photos now that we are using postgres.
- Existing photos can stay local or consider migrating to S3 depending on how much work that is and how much complexity it is to support both local and S3 photos.
