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
#include <QTimer>
#include <QWidget>

namespace bupt {

// Dedicated spacious 2-card Settings Page embedded directly in MainWindow Page 4
class SettingsPageWidget : public QWidget {
    Q_OBJECT
public:
    explicit SettingsPageWidget(const bupt::AccountConfig& initialConfig,
                                SipEngine* engine = nullptr,
                                QWidget* parent = nullptr);

    bupt::AccountConfig config() const;
    void loadConfig(const bupt::AccountConfig& cfg);
    bool hasLanDraft() const { return lanRole_ != LanRole::None && !p2pModeCheck_->isChecked(); }
    void prepareLan(bool host, const QString& previousServer = {}, int previousPort = 5060);
    void triggerNatProbe();
    void showApplyResult(bool success, const QString& text);
    void focusLocalAddress();

public slots:
    void updateNatProbeResult(const bupt::NatProbeResult& result);

signals:
    void presetEdited();
    void configApplied(const bupt::AccountConfig& cfg);
    void natProbeRequested(const bupt::AccountConfig& draftConfig);

private:
    QFrame* buildAccountCard();
    QFrame* buildNatCard();
    void updateP2pFieldStates();
    void refreshLocalAddresses();
    void loadServerPreset(AccountConfig preset);
    void updateLanHint();
    void resetNatProbe();

    SipEngine* engine_ = nullptr;
    bupt::AccountConfig baseConfig_;
    enum class LanRole { None, Host, Join };
    LanRole lanRole_ = LanRole::None;
    QLabel* lanHint_ = nullptr;

    // Left Card: Account & Media
    QLineEdit* displayNameEdit_ = nullptr;
    QLineEdit* usernameEdit_ = nullptr;
    QComboBox* localAddressCombo_ = nullptr;
    QCheckBox* rememberCheck_ = nullptr;
    QPushButton* showPassBtn_ = nullptr;
    QLineEdit* passwordEdit_ = nullptr;
    QLineEdit* registrarHostEdit_ = nullptr;
    QSpinBox* registrarPortSpin_ = nullptr;
    QSpinBox* localPortSpin_ = nullptr;
    QComboBox* transportCombo_ = nullptr;
    QCheckBox* p2pModeCheck_ = nullptr;
    QCheckBox* enableVideoCheck_ = nullptr;
    QComboBox* audioCodecCombo_ = nullptr;
    QComboBox* videoCodecCombo_ = nullptr;
    QComboBox* videoSourceCombo_ = nullptr;
    QCheckBox* nullAudioCheck_ = nullptr;
    QPushButton* applyBtn_ = nullptr;
    QLabel* savedToastLabel_ = nullptr;
    QTimer* toastTimer_ = nullptr;

    // Right Card: ICE / STUN / TURN / NAT Probe
    QCheckBox* enableIceCheck_ = nullptr;
    QLineEdit* stunServerEdit_ = nullptr;
    QCheckBox* relayOnlyCheck_ = nullptr;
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

// Lightweight dialog wrapper preserved for compatibility if opened standalone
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

private:
    SettingsPageWidget* page_ = nullptr;
};

}  // namespace bupt
