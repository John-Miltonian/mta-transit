import QtQuick
import QtQuick.Controls as QQC
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Column {
    id: view
    required property var controller
    required property var strings
    spacing: Style.space(10)
    PlainText {
        width: parent.width
        text: strings.t("setupIntro")
        opacity: .7
    }
    PlainText {
        width: parent.width
        visible: !controller.realtimeReady
        text: strings.t("runtimeMissing")
        color: Commons.Color.accent
    }
    PlainText {
        width: parent.width
        visible: controller.updating
        text: strings.t("setup." + controller.setupStage).arg(Commons.I18n.formatNumber(controller.setupCompleted))
        font.pixelSize: Style.font.caption
    }
    QQC.ProgressBar {
        width: parent.width
        visible: controller.updating
        from: 0
        to: 9
        value: controller.setupCompleted
    }
    Column {
        width: parent.width
        spacing: Style.space(6)
        visible: true
        Toggle {
            width: parent.width
            label: strings.t("auto")
            description: strings.t("autoHelp")
            checked: controller.autoRefresh
            foreground: Commons.Color.popups.text
            onClicked: controller.autoRefresh = !controller.autoRefresh
        }
        Toggle {
            width: parent.width
            label: strings.t("barTimes")
            description: strings.t("barTimesHelp")
            checked: controller.showBarTimes
            foreground: Commons.Color.popups.text
            onClicked: {
                controller.showBarTimes = !controller.showBarTimes;
                controller.saveBarPreferences();
                if (controller.showBarTimes)
                    controller.refreshBar();
            }
        }
        PlainText {
            width: parent.width
            text: strings.t(controller.keyReady ? "keyReady" : "keyMissing")
        }
        TextField {
            id: keyInput
            width: parent.width
            password: true
            maximumLength: 160
            placeholderText: strings.t("keyHint")
        }
        Button {
            text: strings.t("saveKey")
            focusable: true
            enabled: keyInput.text.length > 0 && !controller.configSaving
            onClicked: {
                controller.saveKey(keyInput.text);
                keyInput.text = "";
            }
        }
        PlainText {
            width: parent.width
            text: strings.t("dataHelp")
            font.pixelSize: Style.font.caption
        }
        Button {
            text: strings.t("update")
            focusable: true
            enabled: !controller.busy && !controller.liveLoading
            onClicked: controller.updateSchedules()
        }
    }

    Flow {
        width: parent.width
        spacing: Style.space(8)
        Button {
            text: strings.t("alerts")
            focusable: true
            onClicked: Qt.openUrlExternally("https://www.mta.info/alerts")
        }
        Button {
            text: strings.t("source")
            focusable: true
            onClicked: Qt.openUrlExternally("https://www.mta.info/developers")
        }
    }
}
