import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Bar label = active task (else next task, else a check glyph).
// Click or Super+N (IPC toggle) opens the capture panel.
// State comes from `tq status` (argv array, no shell). Refresh happens
// on open/close, after panel actions, and on a 30s timer that runs
// only while a task is active (elapsed display) — idle = no processes.
BarWidget {
  id: root
  moduleName: "rubait.task"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property string home: Quickshell.env("HOME") || ""
  readonly property string tqPath: setting("tqPath", home + "/.local/bin/tq")
  property var statusData: null
  property string statusError: ""

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  readonly property var activeTask: statusData && statusData.active && statusData.active.length > 0
    ? statusData.active[0] : null
  readonly property var nextTask: statusData ? statusData.next : null

  function truncate(s, n) {
    s = String(s || "")
    return s.length > n ? s.slice(0, n - 1) + "…" : s
  }

  function elapsedLabel(sec) {
    if (sec === null || sec === undefined) return ""
    var m = Math.floor(sec / 60)
    return m < 60 ? m + "m" : Math.floor(m / 60) + "h" + (m % 60) + "m"
  }

  readonly property string label: {
    if (statusError) return "⚠ task"
    if (activeTask) return "▶ " + truncate(activeTask.description, 26) +
      (activeTask.elapsed_sec !== null ? " " + elapsedLabel(activeTask.elapsed_sec) : "")
    if (nextTask) return "○ " + truncate(nextTask.description, 26)
    if (statusData && statusData.counts && statusData.counts.ideas > 0)
      return "? " + statusData.counts.ideas
    return "✓"
  }

  function refreshStatus() {
    if (!statusProc.running) statusProc.running = true
  }

  Process {
    id: statusProc
    command: [root.tqPath, "status"]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        try {
          root.statusData = JSON.parse(String(text || "{}"))
          root.statusError = ""
        } catch (e) {
          root.statusError = String(e)
        }
      }
    }
    stderr: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var err = String(text || "").trim()
        if (err) root.statusError = err
      }
    }
  }

  Timer {
    interval: 30000
    repeat: true
    running: root.activeTask !== null
    onTriggered: root.refreshStatus()
  }

  Component.onCompleted: refreshStatus()

  // ---- Panel host contract (shell toggle routing) ----
  readonly property bool opened: panelLoader.item ? panelLoader.item.opened === true : false
  readonly property bool popoutSwitchClosing: panelLoader.item ? panelLoader.item.popoutSwitchClosing === true : false
  readonly property real openPanelIndicatorWidth: button.labelWidth

  function open() { if (panelLoader.item) panelLoader.item.open() }
  function close() { if (panelLoader.item) panelLoader.item.close() }
  function togglePanel() { if (panelLoader.item) panelLoader.item.toggle() }
  function closeForPopoutSwitch() { if (panelLoader.item) panelLoader.item.closeForPopoutSwitch() }

  function injectPanel() {
    var target = panelLoader.item
    if (!target) return
    if ("bar" in target) target.bar = root.bar
    if ("settings" in target) target.settings = root.settings
    if ("anchorItem" in target) target.anchorItem = button
    if ("hostWidget" in target) target.hostWidget = root
  }

  onBarChanged: injectPanel()
  onSettingsChanged: injectPanel()

  Loader {
    id: panelLoader
    active: true
    source: Qt.resolvedUrl("Panel.qml")
    visible: false
    onLoaded: {
      root.injectPanel()
      Qt.callLater(root.injectPanel)
    }
  }

  ShellIpc {
    target: "rubait.task"
    function open(): void { root.open() }
    function close(): void { root.close() }
    function show(): void { root.open() }
    function hide(): void { root.close() }
    function toggle(): void { root.togglePanel() }
    function refresh(): void { root.refreshStatus() }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.vertical ? "✓" : root.label
    active: root.activeTask !== null
    tooltipText: strings.t("tooltip")
    onPressed: function(mouseButton) { root.togglePanel() }
  }
}
