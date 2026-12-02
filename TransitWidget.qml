import QtQuick
import QtQuick.Controls as QQC
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
    id: root
    moduleName: "johnmiltonian.mta-transit"
    implicitWidth: button.implicitWidth
    implicitHeight: button.implicitHeight
    property bool popupOpen: false
    readonly property bool opened: popupOpen
    property var origin: null
    property var destination: null
    property string modeChoice: "all"
    property string searchTarget: "from"
    property var results: []
    property bool searched: false
    property var journey: null
    property var liveData: []
    property int liveChecked: 0
    property string message: ""
    property string activePage: "trips"
    property bool dataReady: true
    property bool realtimeReady: true
    property string setupStage: "download"
    property int setupCompleted: 0
    property bool keyReady: false
    property bool autoRefresh: false
    property int clockNow: Date.now() / 1000
    property var pins: []
    property var savedTrips: []
    property string selectedTripId: ""
    function tripIsSaved(reverse) {
        if (!origin || !destination)
            return false;
        var from = reverse ? destination.id : origin.id, to = reverse ? origin.id : destination.id;
        return savedTrips.some(function (t) {
            return t.origin.id === from && t.destination.id === to;
        });
    }
    function saveTrip(reverse) {
        if (!origin || !destination || tripsProcess.running)
            return;
        tripsProcess.payload = JSON.stringify({
            operation: "add",
            origin: reverse ? destination.id : origin.id,
            destination: reverse ? origin.id : destination.id,
            mode: modeChoice
        });
        tripsProcess.stdinEnabled = true;
        tripsProcess.running = true;
    }
    function removeTrip(id) {
        if (tripsProcess.running)
            return;
        tripsProcess.payload = JSON.stringify({
            operation: "remove",
            id: id
        });
        tripsProcess.stdinEnabled = true;
        tripsProcess.running = true;
        if (selectedTripId === id)
            selectedTripId = "";
    }
    function loadTrip(trip) {
        if (busy || liveProcess.running)
            return;
        origin = trip.origin;
        destination = trip.destination;
        modeChoice = trip.mode;
        tripView.originField.text = origin.name;
        tripView.destinationField.text = destination.name;
        selectedTripId = trip.id;
        results = [];
        searched = false;
        originServices = [];
        servicesExpanded = false;
        watchedPin = null;
        watchedLive = null;
        showPage("trips");
        planTrip();
        Qt.callLater(function () {
            panelScroll.contentItem.contentY = 0;
        });
    }
    property var watchedPin: null
    property var watchedLive: null
    property var originServices: []
    property bool servicesExpanded: false
    function loadServices() {
        if (!origin || servicesProcess.running)
            return;
        servicesProcess.stopKey = origin.id;
        servicesProcess.payload = JSON.stringify({
            stop: origin.id
        });
        servicesProcess.stdinEnabled = true;
        servicesProcess.running = true;
    }
    function watchService(service) {
        showPage("arrivals");
        watchedPin = service;
        watchedLive = null;
        selectBarService(service, false);
        refreshWatch();
        Qt.callLater(function () {
            panelScroll.contentItem.contentY = 0;
        });
    }
    property var barService: null
    property var barLive: null
    property bool showBarTimes: true
    function barKey(service) {
        return service ? service.feed + ":" + service.route + ":" + service.fromId : "";
    }
    function selectBarService(service, fetchNow, activate) {
        barService = service;
        barLive = null;
        if (activate === true)
            showBarTimes = true;
        barSaveTimer.restart();
        if (fetchNow !== false)
            refreshBar();
    }
    function refreshBar() {
        if (!barService || !showBarTimes || barLiveProcess.running)
            return;
        barLiveProcess.serviceKey = barKey(barService);
        barLiveProcess.payload = JSON.stringify({
            legs: [barService]
        });
        barLiveProcess.stdinEnabled = true;
        barLiveProcess.running = true;
    }
    readonly property string barLabel: {
        if (!barService || !showBarTimes)
            return "MTA Transit";
        var label = barService.mode === "LIRR" ? "LIRR" : barService.mode === "Metro-North" ? "MNR" : barService.label;
        if (!barLive)
            return label + " · …";
        if (barLive.timestamp && clockNow - barLive.timestamp > 180)
            return label + " · " + strings.t("barStale");
        if (barLive.status === "live") {
            var arrivals = (barLive.arrivals || []).filter(function (a) {
                return a.time && a.time >= root.clockNow - 30 && !a.cancelled;
            }).sort(function (a, b) {
                return a.time - b.time;
            });
            if (arrivals.length)
                return label + " · " + (arrivals[0].time - clockNow <= 30 ? strings.t("due") : strings.t("minutes").arg(minutes(arrivals[0].time - clockNow)));
        }
        if (barService.departure && barService.departure > clockNow)
            return label + " · " + strings.t("barScheduled").arg(timeText(barService.departure));
        return label + " · —";
    }
    property string mapPage: "network"
    property string networkMode: "subway"
    property var networkData: ({
            lines: [],
            stations: []
        })
    property var networkCache: ({})
    property string mapRoute: ""
    property bool mapExpanded: false
    readonly property var mapOptions: {
        var result = [
            {
                value: "",
                label: strings.t("allRoutes")
            }
        ], seen = {};
        var lines = networkData.lines || [];
        for (var i = 0; i < lines.length; i++) {
            var line = lines[i], key = line.feed + ":" + line.route;
            if (seen[key])
                continue;
            seen[key] = true;
            result.push({
                value: key,
                label: line.mode + " · " + line.label
            });
        }
        return result;
    }
    function loadNetwork() {
        if (networkProcess.running)
            return;
        if (networkCache[networkMode]) {
            networkData = networkCache[networkMode];
            return;
        }
        networkProcess.payload = JSON.stringify({
            mode: networkMode
        });
        networkProcess.stdinEnabled = true;
        networkProcess.running = true;
    }
    function updatePins(operation, leg, id) {
        if (pinsProcess.running)
            return;
        pinsProcess.payload = JSON.stringify({
            operation: operation,
            leg: leg || {},
            id: id || ""
        });
        pinsProcess.stdinEnabled = true;
        pinsProcess.running = true;
    }
    function isPinned(leg) {
        var id = leg.feed + ":" + leg.route + ":" + leg.fromId;
        return pins.some(function (p) {
            return p.id === id;
        });
    }
    function refreshWatch() {
        if (!watchedPin || watchProcess.running)
            return;
        watchProcess.payload = JSON.stringify({
            legs: [watchedPin]
        });
        watchProcess.stdinEnabled = true;
        watchProcess.running = true;
    }
    function mapVehicles() {
        var vehicles = [];
        for (var i = 0; i < liveData.length; i++) {
            var data = liveData[i];
            if (data.status !== "live" || root.clockNow - data.timestamp > 180)
                continue;
            if (data.location && data.location.lat !== undefined)
                vehicles.push(data.location);
            var arr = data.arrivals || [];
            for (var j = 0; j < arr.length; j++)
                if (arr[j].lat !== undefined && arr[j].lat !== null)
                    vehicles.push(arr[j]);
        }
        return vehicles;
    }
    readonly property string helper: Qt.resolvedUrl("transit.py").toString().replace(/^file:\/\//, "")
    readonly property bool busy: planner.running || updater.running
    readonly property bool planning: planner.running
    readonly property bool searching: searcher.running
    readonly property bool updating: updater.running
    readonly property bool liveLoading: liveProcess.running
    readonly property bool pinsLoading: pinsProcess.running
    readonly property bool watchLoading: watchProcess.running
    readonly property bool tripsLoading: tripsProcess.running
    readonly property bool servicesLoading: servicesProcess.running
    readonly property bool networkLoading: networkProcess.running
    readonly property bool configSaving: configProcess.running
    function showPage(page) {
        activePage = page;
        if (page === "maps") {
            mapExpanded = true;
            if (mapPage === "network" && !networkData.lines.length)
                loadNetwork();
        }
        if (page === "arrivals" && watchedPin && !watchProcess.running)
            refreshWatch();
        Qt.callLater(function () {
            panelScroll.contentItem.contentY = 0;
            if (root.popupOpen) {
                if (page === "trips")
                    tripView.originField.forceActiveFocus();
                else
                    panelScroll.forceActiveFocus();
            }
        });
    }
    function openLargeMap() {
        mapWindow.visible = true;
        close();
    }
    function saveBarPreferences() {
        barSaveTimer.restart();
    }
    function saveKey(key) {
        if (configProcess.running)
            return;
        configProcess.payload = JSON.stringify({
            busTimeKey: key
        });
        configProcess.stdinEnabled = true;
        configProcess.running = true;
    }
    function updateSchedules() {
        if (!busy) {
            setupStage = "download";
            setupCompleted = 0;
            updater.running = true;
        }
    }
    function open() {
        popupOpen = true;
    }
    function close() {
        popupOpen = false;
    }
    function clearJourney() {
        journey = null;
        liveData = [];
        liveChecked = 0;
        message = "";
    }
    function timeText(epoch) {
        return Qt.locale(Commons.I18n.formatLocale).toString(new Date(epoch * 1000), "h:mm AP");
    }
    function routeColor(leg) {
        if (leg.mode === "walk")
            return "#6b7280";
        if (leg.mode === "Bus") {
            var hash = 0, key = leg.route || leg.label || "";
            for (var i = 0; i < key.length; i++)
                hash = (hash * 31 + key.charCodeAt(i)) >>> 0;
            return ["#006cb7", "#b63232", "#008852", "#8e3d91", "#ad5b14", "#626699", "#167878", "#90475f"][hash % 8];
        }
        if (leg.mode === "LIRR")
            return "#006cb7";
        if (leg.mode === "Metro-North")
            return "#bb282e";
        var route = leg.route || "";
        if (["1", "2", "3"].indexOf(route) >= 0)
            return "#ee352e";
        if (["4", "5", "6", "6X"].indexOf(route) >= 0)
            return "#00933c";
        if (["7", "7X"].indexOf(route) >= 0)
            return "#b933ad";
        if (["A", "C", "E"].indexOf(route) >= 0)
            return "#0039a6";
        if (["B", "D", "F", "FX", "M"].indexOf(route) >= 0)
            return "#ff6319";
        if (["N", "Q", "R", "W"].indexOf(route) >= 0)
            return "#fccc0a";
        if (["J", "Z"].indexOf(route) >= 0)
            return "#996633";
        if (route === "G")
            return "#6cbe45";
        return "#808183";
    }
    function dateText(epoch) {
        return Qt.locale(Commons.I18n.formatLocale).toString(new Date(epoch * 1000), "MMM d, yyyy");
    }
    function minutes(value) {
        return Commons.I18n.formatNumber(Math.max(0, Math.ceil(value / 60)));
    }
    function arrivalText(epoch) {
        if (!epoch)
            return strings.t("unknownTime");
        if (epoch - clockNow <= 30)
            return strings.t("due");
        return strings.t("minutes").arg(minutes(epoch - clockNow)) + " (" + timeText(epoch) + ")";
    }
    function startSearch(target) {
        if (searcher.running || busy)
            return;
        searchTarget = target;
        results = [];
        searched = true;
        searcher.payload = JSON.stringify({
            query: target === "from" ? tripView.originField.text : tripView.destinationField.text
        });
        searcher.stdinEnabled = true;
        searcher.running = true;
    }
    function revealField(field) {
        Qt.callLater(function () {
            if (!field.activeFocus)
                return;
            var flick = panelScroll.contentItem;
            var y = field.mapToItem(panelColumn, 0, 0).y;
            if (y + field.height > flick.contentY + flick.height)
                flick.contentY = Math.max(0, y + field.height - flick.height + Style.space(12));
            else if (y < flick.contentY)
                flick.contentY = Math.max(0, y - Style.space(12));
        });
    }
    function choose(place) {
        if (searchTarget === "from") {
            origin = place;
            tripView.originField.text = place.name;
            originServices = [];
            servicesExpanded = false;
        } else {
            destination = place;
            tripView.destinationField.text = place.name;
        }
        results = [];
        searched = false;
        clearJourney();
    }
    function planTrip() {
        if (busy || liveProcess.running || !origin || !destination)
            return;
        clearJourney();
        planner.payload = JSON.stringify({
            origin: origin.id,
            destination: destination.id,
            mode: modeChoice
        });
        planner.stdinEnabled = true;
        planner.running = true;
    }
    function refresh() {
        refreshWatch();
        if (!journey || liveProcess.running || busy)
            return;
        liveProcess.payload = JSON.stringify({
            legs: journey.legs
        });
        liveProcess.stdinEnabled = true;
        liveProcess.running = true;
    }
    function parse(text) {
        try {
            return JSON.parse(text);
        } catch (e) {
            return {
                error: strings.t("error")
            };
        }
    }
    function mapUrl(lat, lon) {
        if (!isFinite(lat) || !isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180)
            return;
        Qt.openUrlExternally("https://www.openstreetmap.org/?mlat=" + Number(lat) + "&mlon=" + Number(lon) + "#map=16/" + Number(lat) + "/" + Number(lon));
    }
    onPopupOpenChanged: {
        clockNow = Date.now() / 1000;
        if (popupOpen && mapExpanded && networkData.lines.length === 0)
            loadNetwork();
        if (popupOpen && journey && autoRefresh)
            refresh();
    }
    readonly property var catalog: strings
    Commons.Translations {
        id: strings
        directory: Qt.resolvedUrl("i18n")
    }
    IpcHandler {
        target: root.moduleName
        function view(page: string): string {
            if (["trips", "arrivals", "maps", "settings"].indexOf(page) < 0)
                return "unknown-view";
            root.open();
            root.showPage(page);
            return "ok";
        }
        function status(): string {
            return JSON.stringify({
                opened: root.popupOpen,
                page: root.activePage,
                fromFocused: tripView.originField.activeFocus,
                toFocused: tripView.destinationField.activeFocus,
                fromText: tripView.originField.text,
                toText: tripView.destinationField.text,
                results: root.results.length,
                networkMode: root.networkMode,
                networkPaths: root.networkData.lines.length,
                savedTrips: root.savedTrips.length
            });
        }
    }
    WidgetButton {
        id: button
        anchors.fill: parent
        bar: root.bar
        text: root.vertical ? (root.barService && root.showBarTimes ? root.barService.label : "MTA") : root.barLabel
        tooltipText: strings.t("subtitle")
        onPressed: function (mouseButton) {
            root.popupOpen = !root.popupOpen;
        }
    }
    Timer {
        interval: 60000
        repeat: true
        running: !!root.barService && root.showBarTimes
        onTriggered: root.refreshBar()
    }
    Timer {
        interval: 15000
        repeat: true
        running: !!root.barService && root.showBarTimes
        onTriggered: root.clockNow = Date.now() / 1000
    }
    Timer {
        id: barSaveTimer
        interval: 150
        onTriggered: {
            if (barPrefsProcess.running) {
                restart();
                return;
            }
            barPrefsProcess.payload = JSON.stringify({
                barService: root.barService,
                showBarTimes: root.showBarTimes
            });
            barPrefsProcess.stdinEnabled = true;
            barPrefsProcess.running = true;
        }
    }
    Process {
        id: barPrefsProcess
        property string payload: ""
        command: ["python", root.helper, "bar"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                if (data.error)
                    root.message = data.error;
            }
        }
    }
    Process {
        id: barLiveProcess
        property string payload: ""
        property string serviceKey: ""
        command: ["python", root.helper, "live"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                if (barLiveProcess.serviceKey === root.barKey(root.barService)) {
                    root.barLive = data.live ? data.live[0] : {
                        status: "unavailable"
                    };
                    root.clockNow = Date.now() / 1000;
                }
            }
        }
        onExited: if (serviceKey !== root.barKey(root.barService))
            Qt.callLater(root.refreshBar)
    }
    Timer {
        interval: 30000
        repeat: true
        running: (root.popupOpen || mapWindow.visible) && root.autoRefresh && (root.journey !== null || root.watchedPin !== null)
        onTriggered: {
            root.clockNow = Date.now() / 1000;
            root.refresh();
        }
    }
    Timer {
        interval: 15000
        repeat: true
        running: (root.popupOpen || mapWindow.visible) && (root.journey !== null || root.watchedPin !== null)
        onTriggered: root.clockNow = Date.now() / 1000
    }
    Process {
        id: tripsProcess
        property string payload: '{"operation":"read"}'
        command: ["python", root.helper, "journeys"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                if (data.error)
                    root.message = data.error;
                else
                    root.savedTrips = data.journeys || [];
            }
        }
    }
    Process {
        id: servicesProcess
        property string payload: ""
        property string stopKey: ""
        command: ["python", root.helper, "services"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                if (root.origin && root.origin.id === servicesProcess.stopKey)
                    root.originServices = data.services || [];
            }
        }
    }
    Process {
        id: pinsProcess
        property string payload: '{"operation":"read"}'
        command: ["python", root.helper, "pins"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                root.pins = data.pins || [];
                if (data.error)
                    root.message = data.error;
            }
        }
    }
    Process {
        id: watchProcess
        property string payload: ""
        command: ["python", root.helper, "live"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                root.watchedLive = data.live ? data.live[0] : null;
                if (root.barKey(root.watchedPin) === root.barKey(root.barService))
                    root.barLive = root.watchedLive;
                root.clockNow = Date.now() / 1000;
            }
        }
    }
    Process {
        id: networkProcess
        property string payload: ""
        command: ["python", root.helper, "network"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                if (data.error)
                    root.message = data.error;
                else {
                    root.networkCache[data.mode] = data;
                    root.networkData = data;
                }
            }
        }
    }
    Process {
        id: statusProcess
        command: ["python", root.helper, "status"]
        running: true
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                root.keyReady = data.hasKey === true;
                root.pins = data.pins || [];
                root.savedTrips = data.journeys || [];
                root.dataReady = data.ready === true;
                root.realtimeReady = data.realtimeReady !== false;
                if (!root.dataReady)
                    root.activePage = "settings";
                root.barService = data.barService || null;
                root.showBarTimes = data.showBarTimes !== false;
                if (root.barService)
                    Qt.callLater(root.refreshBar);
            }
        }
    }
    Process {
        id: searcher
        property string payload: ""
        command: ["python", root.helper, "search"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                root.results = data.results || [];
                if (data.error)
                    root.message = data.error;
            }
        }
    }
    Process {
        id: planner
        property string payload: ""
        command: ["python", root.helper, "plan"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                if (data.error)
                    root.message = data.error;
                else {
                    root.journey = data;
                    root.mapPage = "journey";
                    var service = data.legs.find(function (l) {
                        return l.mode !== "walk";
                    });
                    if (service)
                        root.selectBarService(service, false);
                    Qt.callLater(root.refresh);
                }
            }
        }
        onExited: if (root.journey)
            Qt.callLater(root.refresh)
    }
    Process {
        id: liveProcess
        property string payload: ""
        command: ["python", root.helper, "live"]
        onStarted: {
            write(payload);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                if (data.error)
                    root.message = data.error;
                else {
                    root.liveData = data.live || [];
                    root.liveChecked = data.updated || 0;
                    root.clockNow = Date.now() / 1000;
                    if (root.journey) {
                        var index = root.journey.legs.findIndex(function (l) {
                            return root.barKey(l) === root.barKey(root.barService);
                        });
                        if (index >= 0)
                            root.barLive = root.liveData[index];
                    }
                }
            }
        }
    }
    Process {
        id: configProcess
        property string payload: ""
        command: ["python", root.helper, "configure"]
        onStarted: {
            write(payload);
            payload = "";
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                if (data.hasKey !== undefined)
                    root.keyReady = data.hasKey === true;
                root.message = data.error || strings.t("keySaved");
            }
        }
    }
    Process {
        id: updater
        command: ["python", root.helper, "setup"]
        stderr: SplitParser {
            onRead: function (line) {
                var stage = line.indexOf("Downloaded ") === 0 ? "download" : line.indexOf("Indexed ") === 0 ? "index" : line.indexOf("Mapped ") === 0 ? "map" : "";
                if (stage) {
                    if (root.setupStage !== stage) {
                        root.setupStage = stage;
                        root.setupCompleted = 0;
                    }
                    root.setupCompleted++;
                }
            }
        }
        stdout: StdioCollector {
            onStreamFinished: {
                var data = root.parse(text);
                root.message = data.error || strings.t("updated");
                if (!data.error) {
                    root.dataReady = true;
                    root.networkCache = {};
                    root.networkData = {
                        lines: [],
                        stations: []
                    };
                }
            }
        }
    }
    FloatingWindow {
        id: mapWindow
        visible: false
        title: strings.t("title") + " · " + strings.t("networkMap")
        implicitWidth: 1100
        implicitHeight: 1000
        color: Qt.rgba(Commons.Color.popups.background.r, Commons.Color.popups.background.g, Commons.Color.popups.background.b, 1)
        Column {
            id: mapWindowHeader
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(14)
            spacing: Style.space(8)
            Row {
                width: parent.width
                spacing: Style.space(8)
                PlainText {
                    text: strings.t("title")
                    font.pixelSize: Style.font.subtitle
                    font.bold: true
                    anchors.verticalCenter: parent.verticalCenter
                }
                Button {
                    text: strings.t("networkMap")
                    selected: root.mapPage === "network"
                    focusable: true
                    onClicked: root.mapPage = "network"
                }
                Button {
                    text: strings.t("journeyMap")
                    selected: root.mapPage === "journey"
                    enabled: !!root.journey
                    focusable: true
                    onClicked: root.mapPage = "journey"
                }
                Button {
                    text: strings.t("refresh")
                    enabled: !!root.journey
                    focusable: true
                    onClicked: root.refresh()
                }
                Button {
                    text: strings.t("close")
                    focusable: true
                    onClicked: mapWindow.visible = false
                }
            }
            Row {
                width: parent.width
                spacing: Style.space(6)
                visible: root.mapPage === "network"
                Repeater {
                    model: ["subway", "bus", "rail"]
                    Button {
                        required property string modelData
                        text: strings.t(modelData)
                        selected: root.networkMode === modelData
                        focusable: true
                        enabled: !networkProcess.running
                        onClicked: {
                            root.networkMode = modelData;
                            root.mapRoute = "";
                            root.loadNetwork();
                        }
                    }
                }
                SearchableDropdown {
                    width: Math.max(180, parent.width - Style.space(300))
                    showLabel: false
                    options: root.mapOptions
                    value: root.mapRoute
                    onChanged: function (value) {
                        root.mapRoute = value;
                    }
                }
            }
        }
        TransitMap {
            renderEnabled: mapWindow.visible
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: mapWindowHeader.bottom
            anchors.bottom: mapWindowFooter.top
            anchors.margins: Style.space(14)
            lines: root.mapPage === "network" ? root.networkData.lines || [] : root.journey ? root.journey.legs : []
            stations: root.mapPage === "network" ? root.networkData.stations || [] : []
            routeFilter: root.mapPage === "network" ? root.mapRoute : ""
            vehicles: root.mapPage === "journey" ? root.mapVehicles() : []
            colorFor: root.routeColor
        }
        PlainText {
            id: mapWindowFooter
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: Style.space(14)
            text: networkProcess.running ? strings.t("loadingMap") : strings.t("mapHelp")
            font.pixelSize: Style.font.caption
        }
    }
    KeyboardPanel {
        id: popup
        anchorItem: root
        bar: root.bar
        owner: root
        focusTarget: root.activePage === "trips" ? tripView.originField : panelScroll
        open: root.popupOpen
        contentWidth: fittedContentWidth(Style.space(610))
        contentHeight: fittedContentHeight(Math.min(panelColumn.implicitHeight, Style.space(720)))
        Rectangle {
            anchors.fill: parent
            color: Qt.rgba(Commons.Color.popups.background.r, Commons.Color.popups.background.g, Commons.Color.popups.background.b, 1)
        }
        QQC.ScrollView {
            id: panelScroll
            anchors.fill: parent
            clip: true
            Keys.onEscapePressed: root.close()
            contentWidth: availableWidth
            QQC.ScrollBar.horizontal.policy: QQC.ScrollBar.AlwaysOff
            Column {
                id: panelColumn
                width: parent.width
                spacing: Style.space(10)
                Row {
                    width: parent.width
                    spacing: Style.space(12)
                    Column {
                        width: parent.width - closeButton.width - parent.spacing
                        spacing: Style.space(2)
                        PlainText {
                            width: parent.width
                            text: strings.t("title")
                            font.pixelSize: Style.font.subtitle
                            font.bold: true
                        }
                        PlainText {
                            width: parent.width
                            text: strings.t("network")
                            font.pixelSize: Style.font.caption
                            opacity: .65
                        }
                    }
                    Button {
                        id: closeButton
                        text: strings.t("close")
                        focusable: true
                        onClicked: root.close()
                    }
                }
                Rectangle {
                    width: parent.width
                    height: 1
                    color: Commons.Color.popups.border
                }
                Flow {
                    width: parent.width
                    spacing: Style.space(4)
                    Repeater {
                        model: ["trips", "arrivals", "maps", "settings"]
                        Button {
                            required property string modelData
                            text: strings.t("tab." + modelData)
                            selected: root.activePage === modelData
                            focusable: true
                            onClicked: root.showPage(modelData)
                        }
                    }
                }
                PlainText {
                    width: parent.width
                    visible: root.message !== "" || root.updating
                    text: root.updating ? strings.t("updating") : root.message
                    color: Commons.Color.accent
                }
                TripView {
                    id: tripView
                    width: parent.width
                    controller: root
                    strings: root.catalog
                    visible: root.activePage === "trips"
                }
                ArrivalsView {
                    width: parent.width
                    controller: root
                    strings: root.catalog
                    visible: root.activePage === "arrivals"
                }
                MapsView {
                    width: parent.width
                    controller: root
                    strings: root.catalog
                    visible: root.activePage === "maps"
                }
                SettingsView {
                    width: parent.width
                    controller: root
                    strings: root.catalog
                    visible: root.activePage === "settings"
                }
            }
        }
    }
}
