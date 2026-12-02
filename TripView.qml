import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Column {
    id: view
    required property var controller
    required property var strings
    spacing: Style.space(10)
    readonly property Item originField: fromInput
    readonly property Item destinationField: toInput
    PlainText {
        visible: controller.savedTrips.length > 0
        text: strings.t("savedTrips")
        font.bold: true
        font.pixelSize: Style.font.caption
        opacity: .7
    }

    Column {
        width: parent.width
        spacing: Style.space(4)
        Repeater {
            model: controller.savedTrips
            Row {
                required property var modelData
                width: parent.width
                spacing: Style.space(4)
                Button {
                    width: parent.width - removeTripButton.width - parent.spacing
                    leftAlign: true
                    text: strings.t("tripEndpoints").arg(parent.modelData.origin.name).arg(parent.modelData.destination.name)
                    selected: controller.selectedTripId === parent.modelData.id
                    focusable: true
                    enabled: !controller.busy && !controller.liveLoading
                    onClicked: controller.loadTrip(parent.modelData)
                }
                Button {
                    id: removeTripButton
                    text: "×"
                    tooltipText: strings.t("removeTrip")
                    focusable: true
                    enabled: !controller.tripsLoading
                    onClicked: controller.removeTrip(parent.modelData.id)
                }
            }
        }
    }

    PlainText {
        text: strings.t("from")
        font.bold: true
        font.pixelSize: Style.font.caption
        font.letterSpacing: 1
    }

    Row {
        width: parent.width
        spacing: Style.space(6)
        TextField {
            id: fromInput
            width: parent.width - fromSearch.width - parent.spacing
            placeholderText: strings.t("searchHint")
            maximumLength: 100
            onActiveFocusChanged: if (activeFocus)
                controller.revealField(fromInput)
            onTextEdited: {
                controller.origin = null;
                controller.selectedTripId = "";
                controller.clearJourney();
                controller.results = [];
                controller.searched = false;
            }
            onAccepted: controller.startSearch("from")
            Keys.onEscapePressed: controller.close()
        }
        Button {
            id: fromSearch
            text: strings.t("search")
            focusable: true
            enabled: !controller.searching && !controller.busy
            onClicked: controller.startSearch("from")
        }
    }

    PlainText {
        text: strings.t("to")
        font.bold: true
        font.pixelSize: Style.font.caption
        font.letterSpacing: 1
    }

    Row {
        width: parent.width
        spacing: Style.space(6)
        TextField {
            id: toInput
            width: parent.width - toSearch.width - parent.spacing
            placeholderText: strings.t("searchHint")
            maximumLength: 100
            onActiveFocusChanged: if (activeFocus)
                controller.revealField(toInput)
            onTextEdited: {
                controller.destination = null;
                controller.selectedTripId = "";
                controller.clearJourney();
                controller.results = [];
                controller.searched = false;
            }
            onAccepted: controller.startSearch("to")
            Keys.onEscapePressed: controller.close()
        }
        Button {
            id: toSearch
            text: strings.t("search")
            focusable: true
            enabled: !controller.searching && !controller.busy
            onClicked: controller.startSearch("to")
        }
    }

    PlainText {
        width: parent.width
        visible: controller.searched || controller.searching
        text: controller.searching ? strings.t("searching") : controller.results.length ? strings.t("choose") : strings.t("none")
        color: Commons.Color.accent
    }

    Column {
        width: parent.width
        spacing: Style.space(2)
        Repeater {
            model: controller.results
            Button {
                required property var modelData
                width: parent.width
                leftAlign: true
                focusable: true
                text: modelData.mode + " · " + modelData.name
                onClicked: controller.choose(modelData)
            }
        }
    }

    Flow {
        width: parent.width
        spacing: Style.space(6)
        Repeater {
            model: ["all", "subway", "bus", "rail"]
            Button {
                required property string modelData
                text: strings.t(modelData)
                selected: controller.modeChoice === modelData
                bordered: true
                focusable: true
                enabled: !controller.busy && !controller.liveLoading
                onClicked: {
                    controller.modeChoice = modelData;
                    controller.clearJourney();
                }
            }
        }
    }

    Flow {
        width: parent.width
        spacing: Style.space(8)
        Button {
            text: controller.planning ? strings.t("planning") : strings.t("plan")
            bordered: true
            focusable: true
            enabled: !!controller.origin && !!controller.destination && !controller.busy && !controller.liveLoading
            onClicked: controller.planTrip()
        }
        Button {
            text: strings.t("swap")
            focusable: true
            enabled: !controller.busy && !controller.liveLoading
            onClicked: {
                var place = controller.origin;
                controller.origin = controller.destination;
                controller.destination = place;
                var name = fromInput.text;
                fromInput.text = toInput.text;
                toInput.text = name;
                controller.clearJourney();
            }
        }
        Button {
            text: controller.liveLoading ? strings.t("loading") : strings.t("refresh")
            focusable: true
            enabled: !!controller.journey && !controller.liveLoading && !controller.busy
            onClicked: controller.refresh()
        }
    }

    PlainText {
        width: parent.width
        visible: !controller.journey && !controller.message
        text: strings.t("intro")
    }

    Flow {
        width: parent.width
        spacing: Style.space(6)
        visible: !!controller.origin && !!controller.destination
        Button {
            text: strings.t(controller.tripIsSaved(false) ? "tripSaved" : "saveTrip")
            focusable: true
            enabled: !controller.tripsLoading && !controller.tripIsSaved(false)
            onClicked: controller.saveTrip(false)
        }
        Button {
            text: strings.t(controller.tripIsSaved(true) ? "reverseSaved" : "saveReverseTrip")
            focusable: true
            enabled: !controller.tripsLoading && !controller.tripIsSaved(true)
            onClicked: controller.saveTrip(true)
        }
    }

    Column {
        width: parent.width
        spacing: Style.space(10)
        visible: controller.journey !== null
        Rectangle {
            width: parent.width
            height: summary.implicitHeight + Style.space(24)
            color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.06)
            Column {
                id: summary
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: Style.space(12)
                spacing: Style.space(8)
                PlainText {
                    text: strings.t("connection")
                    font.pixelSize: Style.font.caption
                    font.letterSpacing: 1.4
                }
                Row {
                    width: parent.width
                    spacing: Style.space(12)
                    PlainText {
                        text: controller.journey ? controller.timeText(controller.journey.departure) : ""
                        font.pixelSize: Style.font.subtitle * 1.4
                        font.bold: true
                    }
                    PlainText {
                        text: "→"
                        font.pixelSize: Style.font.subtitle * 1.4
                        color: Commons.Color.accent
                    }
                    PlainText {
                        text: controller.journey ? controller.timeText(controller.journey.arrival) : ""
                        font.pixelSize: Style.font.subtitle * 1.4
                        font.bold: true
                    }
                }
                PlainText {
                    width: parent.width
                    text: controller.journey ? strings.t("duration").arg(controller.minutes(controller.journey.arrival - controller.journey.departure)) + " · " + strings.tn("transfers", controller.journey.transfers).arg(Commons.I18n.formatNumber(controller.journey.transfers)) : ""
                }
                PlainText {
                    width: parent.width
                    visible: !!controller.journey && controller.journey.departure - controller.clockNow > 60
                    text: controller.journey ? strings.t("departsIn").arg(controller.minutes(controller.journey.departure - controller.clockNow)) : ""
                    font.pixelSize: Style.font.caption
                }
            }
        }
        PlainText {
            width: parent.width
            visible: !!controller.journey && controller.journey.overnightSearch === true
            text: controller.journey ? strings.t("overnightNotice").arg(controller.dateText(controller.journey.departure)).arg(controller.timeText(controller.journey.departure)) : ""
            font.pixelSize: Style.font.caption
            color: Commons.Color.accent
        }
        PlainText {
            width: parent.width
            visible: controller.liveChecked > 0
            text: strings.t("liveAt").arg(controller.timeText(controller.liveChecked))
            font.pixelSize: Style.font.caption
        }
        Repeater {
            model: controller.journey ? controller.journey.legs : []
            Column {
                id: legRow
                required property var modelData
                required property int index
                property var liveInfo: controller.liveData[index] || null
                readonly property bool stale: !!(liveInfo && liveInfo.timestamp && controller.clockNow - liveInfo.timestamp > 180)
                width: parent.width
                spacing: Style.space(5)
                Rectangle {
                    width: parent.width
                    height: Style.space(2)
                    color: controller.routeColor(legRow.modelData)
                }
                Row {
                    width: parent.width
                    spacing: Style.space(10)
                    RouteBadge {
                        id: legBadge
                        label: legRow.modelData.mode === "walk" ? "···" : legRow.modelData.mode === "Subway" || legRow.modelData.mode === "Bus" ? legRow.modelData.label : legRow.modelData.mode === "LIRR" ? "LI" : "MN"
                        round: legRow.modelData.mode === "Subway"
                        routeColor: controller.routeColor(legRow.modelData)
                    }
                    PlainText {
                        width: parent.width - legBadge.width - parent.spacing
                        anchors.verticalCenter: parent.verticalCenter
                        font.bold: true
                        text: legRow.modelData.mode === "walk" ? strings.t("walk").arg(controller.minutes(legRow.modelData.arrival - legRow.modelData.departure)) : strings.t("ride").arg(legRow.modelData.mode).arg(legRow.modelData.label).arg(legRow.modelData.headsign || legRow.modelData.to)
                    }
                }
                PlainText {
                    width: parent.width
                    text: strings.t("stops").arg(legRow.modelData.from).arg(legRow.modelData.to)
                }
                PlainText {
                    width: parent.width
                    text: strings.t("times").arg(controller.timeText(legRow.modelData.departure)).arg(controller.timeText(legRow.modelData.arrival))
                    font.pixelSize: Style.font.caption
                }
                PlainText {
                    width: parent.width
                    visible: legRow.modelData.mode !== "walk"
                    text: !legRow.liveInfo ? strings.t("loading") : legRow.stale ? strings.t("stale") : legRow.liveInfo.status === "live" ? (legRow.liveInfo.arrivals.length ? (legRow.modelData.mode === "Bus" ? strings.t("busNote") : legRow.liveInfo.exactTrip ? strings.t("exact").arg(legRow.liveInfo.arrivals[0].cancelled ? strings.t("cancelled") : controller.arrivalText(legRow.liveInfo.arrivals[0].time)) : strings.t("next").arg(legRow.liveInfo.arrivals.map(function (a) {
                                return a.stopId + " " + controller.arrivalText(a.time);
                            }).join(" · "))) : strings.t("noArrivals")) : strings.t(legRow.liveInfo.status)
                }
                Repeater {
                    model: legRow.liveInfo && !legRow.stale && legRow.modelData.mode === "Bus" ? legRow.liveInfo.arrivals || [] : []
                    Column {
                        required property var modelData
                        width: parent.width
                        spacing: Style.space(3)
                        PlainText {
                            width: parent.width
                            text: strings.t("busArrival").arg(controller.arrivalText(parent.modelData.time)).arg(parent.modelData.destination).arg(parent.modelData.distance || parent.modelData.vehicle)
                        }
                        Button {
                            text: strings.t("vehicleMap")
                            focusable: true
                            visible: parent.modelData.lat !== null && parent.modelData.lat !== undefined
                            onClicked: controller.mapUrl(parent.modelData.lat, parent.modelData.lon)
                        }
                    }
                }
                PlainText {
                    width: parent.width
                    visible: !!legRow.liveInfo && !legRow.stale && !!legRow.liveInfo.location
                    text: legRow.liveInfo && legRow.liveInfo.location ? strings.t("locationStatus").arg(legRow.liveInfo.location.stopName || legRow.liveInfo.location.stopId || "—").arg(strings.t(["incoming", "stopped", "inTransit"][legRow.liveInfo.location.status] || "inTransit")) : ""
                }
                Button {
                    text: strings.t("vehicleMap")
                    focusable: true
                    visible: !!legRow.liveInfo && !legRow.stale && !!legRow.liveInfo.location && legRow.liveInfo.location.lat !== undefined
                    onClicked: controller.mapUrl(legRow.liveInfo.location.lat, legRow.liveInfo.location.lon)
                }
                Button {
                    text: strings.t("map")
                    focusable: true
                    onClicked: controller.mapUrl(legRow.modelData.fromLat, legRow.modelData.fromLon)
                }
                Button {
                    text: strings.t("showInBar")
                    visible: legRow.modelData.mode !== "walk"
                    focusable: true
                    selected: controller.barKey(controller.barService) === controller.barKey(legRow.modelData)
                    onClicked: controller.selectBarService(legRow.modelData, true, true)
                }
                Button {
                    text: controller.isPinned(legRow.modelData) ? strings.t("pinnedRoute") : strings.t("pinRoute")
                    visible: legRow.modelData.mode !== "walk"
                    focusable: true
                    enabled: !controller.pinsLoading && !controller.isPinned(legRow.modelData)
                    onClicked: controller.updatePins("add", legRow.modelData)
                }
            }
        }
        PlainText {
            width: parent.width
            text: strings.t("notes")
            font.pixelSize: Style.font.caption
        }
        PlainText {
            width: parent.width
            text: controller.journey ? strings.t("scheduleAge").arg(controller.dateText(controller.journey.scheduleUpdated)) : ""
            font.pixelSize: Style.font.caption
        }
        PlainText {
            width: parent.width
            visible: !!controller.journey && controller.clockNow - controller.journey.scheduleUpdated > 604800
            text: strings.t("oldSchedules")
            color: Commons.Color.accent
        }
    }
}
