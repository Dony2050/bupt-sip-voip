#pragma once

#include <QString>

#include <pjsua-lib/pjsua.h>

namespace bupt {

/**
 * Registers the built-in cross-platform "BUPT Studio Cam" virtual video capture
 * device (PJMEDIA_FORMAT_I420, 640x480 @ 15-30 fps, zero external dependencies).
 *
 * Returns the assigned pjmedia_vid_dev_index, or PJMEDIA_VID_INVALID_DEV on failure.
 */
pjmedia_vid_dev_index ensureStudioTestCamRegistered();

/**
 * Unregisters the "BUPT Studio Cam" factory (safe to call during shutdown).
 */
void unregisterStudioTestCam();

// For --self-test, decode the entire selected loop. Zero indicates a
// missing plugin, invalid resource or a broken frame.
int verifyStudioTestClip();

/**
 * Updates the endpoint label on the procedural fallback slate
 * (e.g., "SIP Endpoint 3001@127.0.0.1" or "P2P Endpoint 3001:5081").
 */
void setStudioTestCamLabel(const QString& endpointLabel);

}  // namespace bupt
