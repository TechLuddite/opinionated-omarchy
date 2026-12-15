import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "io.github.techluddite.opinionated"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property bool popupOpen: false
  property bool checking: false
  property bool autoRefreshOnStart: true
  property string overallHealth: "healthy"
  property string checkedAt: ""
  property int autoCheckMinutes: 0
  property var packs: []
  property string lastError: ""

  readonly property string helperScript: Qt.resolvedUrl("backend/status.py").toString().replace(/^file:\/\//, "")
  readonly property var validPackIdRe: /^[a-z0-9][a-z0-9._-]{0,63}$/

  function close() { popupOpen = false }

  function sanitizePlain(text) {
    return String(text || "").replace(/[<>]/g, "").replace(/[\r\n\t]+/g, " ").trim().slice(0, 140)
  }

  function healthLabel(health) {
    if (health === "healthy") return strings.t("status.healthy")
    if (health === "update-available") return strings.t("status.updateAvailable")
    if (health === "rebuild-needed") return strings.t("status.rebuildNeeded")
    if (health === "incomplete-install") return strings.t("status.incompleteInstall")
    return strings.t("status.degraded")
  }

  function healthColor(health) {
    if (health === "update-available" || health === "rebuild-needed") return Commons.Color.accent
    if (health === "incomplete-install" || health === "degraded") return Commons.Color.urgent
    return Commons.Color.popups.text
  }

  function refreshStatus(checkUpstream) {
    if (statusProc.running) return
    root.checking = true
    root.lastError = ""
    statusProc.buf = ""
    statusProc.command = checkUpstream
      ? ["python3", root.helperScript, "--check-upstream"]
      : ["python3", root.helperScript]
    statusProc.running = true
  }

  function setAutoCheckMinutes(minutes) {
    if (statusProc.running) return
    root.checking = true
    statusProc.buf = ""
    statusProc.command = ["python3", root.helperScript, "--set-interval", String(minutes)]
    statusProc.running = true
  }

  function launchApp(packId) {
    if (launchProc.running) return
    var cmd = ["opinionated"]
    if (packId && root.validPackIdRe.test(String(packId))) {
      cmd = ["opinionated", "--pack", String(packId)]
    }
    launchProc.command = cmd
    launchProc.running = true
    root.popupOpen = false
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Process {
    id: statusProc
    property string buf: ""
    stdout: SplitParser {
      onRead: function(line) { statusProc.buf += line + "\n" }
    }
    onExited: function(exitCode) {
      root.checking = false
      if (exitCode !== 0) {
        root.lastError = strings.t("error.checkFailed")
        return
      }
      try {
        var data = JSON.parse(statusProc.buf.trim())
        root.overallHealth = root.sanitizePlain(data.overallHealth || "healthy")
        root.checkedAt = root.sanitizePlain(data.checkedAt || "")
        root.autoCheckMinutes = Number(data.autoCheckMinutes || 0)
        root.packs = Array.isArray(data.packs) ? data.packs.slice(0, 20) : []
      } catch (e) {
        root.lastError = strings.t("error.badPayload")
      }
    }
  }

  Process {
    id: launchProc
  }

  // Opt-in periodic upstream check; disabled (running: false) by default.
  Timer {
    id: optInTimer
    interval: Math.max(60000, root.autoCheckMinutes * 60000)
    running: root.autoCheckMinutes > 0
    repeat: true
    onTriggered: root.refreshStatus(true)
  }

  Component.onCompleted: Qt.callLater(function() { if (root.autoRefreshOnStart) root.refreshStatus(false) })

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰆼"
    active: root.overallHealth === "incomplete-install" || root.overallHealth === "degraded"
    foreground: (root.overallHealth === "update-available" || root.overallHealth === "rebuild-needed")
      ? Commons.Color.accent
      : ((root.overallHealth === "incomplete-install" || root.overallHealth === "degraded")
        ? Commons.Color.urgent
        : (root.bar ? root.bar.barForeground : Commons.Color.foreground))
    tooltipText: root.sanitizePlain(
      strings.t("tooltip.prefix") + " · " + root.healthLabel(root.overallHealth)
      + (root.packs.length > 0 ? " (" + root.packs.length + ")" : "")
    )
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) {
        root.refreshStatus(false)
      } else {
        root.popupOpen = !root.popupOpen
        if (root.popupOpen) root.refreshStatus(false)
      }
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(340))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(8)

      // Header row
      Row {
        width: parent.width
        spacing: Style.space(8)

        Text {
          textFormat: Text.PlainText
          text: strings.t("title")
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.subtitle
          font.bold: true
        }

        Text {
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          text: root.checking ? strings.t("status.checking") : root.healthLabel(root.overallHealth)
          color: root.healthColor(root.overallHealth)
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
          font.bold: true
        }
      }

      Text {
        visible: root.lastError !== ""
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.lastError
        color: Commons.Color.urgent
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
      }

      // Per-pack status list
      Repeater {
        model: root.packs
        delegate: Rectangle {
          required property var modelData
          width: column.width
          height: packCol.implicitHeight + Style.space(12)
          radius: Math.min(4, Style.radius)
          color: "transparent"
          border.width: 1
          border.color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.16)

          Column {
            id: packCol
            anchors.fill: parent
            anchors.margins: Style.space(6)
            spacing: Style.space(2)

            Row {
              width: parent.width
              spacing: Style.space(6)

              Text {
                textFormat: Text.PlainText
                text: String(modelData.name || modelData.id || "")
                color: Commons.Color.popups.text
                font.family: Style.font.family
                font.pixelSize: Style.font.body
                font.bold: true
              }
              Text {
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: root.healthLabel(String(modelData.health || "healthy"))
                color: root.healthColor(String(modelData.health || "healthy"))
                font.family: Style.font.family
                font.pixelSize: Style.font.caption
              }
            }

            Text {
              width: parent.width
              elide: Text.ElideRight
              textFormat: Text.PlainText
              text: strings.t("pack.summary")
                .arg(Commons.I18n.formatNumber(Number(modelData.corpusCount || 0)))
                .arg(Commons.I18n.formatNumber(Number(modelData.localActive || 0)))
                .arg(Commons.I18n.formatNumber(Number(modelData.routersInstalled || 0)))
                .arg(Commons.I18n.formatNumber(Number(modelData.routersExpected || 0)))
              color: Commons.Color.popups.text
              opacity: 0.78
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }

            Text {
              visible: Boolean(modelData.upstreamSha)
              width: parent.width
              elide: Text.ElideRight
              textFormat: Text.PlainText
              text: "SHA " + String(modelData.upstreamSha || "")
                + (modelData.updateState && modelData.updateState !== "unchecked" ? " · " + String(modelData.updateState) : "")
              color: Commons.Color.popups.text
              opacity: 0.65
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
          }

          MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.launchApp(modelData.id)
          }
        }
      }

      Text {
        visible: root.packs.length === 0
        width: parent.width
        textFormat: Text.PlainText
        text: strings.t("empty")
        color: Commons.Color.popups.text
        opacity: 0.7
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
      }

      // Opt-in auto-check interval selector
      Row {
        width: parent.width
        spacing: Style.space(6)

        Text {
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          text: strings.t("autoCheck.label")
          color: Commons.Color.popups.text
          opacity: 0.78
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
        }

        Repeater {
          model: [
            { mins: 0, label: strings.t("autoCheck.off") },
            { mins: 30, label: "30m" },
            { mins: 360, label: "6h" },
            { mins: 1440, label: "24h" }
          ]
          delegate: Button {
            required property var modelData
            text: modelData.label
            foreground: root.autoCheckMinutes === modelData.mins ? Commons.Color.accent : Commons.Color.popups.text
            bordered: root.autoCheckMinutes === modelData.mins
            onClicked: root.setAutoCheckMinutes(modelData.mins)
          }
        }
      }

      // Footer action buttons
      Row {
        width: parent.width
        spacing: Style.space(8)

        Button {
          text: root.checking ? strings.t("status.checking") : strings.t("action.checkUpdates")
          foreground: Commons.Color.popups.text
          bordered: true
          enabled: !root.checking
          onClicked: root.refreshStatus(true)
        }

        Button {
          text: strings.t("action.openApp")
          foreground: Commons.Color.accent
          bordered: true
          onClicked: root.launchApp("")
        }
      }
    }
  }
}
