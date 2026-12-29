#pragma once

#include <QSyntaxHighlighter>
#include <QRegularExpression>
#include <QTextCharFormat>

namespace bupt {
class SipSdpSyntaxHighlighter : public QSyntaxHighlighter {
public:
    explicit SipSdpSyntaxHighlighter(QTextDocument* parent) : QSyntaxHighlighter(parent) {
        updatePalette(false);
    }

    void updatePalette(bool dark) {
        startLineFmt_.setForeground(dark ? QColor(96, 165, 250) : QColor(27, 75, 156));
        startLineFmt_.setFontWeight(QFont::Bold);

        statusOkFmt_.setForeground(dark ? QColor(52, 211, 153) : QColor(5, 150, 105));
        statusOkFmt_.setFontWeight(QFont::Bold);

        statusWarnFmt_.setForeground(dark ? QColor(251, 191, 36) : QColor(180, 83, 9));
        statusWarnFmt_.setFontWeight(QFont::Bold);

        headerNameFmt_.setForeground(dark ? QColor(147, 197, 253) : QColor(30, 64, 175));
        headerNameFmt_.setFontWeight(QFont::Bold);

        uriFmt_.setForeground(dark ? QColor(45, 212, 191) : QColor(15, 118, 110));

        sdpKeyFmt_.setForeground(dark ? QColor(192, 132, 252) : QColor(109, 40, 217));
        sdpKeyFmt_.setFontWeight(QFont::Bold);

        sdpMediaFmt_.setForeground(dark ? QColor(52, 211, 153) : QColor(4, 120, 87));
        sdpMediaFmt_.setFontWeight(QFont::Bold);

        sdpIceFmt_.setForeground(dark ? QColor(251, 191, 36) : QColor(180, 83, 9));

        rehighlight();
    }

protected:
    void highlightBlock(const QString& text) override {
        if (text.isEmpty()) {
            return;
        }
        if (text.startsWith(QStringLiteral("SIP/2.0 "))) {
            const bool is4xxPlus = text.size() > 8 && (text[8] == QLatin1Char('4') ||
                                                      text[8] == QLatin1Char('5') ||
                                                      text[8] == QLatin1Char('6'));
            const bool is2xx = text.size() > 8 && text[8] == QLatin1Char('2');
            setFormat(0, text.size(), is4xxPlus ? statusWarnFmt_ : (is2xx ? statusOkFmt_ : startLineFmt_));
            return;
        }

        static const QRegularExpression kReqLineRe(
            QStringLiteral("^(INVITE|REGISTER|ACK|BYE|CANCEL|OPTIONS|MESSAGE|INFO|UPDATE|REFER|SUBSCRIBE|NOTIFY|PRACK)\\s+.*SIP/2\\.0$"));
        if (kReqLineRe.match(text).hasMatch()) {
            setFormat(0, text.size(), startLineFmt_);
            return;
        }

        static const QRegularExpression kSdpLineRe(QStringLiteral("^([a-z])=(.*)$"));
        if (kSdpLineRe.match(text).hasMatch()) {
            setFormat(0, 2, sdpKeyFmt_);
            if (text.startsWith(QStringLiteral("m=")) || text.startsWith(QStringLiteral("c="))) {
                setFormat(2, text.size() - 2, sdpMediaFmt_);
            } else if (text.contains(QStringLiteral("candidate:")) ||
                       text.contains(QStringLiteral("ice-")) ||
                       text.contains(QStringLiteral("sendonly")) ||
                       text.contains(QStringLiteral("inactive")) ||
                       text.contains(QStringLiteral("rtpmap:"))) {
                setFormat(2, text.size() - 2, sdpIceFmt_);
            }
            return;
        }

        const int colon = text.indexOf(QLatin1Char(':'));
        if (colon > 0 && colon < 36) {
            setFormat(0, colon + 1, headerNameFmt_);
        }

        static const QRegularExpression kUriRe(QStringLiteral("sips?:[^\\s>;\"']+"));
        auto it = kUriRe.globalMatch(text);
        while (it.hasNext()) {
            const auto m = it.next();
            setFormat(m.capturedStart(), m.capturedLength(), uriFmt_);
        }
    }

private:
    QTextCharFormat startLineFmt_;
    QTextCharFormat statusOkFmt_;
    QTextCharFormat statusWarnFmt_;
    QTextCharFormat headerNameFmt_;
    QTextCharFormat uriFmt_;
    QTextCharFormat sdpKeyFmt_;
    QTextCharFormat sdpMediaFmt_;
    QTextCharFormat sdpIceFmt_;
};

}  // namespace bupt
