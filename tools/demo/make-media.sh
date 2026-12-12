#!/usr/bin/env bash
# Converts the newest recording from record.js into the files used by the README.
set -euo pipefail
cd "$(dirname "$0")"
src=$(ls -t video/*.webm | head -1)
out=../../docs
ffmpeg -y -v error -i "$src" -ss 0.6 -c:v libx264 -vf fps=20 -preset veryslow -tune stillimage -crf 30 \
  -pix_fmt yuv420p -an -movflags +faststart "$out/kontor-feature-video.mp4"
ffmpeg -y -v error -i "$src" -ss 0.6 -vf "fps=8,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" \
  "$out/kontor-feature.gif"
ffmpeg -y -v error -ss 9 -i "$out/kontor-feature-video.mp4" -frames:v 1 "$out/video-vorschau.png"
ls -la "$out"/kontor-feature* "$out/video-vorschau.png"
