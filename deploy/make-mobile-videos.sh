#!/bin/sh
# Makes light versions of the homepage films for phones and slow connections
# (960 px wide, no sound: about a quarter of the size). The site uses them automatically once they exist.
# Needs ffmpeg:  sudo apt install ffmpeg      Run from the project folder:  sh deploy/make-mobile-videos.sh
set -eu
cd "$(dirname "$0")/../public/assets/video"
mkdir -p sm
for f in *.mp4; do
  echo "Encoding $f"
  ffmpeg -hide_banner -loglevel error -y -i "$f" -vf "scale=960:-2:flags=lanczos,fps=24" \
    -c:v libx264 -preset slow -crf 29 -profile:v main -pix_fmt yuv420p -an -movflags +faststart "sm/$f"
done
du -sh . sm
