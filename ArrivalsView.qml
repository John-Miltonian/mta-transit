import QtQuick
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
        visible: !controller.pins.length && !controller.origin
        text: strings.t("arrivalsEmpty")
        opacity: .7
    }
    PlainText {
        visible: controller.pins.length > 0
        text: strings.t("pinned")
        font.bold: true
        font.pixelSize: Style.font.caption
        font.letterSpacing: 1
    }

    Flow {
        width: parent.width
        spacing: Style.space(5)
        Repeater {
            model: controller.pins
            Button {
                required property var modelData
                text: "★ " + modelData.label + " · " + modelData.from
                selected: controller.watchedPin && controller.watchedPin.id === modelData.id
                focusable: true
                bordered: true
                onClicked: controller.watchService(modelData)
            }
        }
    }

    Column {
        width: parent.width
        spacing: Style.space(4)
        visible: controller.watchedPin !== null
        PlainText {
            width: parent.width
            text: controller.watchedPin ? strings.t("ride").arg(controller.watchedPin.mode).arg(controller.watchedPin.label).arg(controller.watchedPin.headsign || controller.watchedPin.to) : ""
        }
        PlainText {
            width: parent.width
            visible: !controller.watchedLive || controller.watchedLive.status !== "live" || controller.clockNow - controller.watchedLive.timestamp > 180
            text: !controller.watchedLive ? strings.t("loading") : controller.clockNow - controller.watchedLive.timestamp > 180 ? strings.t("stale") : strings.t(controller.watchedLive.status)
        }
        Repeater {
            model: controller.watchedLive && controller.watchedLive.status === "live" && controller.clockNow - controller.watchedLive.timestamp <= 180 ? controller.watchedLive.arrivals || [] : []
            Row {
                required property var modelData
                width: parent.width
                spacing: Style.space(10)
                RouteBadge {
                    id: arrivalBadge
                    label: !controller.watchedPin ? "" : controller.watchedPin.mode === "LIRR" ? "LI" : controller.watchedPin.mode === "Metro-North" ? "MN" : controller.watchedPin.label
                    routeColor: controller.watchedPin ? controller.routeColor(controller.watchedPin) : Commons.Color.accent
                    badgeSize: Style.space(26)
                    round: controller.watchedPin && controller.watchedPin.mode === "Subway"
                }
                PlainText {
                    width: parent.width - arrivalBadge.width - arrivalTime.width - parent.spacing * 2
                    anchors.verticalCenter: parent.verticalCenter
                    text: parent.modelData.destination || (controller.watchedPin ? controller.watchedPin.headsign : "")
                }
                PlainText {
                    id: arrivalTime
                    anchors.verticalCenter: parent.verticalCenter
                    font.bold: true
                    text: parent.modelData.cancelled ? strings.t("cancelled") : controller.arrivalText(parent.modelData.time)
                }
            }
        }
        PlainText {
            width: parent.width
            visible: !!controller.watchedLive && controller.watchedLive.status === "live" && !controller.watchedLive.arrivals.length
            text: strings.t("noArrivals")
        }
        Row {
            spacing: Style.space(6)
            Button {
                text: strings.t("refresh")
                focusable: true
                enabled: !controller.watchLoading
                onClicked: controller.refreshWatch()
            }
            Button {
                text: strings.t("unpin")
                focusable: true
                onClicked: {
                    controller.updatePins("remove", null, controller.watchedPin.id);
                    controller.watchedPin = null;
                    controller.watchedLive = null;
                }
            }
        }
    }

    Column {
        width: parent.width
        spacing: Style.space(5)
        visible: !!controller.origin
        Button {
            text: strings.t("servicesAt").arg(controller.origin ? controller.origin.name : "")
            selected: controller.servicesExpanded
            focusable: true
            onClicked: {
                controller.servicesExpanded = !controller.servicesExpanded;
                if (controller.servicesExpanded && !controller.originServices.length)
                    controller.loadServices();
            }
        }
        PlainText {
            width: parent.width
            visible: controller.servicesLoading
            text: strings.t("loadingServices")
            font.pixelSize: Style.font.caption
            opacity: .7
        }
        Repeater {
            model: controller.servicesExpanded ? controller.originServices : []
            Row {
                required property var modelData
                width: parent.width
                spacing: Style.space(6)
                RouteBadge {
                    id: serviceBadge
                    label: parent.modelData.mode === "LIRR" ? "LI" : parent.modelData.mode === "Metro-North" ? "MN" : parent.modelData.label
                    routeColor: controller.routeColor(parent.modelData)
                    badgeSize: Style.space(26)
                    round: parent.modelData.mode === "Subway"
                }
                Button {
                    width: parent.width - serviceBadge.width - favoriteButton.width - parent.spacing * 2
                    text: (parent.modelData.mode === "LIRR" || parent.modelData.mode === "Metro-North" ? parent.modelData.label + " · " : "") + (parent.modelData.headsign || parent.modelData.label)
                    leftAlign: true
                    focusable: true
                    onClicked: controller.watchService(parent.modelData)
                }
                Button {
                    id: favoriteButton
                    text: controller.isPinned(parent.modelData) ? "★" : "☆"
                    focusable: true
                    enabled: !controller.pinsLoading
                    onClicked: {
                        var l = parent.modelData;
                        controller.updatePins(controller.isPinned(l) ? "remove" : "add", l, l.feed + ":" + l.route + ":" + l.fromId);
                    }
                }
            }
        }
    }
}
