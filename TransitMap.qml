import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Item {
    id: root
    property var lines: []
    property var stations: []
    property var vehicles: []
    property var colorFor
    property bool renderEnabled: true
    property bool needsFit: true
    property string routeFilter: ""
    readonly property var filteredStations: routeFilter ? stations.filter(function (station) {
        return (station.routes || []).indexOf(root.routeFilter) >= 0;
    }) : stations
    property real zoom: 1
    property real panX: 0
    property real panY: 0
    property bool lightPaper: false
    readonly property color paper: lightPaper ? "#f2e6cc" : Qt.rgba(Commons.Color.popups.background.r, Commons.Color.popups.background.g, Commons.Color.popups.background.b, 1)
    readonly property color ink: lightPaper ? "#171717" : Commons.Color.popups.text
    property real renderedZoom: 1
    property real renderedPanX: 0
    property real renderedPanY: 0
    clip: true
    property var bounds: ({
            minLat: 40.49,
            maxLat: 40.92,
            minLon: -74.26,
            maxLon: -73.68
        })
    implicitHeight: Style.space(360)
    function paintSettled() {
        if (!renderEnabled)
            return;
        renderedZoom = zoom;
        renderedPanX = panX;
        renderedPanY = panY;
        canvas.requestPaint();
    }
    function fit() {
        needsFit = true;
        if (!renderEnabled)
            return;
        zoom = 1;
        panX = 0;
        panY = 0;
        computeBounds();
        needsFit = false;
        repaint.restart();
    }
    onRenderEnabledChanged: {
        if (renderEnabled) {
            if (needsFit)
                fit();
            else
                repaint.restart();
        } else
            repaint.stop();
    }
    function computeBounds() {
        var minLat = 90, maxLat = -90, minLon = 180, maxLon = -180;
        for (var i = 0; i < lines.length; i++) {
            var line = lines[i];
            if (routeFilter && line.feed + ":" + line.route !== routeFilter)
                continue;
            var pts = line.geometry || [];
            for (var j = 0; j < pts.length; j++) {
                minLat = Math.min(minLat, pts[j][0]);
                maxLat = Math.max(maxLat, pts[j][0]);
                minLon = Math.min(minLon, pts[j][1]);
                maxLon = Math.max(maxLon, pts[j][1]);
            }
        }
        if (minLat <= maxLat)
            bounds = {
                minLat: minLat,
                maxLat: maxLat,
                minLon: minLon,
                maxLon: maxLon
            };
    }
    onLinesChanged: fit()
    onRouteFilterChanged: fit()
    onStationsChanged: repaint.restart()
    onVehiclesChanged: repaint.restart()
    onZoomChanged: repaint.restart()
    onPanXChanged: repaint.restart()
    onPanYChanged: repaint.restart()
    onWidthChanged: repaint.restart()
    onHeightChanged: repaint.restart()
    onPaperChanged: repaint.restart()
    onInkChanged: repaint.restart()
    Timer {
        id: repaint
        interval: 100
        onTriggered: root.paintSettled()
    }
    Rectangle {
        anchors.fill: parent
        color: root.paper
        border.color: Commons.Color.popups.border
    }
    Canvas {
        id: canvas
        visible: root.renderEnabled
        width: root.width
        height: root.height
        x: root.panX - root.renderedPanX * scale
        y: root.panY - root.renderedPanY * scale
        scale: root.zoom / root.renderedZoom
        transformOrigin: Item.Center
        renderStrategy: Canvas.Immediate
        renderTarget: Canvas.Image
        onAvailableChanged: if (available)
            requestPaint()
        Component.onCompleted: requestPaint()
        onPaint: {
            if (!root.renderEnabled)
                return;
            var ctx = getContext("2d");
            ctx.reset();
            var paper = root.paper.toString(), ink = root.ink.toString();
            ctx.fillStyle = paper;
            ctx.fillRect(0, 0, width, height);
            var b = root.bounds, margin = 36;
            var dx = Math.max(.0008, (b.maxLon - b.minLon) * .76), dy = Math.max(.0008, b.maxLat - b.minLat);
            var scale = Math.min((width - margin * 2) / dx, (height - margin * 2) / dy) * root.renderedZoom;
            var centerLat = (b.minLat + b.maxLat) / 2, centerLon = (b.minLon + b.maxLon) / 2;
            function point(lat, lon) {
                return {
                    x: width / 2 + (lon - centerLon) * .76 * scale + root.renderedPanX,
                    y: height / 2 - (lat - centerLat) * scale + root.renderedPanY
                };
            }
            ctx.strokeStyle = Qt.rgba(root.ink.r, root.ink.g, root.ink.b, .045);
            ctx.lineWidth = 1;
            for (var gx = (root.renderedPanX % 40); gx < width; gx += 40) {
                ctx.beginPath();
                ctx.moveTo(gx, 0);
                ctx.lineTo(gx, height);
                ctx.stroke();
            }
            for (var gy = (root.renderedPanY % 40); gy < height; gy += 40) {
                ctx.beginPath();
                ctx.moveTo(0, gy);
                ctx.lineTo(width, gy);
                ctx.stroke();
            }
            var shown = [];
            for (var i = 0; i < root.lines.length; i++) {
                var line = root.lines[i];
                if (root.routeFilter && line.feed + ":" + line.route !== root.routeFilter)
                    continue;
                var pts = line.geometry || [];
                if (pts.length < 2)
                    continue;
                ctx.beginPath();
                for (var j = 0; j < pts.length; j++) {
                    var p = point(pts[j][0], pts[j][1]);
                    if (j === 0)
                        ctx.moveTo(p.x, p.y);
                    else
                        ctx.lineTo(p.x, p.y);
                }
                ctx.lineCap = "round";
                ctx.lineJoin = "round";
                ctx.lineWidth = (line.mode === "walk" ? 3 : 5) * Math.min(1.5, Math.sqrt(root.zoom));
                ctx.strokeStyle = line.mode === "walk" ? root.ink : root.colorFor ? Qt.lighter(root.colorFor(line), root.lightPaper ? 1 : 1.25) : Commons.Color.accent;
                ctx.setLineDash(line.mode === "walk" ? [5, 5] : []);
                ctx.stroke();
                ctx.setLineDash([]);
                if (line.from)
                    shown.push({
                        name: line.from,
                        lat: line.fromLat,
                        lon: line.fromLon,
                        major: true
                    });
                if (line.to)
                    shown.push({
                        name: line.to,
                        lat: line.toLat,
                        lon: line.toLon,
                        major: true
                    });
            }
            var nodes = shown.length ? shown : root.filteredStations;
            var labels = [], seen = {};
            ctx.font = "bold " + Math.max(10, Math.round(Style.font.caption * .85)) + "px sans-serif";
            for (var n = 0; n < nodes.length; n++) {
                var node = nodes[n], p = point(node.lat, node.lon);
                if (p.x < 5 || p.y < 5 || p.x > width - 5 || p.y > height - 5)
                    continue;
                var key = node.name + ":" + Math.round(p.x) + ":" + Math.round(p.y);
                if (seen[key])
                    continue;
                seen[key] = true;
                ctx.beginPath();
                ctx.arc(p.x, p.y, node.major ? 5 : Math.max(.9, Math.min(2.8, height / 1000 * 2.8 * Math.sqrt(root.zoom))), 0, Math.PI * 2);
                ctx.fillStyle = paper;
                ctx.fill();
                ctx.lineWidth = 1;
                ctx.strokeStyle = ink;
                ctx.stroke();
                var text = String(node.name).slice(0, 42), tw = ctx.measureText(text).width;
                var lx = Math.min(width - tw - 5, p.x + 8), ly = Math.max(13, p.y - 5), box = {
                    x: lx - 2,
                    y: ly - 12,
                    w: tw + 4,
                    h: 15
                };
                var collision = labels.some(function (a) {
                    return box.x < a.x + a.w && box.x + box.w > a.x && box.y < a.y + a.h && box.y + box.h > a.y;
                });
                if (!collision || node.major) {
                    labels.push(box);
                    ctx.fillStyle = paper;
                    ctx.fillRect(box.x, box.y, box.w, box.h);
                    ctx.fillStyle = ink;
                    ctx.fillText(text, lx, ly);
                }
            }
            for (var v = 0; v < root.vehicles.length; v++) {
                var vehicle = root.vehicles[v];
                if (!isFinite(vehicle.lat) || !isFinite(vehicle.lon))
                    continue;
                var p = point(vehicle.lat, vehicle.lon);
                ctx.beginPath();
                ctx.arc(p.x, p.y, 6, 0, Math.PI * 2);
                ctx.fillStyle = Commons.Color.accent;
                ctx.fill();
                ctx.lineWidth = 2;
                ctx.strokeStyle = ink;
                ctx.stroke();
            }
            ctx.fillStyle = ink;
            ctx.font = "bold 11px sans-serif";
            ctx.fillText("N ↑", 10, 19);
        }
    }
    MouseArea {
        anchors.fill: parent
        property real lastX: 0
        property real lastY: 0
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        onPressed: function (mouse) {
            lastX = mouse.x;
            lastY = mouse.y;
        }
        onPositionChanged: function (mouse) {
            if (pressed) {
                root.panX += mouse.x - lastX;
                root.panY += mouse.y - lastY;
                lastX = mouse.x;
                lastY = mouse.y;
            }
        }
        onWheel: function (wheel) {
            root.zoom = Math.max(1, Math.min(16, root.zoom * (wheel.angleDelta.y > 0 ? 1.25 : .8)));
            wheel.accepted = true;
        }
    }
    Row {
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: Style.space(6)
        spacing: Style.space(3)
        Button {
            text: "+"
            background: root.paper
            foreground: root.ink
            focusable: true
            onClicked: root.zoom = Math.min(16, root.zoom * 1.5)
        }
        Button {
            text: "−"
            background: root.paper
            foreground: root.ink
            focusable: true
            onClicked: root.zoom = Math.max(1, root.zoom / 1.5)
        }
        Button {
            text: "↺"
            background: root.paper
            foreground: root.ink
            focusable: true
            onClicked: root.fit()
        }
    }
}
