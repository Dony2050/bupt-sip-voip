#pragma once

#include "SipCapture.h"

#include <QWidget>

class QPushButton;
class QLabel;
class QListWidget;
class QPlainTextEdit;
class QTimer;
class QStackedWidget;

namespace bupt {

class SipSdpSyntaxHighlighter;

class SipCaptureWidget final : public QWidget {
    Q_OBJECT
public:
    explicit SipCaptureWidget(QWidget* parent = nullptr);
    void setEndpoint(const SipEndpoint& endpoint);
    void setDarkTheme(bool dark);
    void appendSignal(const SipPacketRecord& packet);
    void stop();
    void start();
    void beforeDial(const QString& uri) { capture_.beforeDial(uri); }
    bool selectPacket(int index);
    const SipCapture& capture() const { return capture_; }
    QString explanation() const;

signals:
    void activityChanged(bool active);

private:
    void refresh();
    void refreshStatus();
    void addPacket(int index);
    void showSelected();
    void exportFile();
    void focus(bool enabled);

    SipEndpoint endpoint_;
    SipEndpoint captured_;
    SipCapture capture_;
    QTimer* timer_;
    QLabel *source_, *hint_, *count_, *local_, *remote_, *empty_;
    QPushButton *run_, *save_, *filter_, *sdp_;
    QListWidget* rows_;
    QLabel *title_, *meaning_, *key_, *path_;
    QPlainTextEdit* raw_;
    SipSdpSyntaxHighlighter* syntax_;
    QStackedWidget* pages_;
    int rendered_ = 0;
    QString device_;
    bool manual_ = false;
    bool saved_ = false;
    QString callId_;
};
}  // namespace bupt
