#pragma once

#include "../core/SipTypes.h"

#include <QLabel>
#include <QVector>
#include <QWidget>

namespace bupt {

class QosPlotCanvas;

class QosChartWidget : public QWidget {
    Q_OBJECT
public:
    explicit QosChartWidget(QWidget* parent = nullptr);

    void pushSnapshot(const bupt::QosSnapshot& snapshot);
    void clear();
    void setDarkTheme(bool dark);

    int sampleCount() const { return history_.size(); }

private:
    void refreshSummary(const bupt::QosSnapshot& s);

    QLabel* rttValueLabel_ = nullptr;
    QLabel* rttSubLabel_ = nullptr;
    QLabel* jitterValueLabel_ = nullptr;
    QLabel* jitterSubLabel_ = nullptr;
    QLabel* lossValueLabel_ = nullptr;
    QLabel* lossSubLabel_ = nullptr;
    QLabel* codecValueLabel_ = nullptr;
    QLabel* iceSubLabel_ = nullptr;

    QosPlotCanvas* canvas_ = nullptr;
    QVector<bupt::QosSnapshot> history_;
    bool darkTheme_ = false;
};

}  // namespace bupt
