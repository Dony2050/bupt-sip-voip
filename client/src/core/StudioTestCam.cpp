#include "StudioTestCam.h"

#include <QBuffer>
#include <QByteArray>
#include <QFileInfo>
#include <QImageReader>
#include <QFile>
#include <QImage>
#include <QtGlobal>

#include <pjmedia-videodev/videodev_imp.h>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

namespace bupt {

namespace {

constexpr const char* kStudioCamDriverName = "BUPTStudio";
constexpr const char* kStudioCamDeviceName = "BUPT Studio Cam";
constexpr unsigned kDefaultWidth = 640;
constexpr unsigned kDefaultHeight = 480;
constexpr unsigned kDefaultFps = 24;

// The project converter produces a sequence of standalone JPEG frames.
// Keep the memory ceiling independent of the size reported by a file that
// might still be growing. A bad override must never displace the bundled loop.
std::vector<QByteArray> readStudioClip(const QString& path) {
    constexpr qint64 maxBytes = 64 * 1024 * 1024;
    QFile file(path);
    if (!QFileInfo(file).isFile() || !file.open(QIODevice::ReadOnly) ||
        file.size() < 4 || file.size() > maxBytes) return {};
    const auto raw = file.read(file.size());
    if (raw.size() > maxBytes || raw.size() != file.size()) return {};

    std::vector<QByteArray> frames;
    qsizetype pos = 0;
    while (pos < raw.size()) {
        if (frames.size() >= 12 * kDefaultFps || pos + 2 > raw.size() ||
            raw[pos] != char(0xff) || raw[pos + 1] != char(0xd8))
            return {};
        const qsizetype end = raw.indexOf("\xff\xd9", pos + 2);
        if (end < 0) return {};
        auto jpeg = raw.mid(pos, end + 2 - pos);
        QBuffer buffer(&jpeg);
        buffer.open(QIODevice::ReadOnly);
        QImageReader reader(&buffer, "JPG");
        const auto size = reader.size();
        if (size.isEmpty() || size.width() > 1920 || size.height() > 1080 ||
            (frames.empty() && reader.read().isNull())) return {};
        frames.emplace_back(std::move(jpeg));
        pos = end + 2;
    }
    return frames;
}

const std::vector<QByteArray>& studioMjpegFrames() {
    static const auto frames = []() {
        const QString customPath = qEnvironmentVariable("BUPT_STUDIO_VIDEO");
        if (!customPath.isEmpty()) {
            auto custom = readStudioClip(customPath);
            if (!custom.empty()) return custom;
            qWarning("Invalid BUPT_STUDIO_VIDEO, falling back to bundled Studio Cam.");
        }
        return readStudioClip(QStringLiteral(":/video/studio_loop.mjpg"));
    }();
    return frames;
}

struct Rgb {
    uint8_t r;
    uint8_t g;
    uint8_t b;
};

std::mutex g_studioLabelMutex;
std::string g_studioEndpointLabel = "SIP Endpoint";

std::string currentStudioLabel() {
    std::lock_guard<std::mutex> lock(g_studioLabelMutex);
    return g_studioEndpointLabel;
}

inline uint8_t clampU8(int v) {
    return static_cast<uint8_t>(v < 0 ? 0 : (v > 255 ? 255 : v));
}

inline uint8_t clampRange(int v, int lo, int hi) {
    return static_cast<uint8_t>(v < lo ? lo : (v > hi ? hi : v));
}

// Compact 5x7 bitmap font (each char = 7 rows of 5-bit MSB-left masks)
// Covers ASCII 32 (' ') through 126 ('~') so every URI, codec, timer & counter renders cleanly.
const uint8_t* glyph5x7(char c) {
    static constexpr uint8_t kSpace[7] = {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00};
    struct Entry {
        char ch;
        uint8_t rows[7];
    };
    static constexpr Entry kTable[] = {
        {'!', {0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04}},
        {'#', {0x0A, 0x1F, 0x0A, 0x0A, 0x1F, 0x0A, 0x00}},
        {'%', {0x19, 0x1A, 0x04, 0x04, 0x0B, 0x13, 0x00}},
        {'(', {0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02}},
        {')', {0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08}},
        {'+', {0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00}},
        {',', {0x00, 0x00, 0x00, 0x00, 0x06, 0x04, 0x08}},
        {'-', {0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00}},
        {'.', {0x00, 0x00, 0x00, 0x00, 0x00, 0x06, 0x06}},
        {'/', {0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10}},
        {'0', {0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E}},
        {'1', {0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E}},
        {'2', {0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F}},
        {'3', {0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E}},
        {'4', {0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02}},
        {'5', {0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E}},
        {'6', {0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E}},
        {'7', {0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08}},
        {'8', {0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E}},
        {'9', {0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C}},
        {':', {0x00, 0x06, 0x06, 0x00, 0x06, 0x06, 0x00}},
        {';', {0x00, 0x06, 0x06, 0x00, 0x06, 0x04, 0x08}},
        {'<', {0x02, 0x04, 0x08, 0x10, 0x08, 0x04, 0x02}},
        {'=', {0x00, 0x00, 0x1F, 0x00, 0x1F, 0x00, 0x00}},
        {'>', {0x08, 0x04, 0x02, 0x01, 0x02, 0x04, 0x08}},
        {'@', {0x0E, 0x11, 0x17, 0x15, 0x17, 0x10, 0x0E}},
        {'A', {0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11}},
        {'B', {0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E}},
        {'C', {0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E}},
        {'D', {0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C}},
        {'E', {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F}},
        {'F', {0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10}},
        {'G', {0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F}},
        {'H', {0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11}},
        {'I', {0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E}},
        {'J', {0x07, 0x02, 0x02, 0x02, 0x12, 0x12, 0x0C}},
        {'K', {0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11}},
        {'L', {0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F}},
        {'M', {0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11}},
        {'N', {0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11}},
        {'O', {0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E}},
        {'P', {0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10}},
        {'Q', {0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D}},
        {'R', {0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11}},
        {'S', {0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E}},
        {'T', {0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04}},
        {'U', {0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E}},
        {'V', {0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04}},
        {'W', {0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11}},
        {'X', {0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11}},
        {'Y', {0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04}},
        {'Z', {0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F}},
        {'[', {0x0E, 0x08, 0x08, 0x08, 0x08, 0x08, 0x0E}},
        {']', {0x0E, 0x02, 0x02, 0x02, 0x02, 0x02, 0x0E}},
        {'_', {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1F}},
        {'a', {0x00, 0x00, 0x0E, 0x01, 0x0F, 0x11, 0x0F}},
        {'b', {0x10, 0x10, 0x1E, 0x11, 0x11, 0x11, 0x1E}},
        {'c', {0x00, 0x00, 0x0E, 0x10, 0x10, 0x11, 0x0E}},
        {'d', {0x01, 0x01, 0x0F, 0x11, 0x11, 0x11, 0x0F}},
        {'e', {0x00, 0x00, 0x0E, 0x11, 0x1F, 0x10, 0x0E}},
        {'f', {0x06, 0x08, 0x1E, 0x08, 0x08, 0x08, 0x08}},
        {'g', {0x00, 0x00, 0x0F, 0x11, 0x0F, 0x01, 0x0E}},
        {'h', {0x10, 0x10, 0x16, 0x19, 0x11, 0x11, 0x11}},
        {'i', {0x04, 0x00, 0x0C, 0x04, 0x04, 0x04, 0x0E}},
        {'j', {0x02, 0x00, 0x06, 0x02, 0x02, 0x12, 0x0C}},
        {'k', {0x10, 0x10, 0x12, 0x14, 0x18, 0x14, 0x12}},
        {'l', {0x0C, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E}},
        {'m', {0x00, 0x00, 0x1A, 0x15, 0x15, 0x11, 0x11}},
        {'n', {0x00, 0x00, 0x16, 0x19, 0x11, 0x11, 0x11}},
        {'o', {0x00, 0x00, 0x0E, 0x11, 0x11, 0x11, 0x0E}},
        {'p', {0x00, 0x00, 0x1E, 0x11, 0x1E, 0x10, 0x10}},
        {'q', {0x00, 0x00, 0x0F, 0x11, 0x0F, 0x01, 0x01}},
        {'r', {0x00, 0x00, 0x16, 0x19, 0x10, 0x10, 0x10}},
        {'s', {0x00, 0x00, 0x0F, 0x10, 0x0E, 0x01, 0x1E}},
        {'t', {0x08, 0x08, 0x1E, 0x08, 0x08, 0x09, 0x06}},
        {'u', {0x00, 0x00, 0x11, 0x11, 0x11, 0x13, 0x0D}},
        {'v', {0x00, 0x00, 0x11, 0x11, 0x11, 0x0A, 0x04}},
        {'w', {0x00, 0x00, 0x11, 0x11, 0x15, 0x15, 0x0A}},
        {'x', {0x00, 0x00, 0x11, 0x0A, 0x04, 0x0A, 0x11}},
        {'y', {0x00, 0x00, 0x11, 0x11, 0x0F, 0x01, 0x0E}},
        {'z', {0x00, 0x00, 0x1F, 0x02, 0x04, 0x08, 0x1F}},
        {'|', {0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04}},
    };
    for (const auto& entry : kTable) {
        if (entry.ch == c) {
            return entry.rows;
        }
    }
    return kSpace;
}

class StudioFrameRenderer {
public:
    void configure(int width, int height) {
        if (width == m_w && height == m_h && !m_staticRgb.empty()) {
            return;
        }
        m_w = std::max(64, width & ~1);
        m_h = std::max(64, height & ~1);
        const size_t rgbSize = static_cast<size_t>(m_w) * static_cast<size_t>(m_h) * 3;
        m_staticRgb.assign(rgbSize, 0);
        m_frameRgb.assign(rgbSize, 0);
        buildStaticBackdrop();
    }

    void renderI420(uint8_t* dstBuf,
                    size_t dstSize,
                    uint64_t frameIndex,
                    double elapsedSec,
                    const std::string& endpointLabel) {
        const size_t yBytes = static_cast<size_t>(m_w) * static_cast<size_t>(m_h);
        const size_t uvBytes = static_cast<size_t>(m_w / 2) * static_cast<size_t>(m_h / 2);
        if (!dstBuf || dstSize < yBytes + 2 * uvBytes) {
            return;
        }

        // 0. Fast-path: stream embedded 24fps seamless Motion-JPEG studio video loop
        const auto& clip = studioMjpegFrames();
        if (!clip.empty()) {
            const size_t clipIdx =
                static_cast<size_t>(std::max(0.0, std::floor(elapsedSec * static_cast<double>(kDefaultFps)))) %
                clip.size();
            if (clipIdx != m_lastClipIdx || !m_hasClipFrame) {
                m_hasClipFrame = false;
                QImage decoded;
                if (decoded.loadFromData(reinterpret_cast<const uchar*>(clip[clipIdx].constData()),
                                         static_cast<int>(clip[clipIdx].size()),
                                         "JPG")) {
                    if (decoded.width() != m_w || decoded.height() != m_h) {
                        decoded = decoded.scaled(m_w, m_h, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
                    }
                    if (decoded.format() != QImage::Format_RGB888) {
                        decoded = decoded.convertToFormat(QImage::Format_RGB888);
                    }
                    if (!decoded.isNull()) {
                        const int rowBytes = m_w * 3;
                        for (int y = 0; y < m_h; ++y) {
                            std::memcpy(m_frameRgb.data() + static_cast<size_t>(y) * rowBytes,
                                        decoded.constScanLine(y), static_cast<size_t>(rowBytes));
                        }
                        m_lastClipIdx = clipIdx;
                        m_hasClipFrame = true;
                    }
                }
            }
            if (m_hasClipFrame) {
                convertRgbToI420(dstBuf, dstBuf + yBytes, dstBuf + yBytes + uvBytes);
                return;
            }
        }

        // 1. Procedural fallback: copy precomputed slate-navy gradient + subtle grid + studio frame + calibration strip
        std::memcpy(m_frameRgb.data(), m_staticRgb.data(), m_staticRgb.size());

        const double sx = static_cast<double>(m_w) / 640.0;
        const double sy = static_cast<double>(m_h) / 480.0;
        const int margin = std::max(10, static_cast<int>(std::round(22.0 * std::min(sx, sy))));
        const int scale2 = std::max(1, static_cast<int>(std::round(2.0 * std::min(sx, sy))));
        const int scale3 = std::max(2, static_cast<int>(std::round(3.0 * std::min(sx, sy))));

        // 2. Top-left pulsing live indicator dot + "LIVE  I420  WxH"
        const double pulse = 0.5 + 0.5 * std::sin(elapsedSec * 3.4);
        const int dotCx = margin + static_cast<int>(20 * sx);
        const int dotCy = margin + static_cast<int>(22 * sy);
        const double haloR = (8.5 + 2.5 * pulse) * std::min(sx, sy);
        const double coreR = 5.0 * std::min(sx, sy);
        drawFilledCircle(dotCx, dotCy, haloR, Rgb{16, 185, 129}, 0.16 + 0.14 * pulse);
        drawFilledCircle(dotCx, dotCy, coreR, Rgb{52, 211, 153}, 0.96);

        const int topTextY = dotCy - (7 * scale2) / 2;
        const int liveX = dotCx + static_cast<int>(16 * sx);
        drawText(liveX, topTextY, "LIVE", scale2, Rgb{52, 211, 153}, true);

        char resSpec[48];
        std::snprintf(resSpec, sizeof(resSpec), "I420  %dx%d", m_w, m_h);
        drawText(liveX + measureTextWidth("LIVE  ", scale2), topTextY, resSpec, scale2, Rgb{203, 213, 225}, true);

        // 3. Top-right elapsed time + monotonic frame counter
        const int totalSec = static_cast<int>(elapsedSec);
        const int mins = (totalSec / 60) % 100;
        const int secs = totalSec % 60;
        char telemetry[64];
        std::snprintf(telemetry,
                      sizeof(telemetry),
                      "%02d:%02d   Frame #%04llu",
                      mins,
                      secs,
                      static_cast<unsigned long long>(frameIndex));
        const int telW = measureTextWidth(telemetry, scale2);
        const int telX = std::max(margin + 12, m_w - margin - static_cast<int>(16 * sx) - telW);
        drawText(telX, topTextY, telemetry, scale2, Rgb{147, 197, 253}, true);

        // 4. Center title & endpoint label
        const int titleY = static_cast<int>(108 * sy);
        const std::string title = "BUPT-SipPhone";
        const int titleW = measureTextWidth(title, scale3);
        drawText((m_w - titleW) / 2, titleY, title, scale3, Rgb{248, 250, 252}, true);

        std::string label = endpointLabel.empty() ? std::string("SIP Endpoint") : endpointLabel;
        if (label.size() > 38) {
            label = label.substr(0, 35) + "...";
        }
        const int labelY = titleY + 7 * scale3 + static_cast<int>(18 * sy);
        const int labelW = measureTextWidth(label, scale2);
        drawText((m_w - labelW) / 2, labelY, label, scale2, Rgb{125, 211, 252}, true);

        const std::string sub = "BUPT STUDIO CAM  |  PJSIP 2.18  |  RTP / RTCP";
        const int subScale = std::max(1, static_cast<int>(std::round(1.5 * std::min(sx, sy))));
        const int subY = labelY + 7 * scale2 + static_cast<int>(14 * sy);
        const int subW = measureTextWidth(sub, subScale);
        drawText((m_w - subW) / 2, subY, sub, subScale, Rgb{148, 163, 184}, false);

        // 5. Smooth live-animated dual harmonic waveform across lower-center stage
        const int waveLeft = margin + static_cast<int>(20 * sx);
        const int waveRight = m_w - margin - static_cast<int>(20 * sx);
        const int waveCenterY = static_cast<int>(326 * sy);
        const double waveAmp = 44.0 * sy;
        const double phase = static_cast<double>(frameIndex) * 0.14;

        // Subtle center baseline
        drawHLine(waveLeft, waveRight, waveCenterY, Rgb{71, 102, 145}, 0.45);
        for (int tx = waveLeft; tx <= waveRight; tx += std::max(24, static_cast<int>(64 * sx))) {
            drawVLine(tx, waveCenterY - 4, waveCenterY + 4, Rgb{100, 132, 175}, 0.45);
        }

        const double span = static_cast<double>(std::max(1, waveRight - waveLeft));
        for (int x = waveLeft; x <= waveRight; ++x) {
            const double u = static_cast<double>(x - waveLeft) / span;  // 0..1
            // Smooth raised-cosine taper at left/right edges so waveform breathes cleanly
            const double env = std::sin(u * 3.14159265358979323846);
            const double envelope = env * env;

            const double s1 =
                0.56 * std::sin(u * 13.5 - phase) +
                0.28 * std::sin(u * 27.0 + phase * 1.35) +
                0.16 * std::sin(u * 41.0 - phase * 0.75);
            const double s2 =
                0.50 * std::sin(u * 10.5 + phase * 0.85 + 1.1) +
                0.32 * std::sin(u * 21.5 - phase * 1.15) +
                0.18 * std::sin(u * 35.0 + phase * 0.55);

            const double y1 = static_cast<double>(waveCenterY) - s1 * waveAmp * envelope;
            const double y2 = static_cast<double>(waveCenterY) - s2 * (waveAmp * 0.76) * envelope;

            // Soft area fill under primary & secondary waves
            fillVerticalSpan(x, static_cast<int>(std::round(y1)), waveCenterY, Rgb{56, 189, 248}, 0.13);
            fillVerticalSpan(x, static_cast<int>(std::round(y2)), waveCenterY, Rgb{45, 212, 191}, 0.09);

            // Smooth anti-aliased strokes
            drawSoftVerticalBrush(x, y2, 1.5 * sy, Rgb{45, 212, 191}, 0.78);
            drawSoftVerticalBrush(x, y1, 2.2 * sy, Rgb{56, 189, 248}, 0.96);
        }

        // Subtle moving scan pulse dot riding along the primary waveform
        const double riderU = 0.12 + 0.76 * (0.5 + 0.5 * std::sin(elapsedSec * 0.9));
        const int riderX = waveLeft + static_cast<int>(riderU * span);
        const double rEnv = std::sin(riderU * 3.14159265358979323846);
        const double rS1 =
            0.56 * std::sin(riderU * 13.5 - phase) +
            0.28 * std::sin(riderU * 27.0 + phase * 1.35) +
            0.16 * std::sin(riderU * 41.0 - phase * 0.75);
        const int riderY = static_cast<int>(std::round(waveCenterY - rS1 * waveAmp * rEnv * rEnv));
        drawFilledCircle(riderX, riderY, 7.0 * std::min(sx, sy), Rgb{56, 189, 248}, 0.25);
        drawFilledCircle(riderX, riderY, 3.2 * std::min(sx, sy), Rgb{224, 242, 254}, 0.95);

        // 6. Convert RGB24 -> BT.601 studio-range I420 (2x2 chroma averaging)
        convertRgbToI420(dstBuf, dstBuf + yBytes, dstBuf + yBytes + uvBytes);
    }

private:
    void blendPixel(int x, int y, Rgb color, double alpha) {
        if (x < 0 || x >= m_w || y < 0 || y >= m_h || alpha <= 0.0) {
            return;
        }
        const double a = std::min(1.0, alpha);
        const double inv = 1.0 - a;
        uint8_t* p = m_frameRgb.data() + (static_cast<size_t>(y) * m_w + x) * 3;
        p[0] = clampU8(static_cast<int>(p[0] * inv + color.r * a + 0.5));
        p[1] = clampU8(static_cast<int>(p[1] * inv + color.g * a + 0.5));
        p[2] = clampU8(static_cast<int>(p[2] * inv + color.b * a + 0.5));
    }

    void blendStaticPixel(int x, int y, Rgb color, double alpha) {
        if (x < 0 || x >= m_w || y < 0 || y >= m_h || alpha <= 0.0) {
            return;
        }
        const double a = std::min(1.0, alpha);
        const double inv = 1.0 - a;
        uint8_t* p = m_staticRgb.data() + (static_cast<size_t>(y) * m_w + x) * 3;
        p[0] = clampU8(static_cast<int>(p[0] * inv + color.r * a + 0.5));
        p[1] = clampU8(static_cast<int>(p[1] * inv + color.g * a + 0.5));
        p[2] = clampU8(static_cast<int>(p[2] * inv + color.b * a + 0.5));
    }

    void drawHLine(int x0, int x1, int y, Rgb color, double alpha) {
        const int a = std::max(0, std::min(x0, x1));
        const int b = std::min(m_w - 1, std::max(x0, x1));
        for (int x = a; x <= b; ++x) {
            blendPixel(x, y, color, alpha);
        }
    }

    void drawVLine(int x, int y0, int y1, Rgb color, double alpha) {
        const int a = std::max(0, std::min(y0, y1));
        const int b = std::min(m_h - 1, std::max(y0, y1));
        for (int y = a; y <= b; ++y) {
            blendPixel(x, y, color, alpha);
        }
    }

    void fillVerticalSpan(int x, int yA, int yB, Rgb color, double alpha) {
        const int top = std::max(0, std::min(yA, yB));
        const int bot = std::min(m_h - 1, std::max(yA, yB));
        for (int y = top; y <= bot; ++y) {
            blendPixel(x, y, color, alpha);
        }
    }

    void drawSoftVerticalBrush(int x, double cy, double halfThickness, Rgb color, double maxAlpha) {
        const int yMin = std::max(0, static_cast<int>(std::floor(cy - halfThickness - 1.0)));
        const int yMax = std::min(m_h - 1, static_cast<int>(std::ceil(cy + halfThickness + 1.0)));
        for (int y = yMin; y <= yMax; ++y) {
            const double dist = std::abs(static_cast<double>(y) - cy);
            if (dist <= halfThickness) {
                blendPixel(x, y, color, maxAlpha);
            } else if (dist < halfThickness + 1.0) {
                blendPixel(x, y, color, maxAlpha * (1.0 - (dist - halfThickness)));
            }
        }
    }

    void drawFilledCircle(int cx, int cy, double radius, Rgb color, double alpha) {
        const int rCeil = static_cast<int>(std::ceil(radius + 1.0));
        const int x0 = std::max(0, cx - rCeil);
        const int x1 = std::min(m_w - 1, cx + rCeil);
        const int y0 = std::max(0, cy - rCeil);
        const int y1 = std::min(m_h - 1, cy + rCeil);
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                const double dx = static_cast<double>(x - cx);
                const double dy = static_cast<double>(y - cy);
                const double dist = std::sqrt(dx * dx + dy * dy);
                if (dist <= radius - 0.5) {
                    blendPixel(x, y, color, alpha);
                } else if (dist < radius + 0.5) {
                    blendPixel(x, y, color, alpha * (radius + 0.5 - dist));
                }
            }
        }
    }

    int measureTextWidth(const std::string& text, int scale) const {
        if (text.empty()) {
            return 0;
        }
        return static_cast<int>(text.size()) * 6 * scale - scale;
    }

    void drawText(int x, int y, const std::string& text, int scale, Rgb color, bool shadow) {
        int penX = x;
        for (char c : text) {
            const uint8_t* rows = glyph5x7(c);
            for (int ry = 0; ry < 7; ++ry) {
                const uint8_t mask = rows[ry];
                for (int rx = 0; rx < 5; ++rx) {
                    if ((mask & (1u << (4 - rx))) == 0) {
                        continue;
                    }
                    const int px0 = penX + rx * scale;
                    const int py0 = y + ry * scale;
                    for (int dy = 0; dy < scale; ++dy) {
                        for (int dx = 0; dx < scale; ++dx) {
                            if (shadow) {
                                blendPixel(px0 + dx + 1, py0 + dy + 1, Rgb{9, 15, 28}, 0.55);
                            }
                            blendPixel(px0 + dx, py0 + dy, color, 1.0);
                        }
                    }
                }
            }
            penX += 6 * scale;
        }
    }

    void buildStaticBackdrop() {
        const double sx = static_cast<double>(m_w) / 640.0;
        const double sy = static_cast<double>(m_h) / 480.0;
        const int stripH = std::max(8, static_cast<int>(std::round(12.0 * sy)));
        const int stageH = m_h - stripH;

        // 1. Refined academic slate-navy gradient (#182740 -> #223654) with subtle center studio glow
        for (int y = 0; y < stageH; ++y) {
            const double ty = static_cast<double>(y) / std::max(1, stageH - 1);
            const double baseR = 24.0 + (34.0 - 24.0) * ty;
            const double baseG = 39.0 + (54.0 - 39.0) * ty;
            const double baseB = 64.0 + (84.0 - 64.0) * ty;

            const double ny = (static_cast<double>(y) / std::max(1, stageH) - 0.42) * 1.7;
            for (int x = 0; x < m_w; ++x) {
                const double nx = (static_cast<double>(x) / std::max(1, m_w) - 0.50) * 1.4;
                const double d2 = nx * nx + ny * ny;
                const double glow = std::exp(-d2 * 2.2) * 12.0;

                uint8_t* p = m_staticRgb.data() + (static_cast<size_t>(y) * m_w + x) * 3;
                p[0] = clampU8(static_cast<int>(baseR + glow * 0.55));
                p[1] = clampU8(static_cast<int>(baseG + glow * 0.78));
                p[2] = clampU8(static_cast<int>(baseB + glow * 1.15));
            }
        }

        // 2. Subtle thin technical grid lines (40px pitch, very restrained contrast)
        const int gridStep = std::max(20, static_cast<int>(std::round(40.0 * std::min(sx, sy))));
        for (int x = gridStep; x < m_w; x += gridStep) {
            for (int y = 0; y < stageH; ++y) {
                blendStaticPixel(x, y, Rgb{148, 179, 214}, 0.065);
            }
        }
        for (int y = gridStep; y < stageH; y += gridStep) {
            for (int x = 0; x < m_w; ++x) {
                blendStaticPixel(x, y, Rgb{148, 179, 214}, 0.065);
            }
        }

        // 3. Clean inset studio safe-frame & subtle centerpiece card band
        const int margin = std::max(10, static_cast<int>(std::round(22.0 * std::min(sx, sy))));
        const int x0 = margin;
        const int x1 = m_w - 1 - margin;
        const int y0 = margin;
        const int y1 = stageH - 1 - std::max(10, static_cast<int>(16 * sy));
        for (int x = x0; x <= x1; ++x) {
            blendStaticPixel(x, y0, Rgb{100, 140, 190}, 0.35);
            blendStaticPixel(x, y1, Rgb{100, 140, 190}, 0.35);
        }
        for (int y = y0; y <= y1; ++y) {
            blendStaticPixel(x0, y, Rgb{100, 140, 190}, 0.35);
            blendStaticPixel(x1, y, Rgb{100, 140, 190}, 0.35);
        }

        // Crisp subtle corner brackets
        const int cornerLen = std::max(6, static_cast<int>(12 * std::min(sx, sy)));
        for (int k = 0; k < cornerLen; ++k) {
            blendStaticPixel(x0 + k, y0, Rgb{125, 211, 252}, 0.65);
            blendStaticPixel(x0, y0 + k, Rgb{125, 211, 252}, 0.65);
            blendStaticPixel(x1 - k, y0, Rgb{125, 211, 252}, 0.65);
            blendStaticPixel(x1, y0 + k, Rgb{125, 211, 252}, 0.65);
            blendStaticPixel(x0 + k, y1, Rgb{125, 211, 252}, 0.65);
            blendStaticPixel(x0, y1 - k, Rgb{125, 211, 252}, 0.65);
            blendStaticPixel(x1 - k, y1, Rgb{125, 211, 252}, 0.65);
            blendStaticPixel(x1, y1 - k, Rgb{125, 211, 252}, 0.65);
        }

        // Header divider rule
        const int headerSepY = y0 + static_cast<int>(44 * sy);
        for (int x = x0 + 1; x < x1; ++x) {
            blendStaticPixel(x, headerSepY, Rgb{100, 140, 190}, 0.25);
        }

        // Soft centerpiece frosted panel behind title/endpoint
        const int cardX0 = x0 + static_cast<int>(20 * sx);
        const int cardX1 = x1 - static_cast<int>(20 * sx);
        const int cardY0 = static_cast<int>(90 * sy);
        const int cardY1 = static_cast<int>(222 * sy);
        for (int y = cardY0; y <= cardY1; ++y) {
            for (int x = cardX0; x <= cardX1; ++x) {
                blendStaticPixel(x, y, Rgb{15, 25, 43}, 0.42);
            }
        }
        for (int x = cardX0; x <= cardX1; ++x) {
            blendStaticPixel(x, cardY0, Rgb{100, 148, 204}, 0.32);
            blendStaticPixel(x, cardY1, Rgb{100, 148, 204}, 0.32);
        }
        for (int y = cardY0; y <= cardY1; ++y) {
            blendStaticPixel(cardX0, y, Rgb{100, 148, 204}, 0.32);
            blendStaticPixel(cardX1, y, Rgb{100, 148, 204}, 0.32);
        }

        // 4. Subtle muted studio color calibration strip along the very bottom 12px edge
        static constexpr Rgb kMutedCalibration[8] = {
            {30, 41, 59},     // Deep slate
            {40, 66, 107},    // BUPT navy
            {47, 99, 142},    // Steel blue
            {42, 122, 120},   // Muted teal
            {74, 124, 106},   // Soft sage
            {142, 127, 85},   // Warm sand
            {140, 84, 88},    // Muted terracotta
            {186, 198, 212},  // Cool studio gray
        };
        for (int x = 0; x < m_w; ++x) {
            blendStaticPixel(x, stageH - 1, Rgb{71, 102, 145}, 0.60);
            const int idx = std::min(7, (x * 8) / std::max(1, m_w));
            const Rgb c = kMutedCalibration[idx];
            for (int y = stageH; y < m_h; ++y) {
                uint8_t* p = m_staticRgb.data() + (static_cast<size_t>(y) * m_w + x) * 3;
                p[0] = c.r;
                p[1] = c.g;
                p[2] = c.b;
            }
        }
    }

    void convertRgbToI420(uint8_t* yPlane, uint8_t* uPlane, uint8_t* vPlane) const {
        const int uvW = m_w / 2;
        const uint8_t* rgb = m_frameRgb.data();

        for (int y = 0; y < m_h; ++y) {
            const uint8_t* row = rgb + static_cast<size_t>(y) * m_w * 3;
            uint8_t* yRow = yPlane + static_cast<size_t>(y) * m_w;
            for (int x = 0; x < m_w; ++x) {
                const int r = row[x * 3 + 0];
                const int g = row[x * 3 + 1];
                const int b = row[x * 3 + 2];
                yRow[x] = clampRange(((66 * r + 129 * g + 25 * b + 128) >> 8) + 16, 16, 235);
            }
        }

        for (int y = 0; y < m_h; y += 2) {
            const uint8_t* row0 = rgb + static_cast<size_t>(y) * m_w * 3;
            const uint8_t* row1 = rgb + static_cast<size_t>(y + 1) * m_w * 3;
            uint8_t* uRow = uPlane + static_cast<size_t>(y / 2) * uvW;
            uint8_t* vRow = vPlane + static_cast<size_t>(y / 2) * uvW;
            for (int x = 0; x < m_w; x += 2) {
                const int i0 = x * 3;
                const int i1 = (x + 1) * 3;
                const int r = (row0[i0] + row0[i1] + row1[i0] + row1[i1] + 2) >> 2;
                const int g = (row0[i0 + 1] + row0[i1 + 1] + row1[i0 + 1] + row1[i1 + 1] + 2) >> 2;
                const int b = (row0[i0 + 2] + row0[i1 + 2] + row1[i0 + 2] + row1[i1 + 2] + 2) >> 2;
                const int u = ((-38 * r - 74 * g + 112 * b + 128) >> 8) + 128;
                const int v = ((112 * r - 94 * g - 18 * b + 128) >> 8) + 128;
                uRow[x / 2] = clampRange(u, 16, 240);
                vRow[x / 2] = clampRange(v, 16, 240);
            }
        }
    }

    int m_w = 0;
    int m_h = 0;
    size_t m_lastClipIdx = static_cast<size_t>(-1);
    bool m_hasClipFrame = false;
    std::vector<uint8_t> m_staticRgb;
    std::vector<uint8_t> m_frameRgb;
};

struct StudioCamFactory {
    pjmedia_vid_dev_factory base;
    pj_pool_t* pool;
    pj_pool_factory* pf;
    pjmedia_vid_dev_info devInfo;
};

struct StudioCamStream {
    pjmedia_vid_dev_stream base;
    pjmedia_vid_dev_param param;
    pj_pool_t* pool;
    pj_timestamp ts;
    unsigned tsInc;
    uint64_t frameCount;
    std::chrono::steady_clock::time_point startTime;
    StudioFrameRenderer* renderer;
};

static pj_status_t studioStreamGetParam(pjmedia_vid_dev_stream* s, pjmedia_vid_dev_param* pi) {
    auto* strm = reinterpret_cast<StudioCamStream*>(s);
    if (!strm || !pi) {
        return PJ_EINVAL;
    }
    pj_memcpy(pi, &strm->param, sizeof(*pi));
    return PJ_SUCCESS;
}

static pj_status_t studioStreamGetCap(pjmedia_vid_dev_stream* s, pjmedia_vid_dev_cap cap, void* value) {
    auto* strm = reinterpret_cast<StudioCamStream*>(s);
    if (!strm || !value) {
        return PJ_EINVAL;
    }
    if (cap == PJMEDIA_VID_DEV_CAP_FORMAT) {
        pj_memcpy(value, &strm->param.fmt, sizeof(strm->param.fmt));
        return PJ_SUCCESS;
    }
    return PJMEDIA_EVID_INVCAP;
}

static pj_status_t studioStreamSetCap(pjmedia_vid_dev_stream* s, pjmedia_vid_dev_cap cap, const void* value) {
    auto* strm = reinterpret_cast<StudioCamStream*>(s);
    if (!strm || !value) {
        return PJ_EINVAL;
    }
    if (cap == PJMEDIA_VID_DEV_CAP_FORMAT) {
        const auto* fmt = static_cast<const pjmedia_format*>(value);
        if (fmt->id != PJMEDIA_FORMAT_I420) {
            return PJMEDIA_EVID_BADFORMAT;
        }
        pj_memcpy(&strm->param.fmt, fmt, sizeof(strm->param.fmt));
        const auto* vfd = pjmedia_format_get_video_format_detail(&strm->param.fmt, PJ_TRUE);
        if (vfd && strm->renderer) {
            strm->renderer->configure(static_cast<int>(vfd->size.w), static_cast<int>(vfd->size.h));
            strm->tsInc = PJMEDIA_SPF2(strm->param.clock_rate, &vfd->fps, 1);
        }
        return PJ_SUCCESS;
    }
    return PJMEDIA_EVID_INVCAP;
}

static pj_status_t studioStreamStart(pjmedia_vid_dev_stream* s) {
    auto* strm = reinterpret_cast<StudioCamStream*>(s);
    if (strm) {
        strm->startTime = std::chrono::steady_clock::now();
    }
    return PJ_SUCCESS;
}

static pj_status_t studioStreamGetFrame(pjmedia_vid_dev_stream* s, pjmedia_frame* frame) {
    auto* strm = reinterpret_cast<StudioCamStream*>(s);
    if (!strm || !frame) {
        return PJ_EINVAL;
    }

    frame->type = PJMEDIA_FRAME_TYPE_VIDEO;
    frame->bit_info = 0;
    frame->timestamp = strm->ts;
    strm->ts.u64 += strm->tsInc;
    strm->frameCount += 1;

    if (frame->buf && frame->size > 0 && strm->renderer) {
        const auto now = std::chrono::steady_clock::now();
        const double elapsedSec = std::chrono::duration<double>(now - strm->startTime).count();
        strm->renderer->renderI420(static_cast<uint8_t*>(frame->buf),
                                   static_cast<size_t>(frame->size),
                                   strm->frameCount,
                                   elapsedSec,
                                   currentStudioLabel());
    }
    return PJ_SUCCESS;
}

static pj_status_t studioStreamPutFrame(pjmedia_vid_dev_stream* /*s*/, const pjmedia_frame* /*frame*/) {
    return PJ_EINVALIDOP;
}

static pj_status_t studioStreamStop(pjmedia_vid_dev_stream* /*s*/) {
    return PJ_SUCCESS;
}

static pj_status_t studioStreamDestroy(pjmedia_vid_dev_stream* s) {
    auto* strm = reinterpret_cast<StudioCamStream*>(s);
    if (!strm) {
        return PJ_EINVAL;
    }
    delete strm->renderer;
    strm->renderer = nullptr;
    pj_pool_release(strm->pool);
    return PJ_SUCCESS;
}

static pjmedia_vid_dev_stream_op g_studioStreamOp = {
    &studioStreamGetParam,
    &studioStreamGetCap,
    &studioStreamSetCap,
    &studioStreamStart,
    &studioStreamGetFrame,
    &studioStreamPutFrame,
    &studioStreamStop,
    &studioStreamDestroy
};

static pj_status_t studioFactoryInit(pjmedia_vid_dev_factory* f) {
    auto* sf = reinterpret_cast<StudioCamFactory*>(f);
    pj_bzero(&sf->devInfo, sizeof(sf->devInfo));
    pj_ansi_strxcpy(sf->devInfo.name, kStudioCamDeviceName, sizeof(sf->devInfo.name));
    pj_ansi_strxcpy(sf->devInfo.driver, kStudioCamDriverName, sizeof(sf->devInfo.driver));
    sf->devInfo.dir = PJMEDIA_DIR_CAPTURE;
    sf->devInfo.has_callback = PJ_FALSE;
    sf->devInfo.caps = PJMEDIA_VID_DEV_CAP_FORMAT;
    sf->devInfo.fmt_cnt = 1;
    pjmedia_format_init_video(&sf->devInfo.fmt[0],
                              PJMEDIA_FORMAT_I420,
                              kDefaultWidth,
                              kDefaultHeight,
                              kDefaultFps,
                              1);
    return PJ_SUCCESS;
}

static pj_status_t studioFactoryDestroy(pjmedia_vid_dev_factory* f) {
    auto* sf = reinterpret_cast<StudioCamFactory*>(f);
    if (sf && sf->pool) {
        pj_pool_t* p = sf->pool;
        sf->pool = nullptr;
        pj_pool_release(p);
    }
    return PJ_SUCCESS;
}

static unsigned studioFactoryGetDevCount(pjmedia_vid_dev_factory* /*f*/) {
    return 1;
}

static pj_status_t studioFactoryGetDevInfo(pjmedia_vid_dev_factory* f,
                                           unsigned index,
                                           pjmedia_vid_dev_info* info) {
    auto* sf = reinterpret_cast<StudioCamFactory*>(f);
    if (!sf || !info || index >= 1) {
        return PJMEDIA_EVID_INVDEV;
    }
    pj_memcpy(info, &sf->devInfo, sizeof(*info));
    return PJ_SUCCESS;
}

static pj_status_t studioFactoryDefaultParam(pj_pool_t* /*pool*/,
                                             pjmedia_vid_dev_factory* f,
                                             unsigned index,
                                             pjmedia_vid_dev_param* param) {
    auto* sf = reinterpret_cast<StudioCamFactory*>(f);
    if (!sf || !param || index >= 1) {
        return PJMEDIA_EVID_INVDEV;
    }
    pj_bzero(param, sizeof(*param));
    param->dir = PJMEDIA_DIR_CAPTURE;
    param->cap_id = static_cast<pjmedia_vid_dev_index>(index);
    param->rend_id = PJMEDIA_VID_INVALID_DEV;
    param->clock_rate = 90000;
    param->flags = PJMEDIA_VID_DEV_CAP_FORMAT;
    pj_memcpy(&param->fmt, &sf->devInfo.fmt[0], sizeof(param->fmt));
    return PJ_SUCCESS;
}

static pj_status_t studioFactoryCreateStream(pjmedia_vid_dev_factory* f,
                                             pjmedia_vid_dev_param* param,
                                             const pjmedia_vid_dev_cb* /*cb*/,
                                             void* /*user_data*/,
                                             pjmedia_vid_dev_stream** p_vid_strm) {
    auto* sf = reinterpret_cast<StudioCamFactory*>(f);
    if (!sf || !param || !p_vid_strm || param->dir != PJMEDIA_DIR_CAPTURE) {
        return PJ_EINVAL;
    }
    if (param->fmt.type != PJMEDIA_TYPE_VIDEO ||
        param->fmt.detail_type != PJMEDIA_FORMAT_DETAIL_VIDEO ||
        param->fmt.id != PJMEDIA_FORMAT_I420) {
        return PJMEDIA_EVID_BADFORMAT;
    }

    const auto* vfd = pjmedia_format_get_video_format_detail(&param->fmt, PJ_TRUE);
    if (!vfd || vfd->size.w == 0 || vfd->size.h == 0) {
        return PJMEDIA_EVID_BADFORMAT;
    }

    pj_pool_t* pool = pj_pool_create(sf->pf, "bupt-studio-cam", 512, 512, nullptr);
    if (!pool) {
        return PJ_ENOMEM;
    }

    auto* strm = PJ_POOL_ZALLOC_T(pool, StudioCamStream);
    strm->pool = pool;
    pj_memcpy(&strm->param, param, sizeof(*param));
    strm->ts.u64 = 0;
    strm->tsInc = PJMEDIA_SPF2(param->clock_rate, &vfd->fps, 1);
    strm->frameCount = 0;
    strm->startTime = std::chrono::steady_clock::now();
    strm->renderer = new StudioFrameRenderer();
    strm->renderer->configure(static_cast<int>(vfd->size.w), static_cast<int>(vfd->size.h));
    strm->base.op = &g_studioStreamOp;

    *p_vid_strm = &strm->base;
    return PJ_SUCCESS;
}

static pj_status_t studioFactoryRefresh(pjmedia_vid_dev_factory* /*f*/) {
    return PJ_SUCCESS;
}

static pjmedia_vid_dev_factory_op g_studioFactoryOp = {
    &studioFactoryInit,
    &studioFactoryDestroy,
    &studioFactoryGetDevCount,
    &studioFactoryGetDevInfo,
    &studioFactoryDefaultParam,
    &studioFactoryCreateStream,
    &studioFactoryRefresh
};

static pjmedia_vid_dev_factory* createStudioCamFactory(pj_pool_factory* pf) {
    pj_pool_t* pool = pj_pool_create(pf, "bupt-studio-factory", 512, 512, nullptr);
    if (!pool) {
        return nullptr;
    }
    auto* f = PJ_POOL_ZALLOC_T(pool, StudioCamFactory);
    f->pf = pf;
    f->pool = pool;
    f->base.op = &g_studioFactoryOp;
    return &f->base;
}

std::mutex g_studioRegMutex;
bool g_studioRegistered = false;

pjmedia_vid_dev_index findStudioCamDeviceIndex() {
    const unsigned count = pjsua_vid_dev_count();
    for (unsigned i = 0; i < count; ++i) {
        pjmedia_vid_dev_info info;
        if (pjsua_vid_dev_get_info(static_cast<pjmedia_vid_dev_index>(i), &info) == PJ_SUCCESS) {
            if ((info.dir & PJMEDIA_DIR_CAPTURE) &&
                std::strcmp(info.driver, kStudioCamDriverName) == 0) {
                return static_cast<pjmedia_vid_dev_index>(i);
            }
        }
    }
    return PJMEDIA_VID_INVALID_DEV;
}

}  // namespace

int verifyStudioTestClip() {
    const auto& clip = studioMjpegFrames();
    for (const auto& frame : clip) {
        if (QImage::fromData(frame, "JPG").isNull()) return 0;
    }
    return static_cast<int>(clip.size());
}

pjmedia_vid_dev_index ensureStudioTestCamRegistered() {
    std::lock_guard<std::mutex> lock(g_studioRegMutex);
    const pjmedia_vid_dev_index existing = findStudioCamDeviceIndex();
    if (existing != PJMEDIA_VID_INVALID_DEV) {
        g_studioRegistered = true;
        return existing;
    }

    const pj_status_t status = pjmedia_vid_register_factory(&createStudioCamFactory, nullptr);
    if (status != PJ_SUCCESS) {
        return PJMEDIA_VID_INVALID_DEV;
    }
    g_studioRegistered = true;
    return findStudioCamDeviceIndex();
}

void unregisterStudioTestCam() {
    std::lock_guard<std::mutex> lock(g_studioRegMutex);
    if (!g_studioRegistered) {
        return;
    }
    pjmedia_vid_unregister_factory(&createStudioCamFactory, nullptr);
    g_studioRegistered = false;
}

void setStudioTestCamLabel(const QString& endpointLabel) {
    QByteArray ascii = endpointLabel.trimmed().toLatin1();
    std::string clean;
    clean.reserve(static_cast<size_t>(ascii.size()));
    for (char ch : ascii) {
        if (ch >= 32 && ch <= 126) {
            clean.push_back(ch);
        }
    }
    if (clean.empty()) {
        clean = "SIP Endpoint";
    }
    std::lock_guard<std::mutex> lock(g_studioLabelMutex);
    g_studioEndpointLabel = std::move(clean);
}

}  // namespace bupt
