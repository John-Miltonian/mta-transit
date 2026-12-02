"""Capture only the plugin using isolated settings and explicit demonstration data."""

import argparse
import json
import os
import shlex
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def capture(output):
    monitors = json.loads(subprocess.check_output(["hyprctl", "monitors", "-j"], text=True))
    if not any(monitor.get("dpmsStatus") for monitor in monitors):
        raise SystemExit("An active Omarchy desktop is required; no power state was changed.")
    with tempfile.TemporaryDirectory(prefix="mta-preview-") as temporary:
        work = Path(temporary)
        config = work / "shell"
        config.mkdir()
        shell = Path(os.environ.get("OMARCHY_PATH", "/usr/share/omarchy")) / "shell"
        for entry in shell.iterdir():
            if entry.name != "shell.qml":
                (config / entry.name).symlink_to(entry)
        text = r"""import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
ShellRoot {
    id: preview
    property var widget
    property int step: 0
    FloatingWindow {
        implicitWidth: Style.space(610)
        implicitHeight: Style.space(720)
        color: Qt.rgba(Commons.Color.popups.background.r,Commons.Color.popups.background.g,Commons.Color.popups.background.b,1)
        Item {
            id: host; anchors.fill: parent; anchors.margins: Style.space(16)
            Rectangle { anchors.fill:parent;color:Qt.rgba(Commons.Color.popups.background.r,Commons.Color.popups.background.g,Commons.Color.popups.background.b,1) }
        }
    }
    Timer {
        interval: 800; repeat: true; running: true
        onTriggered: {
            if(preview.step===0) {
                var component=Qt.createComponent(COMPONENT_URL)
                if(component.status!==Component.Ready){console.log("PREVIEW_ERROR",component.errorString());Qt.quit();return}
                preview.widget=component.createObject(host,{width:88,height:24})
                var objects=preview.widget.data
                for(var i=0;i<objects.length;i++) {
                    if(objects[i].anchorItem!==undefined && objects[i].contentItem!==undefined) {
                        var contents=objects[i].contentItem
                        for(var j=0;j<contents.length;j++) {
                            if(contents[j].contentWidth!==undefined && contents[j].availableWidth!==undefined) {
                                contents[j].parent=host
                                break
                            }
                        }
                        break
                    }
                }
                preview.widget.visible=false
            } else if(preview.step===1) {
                var w=preview.widget,now=Math.floor(Date.now()/1000)
                w.clockNow=now
                w.pins=[];w.savedTrips=[];w.barService=null
                w.searchTarget="from";w.choose({id:"subway:127",name:"Times Sq-42 St",mode:"Subway"})
                w.searchTarget="to";w.choose({id:"subway:631",name:"Grand Central-42 St",mode:"Subway"})
                w.journey={departure:now+480,arrival:now+660,updated:now,scheduleUpdated:now,transfers:0,legs:[{
                    mode:"Subway",feed:"subway",route:"7",label:"7",headsign:"Flushing-Main St",
                    trip:"demo",from:"Times Sq-42 St",to:"Grand Central-42 St",
                    fromId:"subway:725N",toId:"subway:723N",departure:now+480,arrival:now+660
                }]}
                w.liveData=[{status:"live",timestamp:now,exactTrip:true,arrivals:[{time:now+480,exactTrip:true,stopId:"725N"}]}]
                w.liveChecked=now
                w.activePage="trips"
                w.message="Preview — demonstration data"
            } else if(preview.step===3) {
                host.grabToImage(function(result){result.saveToFile(OUTPUT_PATH);console.log("PREVIEW_SAVED");Qt.quit()})
            }
            preview.step++
        }
    }
}
"""
        text = text.replace("COMPONENT_URL", json.dumps((ROOT / "TransitWidget.qml").as_uri()))
        text = text.replace("OUTPUT_PATH", json.dumps(str(output.resolve())))
        (config / "shell.qml").write_text(text)
        log = work / "preview.log"
        command = (
            f"export MTA_TRANSIT_CONFIG={shlex.quote(str(work / 'private/settings.json'))} "
            f"QT_QPA_PLATFORMTHEME= QT_STYLE_OVERRIDE=; "
            f"exec timeout 20 quickshell -p {shlex.quote(str(config))} --no-color "
            f">{shlex.quote(str(log))} 2>&1"
        )
        launch = "bash -c " + shlex.quote(command)
        dispatch = (
            "hl.dsp.exec_cmd(" + json.dumps(launch) + ", { float = true, no_initial_focus = true })"
        )
        subprocess.run(["hyprctl", "dispatch", dispatch], check=True, stdout=subprocess.DEVNULL)
        for _ in range(38):
            content = log.read_text() if log.exists() else ""
            if "PREVIEW_ERROR" in content or "PREVIEW_SAVED" in content:
                break
            time.sleep(0.4)
        content = log.read_text() if log.exists() else ""
        if "PREVIEW_SAVED" not in content or not output.exists():
            raise SystemExit("Preview failed:\n" + content)
        problems = [
            line
            for line in content.splitlines()
            if ("TypeError" in line or "ReferenceError" in line) and "mta-transit" in line
        ]
        if problems:
            raise SystemExit("\n".join(problems))
        time.sleep(0.2)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "preview.png")
    print(capture(parser.parse_args().output))
