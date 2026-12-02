import QtQuick
import qs.Commons

Rectangle {
    id: root
    property string label: ""
    property color routeColor: "#0039a6"
    property bool round: true
    property real badgeSize: Style.space(36)
    color: routeColor
    radius: round ? height / 2 : Style.space(4)
    implicitHeight: badgeSize
    implicitWidth: Math.max(badgeSize, badgeText.implicitWidth + Style.space(16))
    Text {
        id: badgeText
        anchors.centerIn: parent
        textFormat: Text.PlainText
        text: root.label
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.bold: true
        color: (root.routeColor.r * 0.299 + root.routeColor.g * 0.587 + root.routeColor.b * 0.114) > 0.65 ? "#101010" : "#ffffff"
    }
}
