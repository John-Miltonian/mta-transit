import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Column {
    id: view
    required property var controller
    required property var strings
    spacing: Style.space(10)
    Flow {
        width: parent.width
        spacing: Style.space(6)
        Button {
            text: strings.t("networkMap")
            focusable: true
            selected: controller.mapExpanded && controller.mapPage === "network"
            onClicked: {
                controller.mapExpanded = true;
                controller.mapPage = "network";
                if (controller.mapExpanded && !controller.networkData.lines.length)
                    controller.loadNetwork();
            }
        }
        Button {
            text: strings.t("journeyMap")
            focusable: true
            selected: controller.mapExpanded && controller.mapPage === "journey"
            enabled: !!controller.journey
            onClicked: {
                controller.mapExpanded = true;
                controller.mapPage = "journey";
            }
        }
        Button {
            text: strings.t("expandMap")
            focusable: true
            onClicked: {
                if (controller.mapPage === "network" && !controller.networkData.lines.length)
                    controller.loadNetwork();
                controller.openLargeMap();
            }
        }
    }

    Column {
        width: parent.width
        spacing: Style.space(6)
        visible: controller.mapExpanded
        Flow {
            width: parent.width
            spacing: Style.space(5)
            visible: controller.mapPage === "network"
            Repeater {
                model: ["subway", "bus", "rail"]
                Button {
                    required property string modelData
                    text: strings.t(modelData)
                    selected: controller.networkMode === modelData
                    focusable: true
                    enabled: !controller.networkLoading
                    onClicked: {
                        controller.networkMode = modelData;
                        controller.mapRoute = "";
                        controller.loadNetwork();
                    }
                }
            }
        }
        SearchableDropdown {
            width: parent.width
            visible: controller.mapPage === "network"
            showLabel: false
            options: controller.mapOptions
            value: controller.mapRoute
            placeholderText: strings.t("allRoutes")
            onChanged: function (value) {
                controller.mapRoute = value;
            }
        }
        PlainText {
            width: parent.width
            visible: controller.networkLoading
            text: strings.t("loadingMap")
        }
        TransitMap {
            renderEnabled: controller.popupOpen && controller.activePage === "maps"
            width: parent.width
            height: Style.space(360)
            lines: controller.mapPage === "network" ? controller.networkData.lines || [] : controller.journey ? controller.journey.legs : []
            stations: controller.mapPage === "network" ? controller.networkData.stations || [] : []
            routeFilter: controller.mapPage === "network" ? controller.mapRoute : ""
            vehicles: controller.mapPage === "journey" ? controller.mapVehicles() : []
            colorFor: controller.routeColor
        }
        PlainText {
            width: parent.width
            text: strings.t("mapHelp")
            font.pixelSize: Style.font.caption
        }
        PlainText {
            width: parent.width
            visible: !!controller.journey && controller.mapPage === "journey" && controller.journey.legs.some(function (l) {
                return l.mode !== "walk" && !l.actualGeometry;
            })
            text: strings.t("missingGeometry")
            color: Commons.Color.accent
        }
    }
}
