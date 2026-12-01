# Image library

Drop your own photos and app screenshots here (subfolders are fine), commit, and push.
Formats: JPEG, PNG, WebP. HEIC works only if `pillow-heif` is installed, so export iPhone photos as JPEG to be safe.

Then ask Claude to "tag my new slideshow photos". It runs `library.py scan`, looks at each new image, and writes a description and tags into `../library.json`. The skill uses those descriptions to match photos to slide text.

Only add images you own or have the rights to post: your photos, your app's screenshots. Don't add other apps' screenshots or brand imagery.
