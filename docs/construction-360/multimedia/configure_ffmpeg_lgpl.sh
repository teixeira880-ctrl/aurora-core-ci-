#!/usr/bin/env sh
# PROPOSED FFmpeg build for commercial redistribution under LGPL-2.1-or-later (Phase IV §11). NOT BUILT OR RUN in this phase.
# Principles: no --enable-gpl, no --enable-nonfree, no --enable-version3 (keeps LGPL-2.1+), dynamic linking (shared libs) so
# users can replace the FFmpeg libraries, as the LGPL requires; only royalty-free codecs enabled by default.
#   video: VP9 (libvpx, BSD-3-Clause) and AV1 (libsvtav1, BSD-3-Clause-Clear + AOM patent licence; libdav1d BSD-2 for decode)
#   audio: Opus (libopus, BSD-3-Clause); native FLAC/PCM
#   containers: WebM/Matroska, MP4 (container only), Ogg
# H.264/AAC are deliberately absent: they need a patent decision (see FFMPEG_LGPL.md) before any build enables them.
# Run from an FFmpeg source tree whose version and checksum are recorded in the release notes.
./configure \
  --prefix="${PREFIX:-/opt/aurora/ffmpeg}" \
  --enable-shared --disable-static \
  --disable-gpl --disable-nonfree --disable-version3 \
  --disable-autodetect --disable-doc --disable-network --disable-debug \
  --disable-everything \
  --enable-libvpx --enable-libsvtav1 --enable-libdav1d --enable-libopus \
  --enable-encoder=libvpx_vp9,libsvtav1,libopus,flac,pcm_s16le,png,mjpeg \
  --enable-decoder=vp9,libdav1d,opus,flac,pcm_s16le,png,mjpeg,rawvideo \
  --enable-muxer=webm,matroska,mp4,ogg,image2 \
  --enable-demuxer=matroska,mov,ogg,image2,concat,wav \
  --enable-protocol=file,pipe \
  --enable-filter=scale,format,fps,pad,crop,overlay,concat,aresample,null,anull,setpts,asetpts,trim,atrim \
  --enable-parser=vp9,av1,opus,png,mjpeg \
  --enable-bsf=vp9_superframe,av1_frame_split
