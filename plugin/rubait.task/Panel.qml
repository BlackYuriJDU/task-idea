import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Capture panel: one line in, Enter saves via `tq add` (argv array,
// the line as a single argument — tq splits it shell-style) and the
// panel stays open with the inbox list updated, so captures are
// visibly confirmed and rapid-fire capture never loses context.
// Shows active + next with ancestry/purpose so capture never loses
// context. All task text renders PlainText (untrusted input).
Panel {
  id: root
  moduleName: "rubait.task"
  ipcTarget: "rubait.task"
  manageIpc: false

  property var anchorItem: null
  property var hostWidget: null
  readonly property var barIdentity: hostWidget || root
  readonly property string tqPath: hostWidget ? hostWidget.tqPath
    : (Quickshell.env("HOME") || "") + "/.local/bin/tq"
  readonly property var statusData: hostWidget ? hostWidget.statusData : null
  readonly property var activeTask: statusData && statusData.active && statusData.active.length > 0
    ? statusData.active[0] : null
  readonly property var nextTask: statusData ? statusData.next : null

  property string feedback: ""
  property bool busy: false
  property bool closeOnSuccess: false

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function ancestryText(task) {
    if (!task || !task.ancestry) return ""
    var parts = []
    for (var i = task.ancestry.length - 1; i >= 0; i--) {
      var a = task.ancestry[i]
      var kind = a.kind === "proj" ? "project" : a.kind
      parts.push(kind + ": " + a.description)
    }
    return parts.join(" <- ")
  }

  function purposeText(task) {
    if (!task || !task.ancestry) return ""
    for (var i = task.ancestry.length - 1; i >= 0; i--)
      if (task.ancestry[i].purpose) return task.ancestry[i].purpose
    return ""
  }

  function open() {
    feedback = ""
    if (hostWidget) hostWidget.refreshStatus()
    root.controller.show()
    Qt.callLater(function() {
      var f = panel.loadedContent ? panel.loadedContent.captureField : null
      if (f) { f.text = ""; f.forceActiveFocus() }
    })
  }

  function close() { root.controller.hide() }

  function toggle() {
    if (root.opened) root.close()
    else root.open()
  }

  function switchPanel(direction) {
    if (root.bar && typeof root.bar.switchPanelFrom === "function")
      return root.bar.switchPanelFrom(root.barIdentity, direction)
    return false
  }

  function runTq(args, closeAfter) {
    if (busy) return
    busy = true
    closeOnSuccess = closeAfter
    feedback = ""
    actionProc.command = [root.tqPath].concat(args)
    actionProc.running = true
  }

  function capture() {
    var f = panel.loadedContent ? panel.loadedContent.captureField : null
    if (!f) return
    var line = f.text.trim()
    if (!line) { root.close(); return }
    runTq(["add", line], false)
  }

  Process {
    id: actionProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var out = String(text || "").trim()
        if (out) root.feedback = out.split("\n")[0]
      }
    }
    stderr: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var err = String(text || "").trim()
        if (err) root.feedback = err
      }
    }
    onExited: function(exitCode) {
      root.busy = false
      if (root.hostWidget) root.hostWidget.refreshStatus()
      if (exitCode === 0) {
        var f = panel.loadedContent ? panel.loadedContent.captureField : null
        if (f) { f.text = ""; f.forceActiveFocus() }
      }
      if (exitCode === 0 && root.closeOnSuccess) root.close()
      else if (exitCode !== 0 && !root.feedback)
        root.feedback = strings.t("error") + " (" + exitCode + ")"
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.barIdentity
    bar: root.bar
    open: root.opened
    centerOnBar: false
    focusTarget: panel.loadedContent
    contentWidth: panel.fittedContentWidth(Style.space(520))
    contentHeight: panel.fittedContentHeight(panel.loadedContentHeight)

    content: PanelKeyCatcher {
      id: keyCatcher
      property alias captureField: captureField
      implicitHeight: column.implicitHeight
      anchors.fill: parent
      blocked: true
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }

      Column {
        id: column
        width: parent.width
        spacing: Style.space(10)

        TextField {
          id: captureField
          width: parent.width
          placeholderText: strings.t("placeholder")
          foreground: root.bar ? root.bar.foreground : Commons.Color.foreground
          font.family: root.bar ? root.bar.fontFamily : Style.font.family
          enabled: !root.busy
          Keys.onPressed: function(event) {
            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
              root.capture()
              event.accepted = true
            } else if (event.key === Qt.Key_Escape) {
              root.close()
              event.accepted = true
            }
          }
        }

        Text {
          textFormat: Text.PlainText
          width: parent.width
          wrapMode: Text.Wrap
          text: root.feedback || strings.t("hint")
          color: Qt.darker(root.bar ? root.bar.foreground : Commons.Color.foreground, 1.4)
          font.family: root.bar ? root.bar.fontFamily : Style.font.family
          font.pixelSize: Style.font.bodySmall
        }

        PanelSeparator {}

        Text {
          textFormat: Text.PlainText
          width: parent.width
          wrapMode: Text.Wrap
          visible: root.activeTask !== null
          text: root.activeTask
            ? strings.t("active") + ": " + root.ancestryText(root.activeTask) +
              (root.purposeText(root.activeTask) ? "\n  " + root.purposeText(root.activeTask) : "")
            : ""
          color: root.bar ? root.bar.foreground : Commons.Color.foreground
          font.family: root.bar ? root.bar.fontFamily : Style.font.family
          font.pixelSize: Style.font.body
        }

        Text {
          textFormat: Text.PlainText
          width: parent.width
          wrapMode: Text.Wrap
          text: root.nextTask
            ? strings.t("next") + ": " + root.ancestryText(root.nextTask) +
              (root.purposeText(root.nextTask) ? "\n  " + root.purposeText(root.nextTask) : "")
            : strings.t("none")
          color: root.bar ? root.bar.foreground : Commons.Color.foreground
          font.family: root.bar ? root.bar.fontFamily : Style.font.family
          font.pixelSize: Style.font.body
        }

        Text {
          textFormat: Text.PlainText
          width: parent.width
          wrapMode: Text.Wrap
          visible: root.statusData && root.statusData.recent_ideas && root.statusData.recent_ideas.length > 0
          text: {
            if (!root.statusData || !root.statusData.recent_ideas) return ""
            var lines = ["Inbox (" + root.statusData.counts.ideas + "):"]
            for (var i = 0; i < root.statusData.recent_ideas.length; i++)
              lines.push("  ? " + root.statusData.recent_ideas[i].description)
            return lines.join("\n")
          }
          color: Qt.darker(root.bar ? root.bar.foreground : Commons.Color.foreground, 1.25)
          font.family: root.bar ? root.bar.fontFamily : Style.font.family
          font.pixelSize: Style.font.bodySmall
        }

        Row {
          spacing: Style.space(8)

          Button {
            text: strings.t("startNext")
            bordered: true
            visible: root.nextTask !== null
            enabled: !root.busy
            onClicked: root.runTq(["start", root.nextTask.uuid], true)
          }

          Button {
            text: strings.t("doneActive")
            bordered: true
            visible: root.activeTask !== null
            enabled: !root.busy
            onClicked: root.runTq(["done", root.activeTask.uuid], false)
          }

          Button {
            text: strings.t("stopActive")
            bordered: true
            visible: root.activeTask !== null
            enabled: !root.busy
            onClicked: root.runTq(["stop", root.activeTask.uuid], false)
          }
        }
      }
    }
  }
}
