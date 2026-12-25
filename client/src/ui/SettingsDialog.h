#pragma once

#include "../core/SipEngine.h"
#include "../core/SipTypes.h"

#include <QCheckBox>
#include <QComboBox>
#include <QDialog>
#include <QFrame>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QSpinBox>
#include <QTabWidget>

namespace bupt {

class SettingsDialog : public QDialog {
    Q_OBJECT
public:
    explicit SettingsDialog(const bupt::AccountConfig& initialConfig,
                            SipEngine* engine = nullptr,
                            QWidget* parent = nullptr);

    bupt::AccountConfig config() const;
    void loadConfig(const bupt::AccountConfig& cfg);
    void selectTab(int index);
    void triggerNatProbe();

public slots:
    void updateNatProbeResult(const bupt::NatProbeResult& result);

signals:
    void natProbeRequested(const bupt::AccountConfig& currentDraftConfig);

private:
    QWidget* buildAccountTab();
    QWidget* buildNatTab();
    void updateP2pFieldStates();

    SipEngine* engine_ = nullptr;
    bupt::AccountConfig baseConfig_;

    QTabWidget* tabs_ = nullptr;

    // Tab 1: Account & Server
    QLineEdit* displayNameEdit_ = nullptr;
    QLineEdit* usernameEdit_ = nullptr;
    QLineEdit* passwordEdit_ = nullptr;
    QLineEdit* registrarHostEdit_ = nullptr;
    QSpinBox* registrarPortSpin_ = nullptr;
    QSpinBox* localPortSpin_ = nullptr;
    QComboBox* transportCombo_ = nullptr;
    QCheckBox* p2pModeCheck_ = nullptr;
    QCheckBox* enableVideoCheck_ = nullptr;
    QComboBox* videoSourceCombo_ = nullptr;
    QCheckBox* nullAudioCheck_ = nullptr;

    // Tab 2: ICE / STUN / TURN / NAT
    QCheckBox* enableIceCheck_ = nullptr;
    QLineEdit* stunServerEdit_ = nullptr;
    QCheckBox* enableTurnCheck_ = nullptr;
    QLineEdit* turnServerEdit_ = nullptr;
    QLineEdit* turnUserEdit_ = nullptr;
    QLineEdit* turnPassEdit_ = nullptr;
    QCheckBox* enableRportCheck_ = nullptr;
    QCheckBox* contactRewriteCheck_ = nullptr;
    QSpinBox* keepAliveSpin_ = nullptr;

    QPushButton* natProbeBtn_ = nullptr;
    QFrame* natResultCard_ = nullptr;
    QLabel* natTypeBadge_ = nullptr;
    QLabel* natMappedAddrLabel_ = nullptr;
    QLabel* natDetailLabel_ = nullptr;
    QLabel* natRecommendLabel_ = nullptr;
};

}  // namespace bupt
