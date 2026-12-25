/*
 * BUPT-SipPhone PJSIP 2.18 site configuration
 * Cross-platform video & audio VoIP configuration (macOS ARM64 / Windows x64)
 */
#ifndef __PJ_CONFIG_SITE_H__
#define __PJ_CONFIG_SITE_H__

/* Enable video subsystem */
#define PJMEDIA_HAS_VIDEO                   1
#define PJMEDIA_HAS_LIBYUV                  1

/* Video rendering and virtual test capture devices */
#define PJMEDIA_VIDEO_DEV_HAS_SDL           1
#define PJMEDIA_VIDEO_DEV_HAS_CBAR_SRC      1
#define PJMEDIA_VIDEO_DEV_HAS_NULL          1

/* Video codecs: OpenH264 (H.264) + libvpx (VP8) + FFmpeg (macOS swscale/avformat/avdevice) */
#ifndef PJMEDIA_HAS_OPENH264_CODEC
#   define PJMEDIA_HAS_OPENH264_CODEC       1
#endif
#ifndef PJMEDIA_HAS_VPX_CODEC
#   define PJMEDIA_HAS_VPX_CODEC            1
#endif
#ifndef PJMEDIA_HAS_VPX_CODEC_VP8
#   define PJMEDIA_HAS_VPX_CODEC_VP8        1
#endif
#ifndef PJMEDIA_HAS_FFMPEG
#   if defined(__APPLE__)
#       define PJMEDIA_HAS_FFMPEG           1
#   else
#       define PJMEDIA_HAS_FFMPEG           0
#   endif
#endif
/*
 * Compatibility note (FFmpeg 9.0.2 / libavcodec 63.x):
 * FFmpeg 9 removed AVCodec::pix_fmts and AVCodec::supported_framerates
 * (superseded by avcodec_get_supported_config()), which breaks PJSIP 2.18's
 * legacy ffmpeg_vid_codecs.c wrapper (H.263p). Keep PJMEDIA_HAS_FFMPEG=1 for
 * libswscale/libavformat/libavutil/libavdevice while disabling the legacy
 * FFmpeg video codec wrapper in favor of OpenH264, VideoToolbox, and libvpx.
 */
#ifndef PJMEDIA_HAS_FFMPEG_VID_CODEC
#   define PJMEDIA_HAS_FFMPEG_VID_CODEC     0
#endif

/* Platform-specific camera capture and hardware codec backends */
#if defined(_WIN32)
#   define PJMEDIA_VIDEO_DEV_HAS_DSHOW      1
#elif defined(__APPLE__)
#   define PJMEDIA_VIDEO_DEV_HAS_DARWIN     1
#   define PJMEDIA_HAS_VID_TOOLBOX_CODEC    1
#endif

/* Generous SIP packet limit for rich SDP with ICE candidates + audio/video codecs */
#define PJSIP_MAX_PKT_LEN                   6000

#endif /* __PJ_CONFIG_SITE_H__ */
