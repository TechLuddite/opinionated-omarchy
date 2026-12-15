import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Material
import QtQuick.Layouts

ApplicationWindow {
    id: win
    width: 1120
    height: 720
    minimumWidth: 620
    minimumHeight: 480
    visible: true
    title: qsTr("Opinionated")
    color: theme.background

    Material.theme: theme.light ? Material.Light : Material.Dark
    Material.accent: theme.accent
    Material.background: theme.background
    Material.foreground: theme.foreground

    readonly property bool rightToLeft: Qt.application.layoutDirection === Qt.RightToLeft
    readonly property bool compactWidth: win.width < 840
    readonly property color surfaceColor: theme.colors.lighter_background || theme.background
    readonly property color borderColor: theme.colors.selection || theme.foreground
    readonly property color mutedColor: theme.colors.muted || theme.colors.dark_foreground || theme.foreground
    readonly property color dangerColor: theme.colors.red || "#e06c75"
    readonly property color warnColor: theme.colors.yellow || "#e5c07b"
    readonly property color okColor: theme.colors.green || theme.accent
    readonly property color infoColor: theme.colors.cyan || theme.colors.blue || theme.accent

    // 0 = Upstream (RO), 1 = Local (RW), 2 = Maintenance & Packs
    property int mode: initialTab === "local" ? 1 : (initialTab === "maintenance" ? 2 : 0)
    property bool compactDetailOpen: false

    // Local editor form state
    property bool localEditingNew: false
    property string editId: ""
    property string editKind: "override"
    property string editTitle: ""
    property string editSummary: ""
    property string editBody: ""
    property string editTags: ""
    property string editSupersedes: ""
    property string editSourceSlug: ""
    property string editRelation: ""
    property bool editDirty: false

    readonly property bool typing: helpPopup.opened
        || addPackDialog.opened
        || deleteConfirmDialog.opened
        || (activeFocusItem instanceof TextInput)
        || (activeFocusItem instanceof TextEdit)

    function loadLocalEditorFromSelection() {
        var sel = backend.selectedLocal
        localEditingNew = false
        if (!sel || !sel.id) {
            editId = ""
            editKind = "override"
            editTitle = ""
            editSummary = ""
            editBody = ""
            editTags = ""
            editSupersedes = ""
            editSourceSlug = ""
            editRelation = ""
            editDirty = false
            return
        }
        editId = sel.id || ""
        editKind = sel.kind || "logbook"
        editTitle = sel.title || ""
        editSummary = sel.summary || ""
        editBody = sel.body || ""
        editTags = sel.tags || ""
        editSupersedes = sel.supersedes || ""
        editSourceSlug = sel.sourceSlug || ""
        editRelation = sel.relation || ""
        editDirty = false
    }

    function startNewLocalEntry(draft) {
        localEditingNew = true
        editId = draft ? (draft.id || "") : ""
        editKind = draft ? (draft.kind || "logbook") : "logbook"
        editTitle = draft ? (draft.title || "") : ""
        editSummary = draft ? (draft.summary || "") : ""
        editBody = draft ? (draft.body || "") : ""
        editTags = draft ? (draft.tags || "") : ""
        editSupersedes = draft ? (draft.supersedes || "") : ""
        editSourceSlug = draft ? (draft.sourceSlug || "") : ""
        editRelation = draft ? (draft.relation || "") : ""
        editDirty = true
        win.mode = 1
        win.compactDetailOpen = true
        localTitleField.forceActiveFocus()
    }

    function startFromUpstream(draftMode) {
        var draft = backend.draftFromUpstream(backend.selectedUpstreamId, draftMode)
        if (draft && draft.title)
            startNewLocalEntry(draft)
    }

    function saveCurrentLocal() {
        if (editTitle.trim() === "" || editBody.trim() === "")
            return
        var savedId = backend.saveLocalEntry(
            editId, editKind, editTitle, editSummary, editBody,
            editTags, editSupersedes, editSourceSlug, editRelation
        )
        if (savedId !== "") {
            localEditingNew = false
            editId = savedId
            editDirty = false
        }
    }

    function healthColor(health) {
        if (health === "healthy")
            return win.okColor
        if (health === "update-available" || health === "rebuild-needed")
            return theme.accent
        return win.dangerColor
    }

    function auditDotColor(itemData) {
        if (!itemData)
            return win.mutedColor
        if (itemData.hasDanger)
            return win.dangerColor
        if (itemData.auditStatus === "corrected")
            return win.infoColor
        if (itemData.auditStatus === "unaudited" || itemData.auditStatus === "gapfill-unaudited")
            return win.warnColor
        return win.okColor
    }

    Connections {
        target: backend
        function onSelectedLocalChanged() {
            if (!win.localEditingNew)
                win.loadLocalEditorFromSelection()
        }
        function onActivePackChanged() {
            win.localEditingNew = false
            win.loadLocalEditorFromSelection()
        }
    }

    Component.onCompleted: loadLocalEditorFromSelection()

    // Keyboard shortcuts
    Shortcut { sequence: "1"; enabled: !win.typing; onActivated: { win.mode = 0; win.compactDetailOpen = false } }
    Shortcut { sequence: "2"; enabled: !win.typing; onActivated: { win.mode = 1; win.compactDetailOpen = false } }
    Shortcut { sequence: "3"; enabled: !win.typing; onActivated: { win.mode = 2; win.compactDetailOpen = false } }
    Shortcut {
        sequence: "/"
        enabled: !win.typing && win.mode < 2
        onActivated: {
            if (win.mode === 0)
                upstreamSearchField.forceActiveFocus()
            else if (win.mode === 1)
                localSearchField.forceActiveFocus()
        }
    }
    Shortcut {
        sequence: "Ctrl+K"
        enabled: win.mode < 2
        onActivated: {
            if (win.mode === 0)
                upstreamSearchField.forceActiveFocus()
            else if (win.mode === 1)
                localSearchField.forceActiveFocus()
        }
    }
    Shortcut { sequence: "Ctrl+N"; onActivated: win.startNewLocalEntry(null) }
    Shortcut { sequence: "Ctrl+S"; enabled: win.mode === 1; onActivated: win.saveCurrentLocal() }
    Shortcut {
        sequence: "Up"
        enabled: !win.typing && win.mode < 2
        onActivated: {
            if (win.mode === 0 && upstreamList.count > 0) {
                upstreamList.decrementCurrentIndex()
                if (upstreamList.currentIndex >= 0)
                    backend.selectUpstream(backend.upstreamItems[upstreamList.currentIndex].id)
            } else if (win.mode === 1 && localList.count > 0) {
                localList.decrementCurrentIndex()
                if (localList.currentIndex >= 0)
                    backend.selectLocal(backend.localItems[localList.currentIndex].id)
            }
        }
    }
    Shortcut {
        sequence: "Down"
        enabled: !win.typing && win.mode < 2
        onActivated: {
            if (win.mode === 0 && upstreamList.count > 0) {
                upstreamList.incrementCurrentIndex()
                if (upstreamList.currentIndex >= 0)
                    backend.selectUpstream(backend.upstreamItems[upstreamList.currentIndex].id)
            } else if (win.mode === 1 && localList.count > 0) {
                localList.incrementCurrentIndex()
                if (localList.currentIndex >= 0)
                    backend.selectLocal(backend.localItems[localList.currentIndex].id)
            }
        }
    }
    Shortcut { sequence: "?"; enabled: !win.typing; onActivated: helpPopup.open() }
    Shortcut { sequence: "F1"; onActivated: helpPopup.open() }
    Shortcut { sequence: "Escape"; enabled: win.compactDetailOpen && !win.typing; onActivated: win.compactDetailOpen = false }
    Shortcut { sequence: "Q"; enabled: !win.typing; onActivated: Qt.quit() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: win.rightToLeft
        LayoutMirroring.childrenInherit: true

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            // Top toolbar modeled on Odin2-Portal-Hardware's clean responsive header
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: headerCol.implicitHeight + 20
                color: win.surfaceColor

                ColumnLayout {
                    id: headerCol
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    anchors.rightMargin: 16
                    anchors.topMargin: 10
                    anchors.bottomMargin: 10
                    spacing: 8

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 12

                        // Title, pack selector, and concise live health subtitle
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            spacing: 2

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8

                                Label {
                                    text: qsTr("Opinionated")
                                    textFormat: Text.PlainText
                                    font.pixelSize: 18
                                    font.bold: true
                                    color: theme.foreground
                                }

                                Rectangle {
                                    Layout.preferredWidth: 8
                                    Layout.preferredHeight: 8
                                    radius: 4
                                    color: win.healthColor(backend.packStatus.health || "healthy")
                                }

                                ComboBox {
                                    id: packSelector
                                    objectName: "packSelector"
                                    visible: backend.packs.length > 1
                                    Layout.preferredWidth: 160
                                    implicitHeight: 30
                                    model: backend.packs
                                    textRole: "name"
                                    currentIndex: {
                                        for (let i = 0; i < backend.packs.length; ++i) {
                                            if (backend.packs[i].id === backend.activePackId)
                                                return i
                                        }
                                        return 0
                                    }
                                    onActivated: function(idx) {
                                        if (idx >= 0 && idx < backend.packs.length)
                                            backend.selectPack(backend.packs[idx].id)
                                    }
                                }

                                Rectangle {
                                    visible: backend.packs.length <= 1 && backend.activePackName !== ""
                                    radius: Math.min(4, theme.radius)
                                    color: "transparent"
                                    border.color: win.borderColor
                                    border.width: 1
                                    implicitWidth: singlePackLabel.implicitWidth + 14
                                    implicitHeight: 22

                                    Label {
                                        id: singlePackLabel
                                        anchors.centerIn: parent
                                        text: backend.activePackName
                                        textFormat: Text.PlainText
                                        font.pixelSize: 11
                                        color: win.mutedColor
                                    }
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                font.pixelSize: 12
                                color: win.mutedColor
                                text: {
                                    var st = backend.packStatus
                                    if (!st || !st.upstreamExists)
                                        return qsTr("No active upstream database loaded")
                                    return qsTr("%1 upstream · %2 local · %3")
                                        .arg(st.corpusCount || 0)
                                        .arg(st.localActiveTotal || 0)
                                        .arg(st.health || "healthy")
                                }
                            }
                        }

                        // Segmented 3-mode switcher
                        RowLayout {
                            spacing: 4

                            Repeater {
                                model: [
                                    { idx: 0, obj: "tabUpstream", label: qsTr("Upstream (RO)") },
                                    { idx: 1, obj: "tabLocal", label: qsTr("Local (RW)") },
                                    { idx: 2, obj: "tabMaintenance", label: qsTr("Maintenance") }
                                ]

                                delegate: Button {
                                    required property var modelData
                                    objectName: modelData.obj
                                    highlighted: win.mode === modelData.idx
                                    flat: win.mode !== modelData.idx
                                    Material.roundedScale: theme.radius
                                    onClicked: {
                                        win.mode = modelData.idx
                                        win.compactDetailOpen = false
                                    }
                                    contentItem: Label {
                                        text: modelData.label
                                        textFormat: Text.PlainText
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                        font.bold: win.mode === modelData.idx
                                        color: win.mode === modelData.idx ? theme.accentForeground : theme.foreground
                                    }
                                }
                            }

                            ToolButton {
                                objectName: "helpButton"
                                text: "?"
                                Material.roundedScale: theme.radius
                                onClicked: helpPopup.open()
                            }
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: win.borderColor
                opacity: 0.6
            }

            // Main content stack
            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: win.mode

                // ==================== MODE 0: UPSTREAM (READ-ONLY) ====================
                Item {
                    RowLayout {
                        anchors.fill: parent
                        spacing: 0

                        // Left upstream list pane
                        Rectangle {
                            visible: !win.compactWidth || !win.compactDetailOpen
                            Layout.preferredWidth: win.compactWidth ? win.width : 340
                            Layout.fillWidth: win.compactWidth
                            Layout.fillHeight: true
                            color: win.surfaceColor

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 10
                                spacing: 8

                                TextField {
                                    id: upstreamSearchField
                                    objectName: "upstreamSearch"
                                    Layout.fillWidth: true
                                    placeholderText: qsTr("Search upstream (FTS5)...")
                                    text: backend.upstreamSearch
                                    onTextChanged: backend.upstreamSearch = text
                                }

                                // Source section buttons (Corpus / Skills / Assets)
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 4

                                    Button {
                                        Layout.fillWidth: true
                                        visible: backend.hasProblems
                                        highlighted: backend.upstreamSection === "corpus"
                                        flat: backend.upstreamSection !== "corpus"
                                        Material.roundedScale: theme.radius
                                        onClicked: backend.upstreamSection = "corpus"
                                        contentItem: Label {
                                            text: qsTr("Corpus")
                                            textFormat: Text.PlainText
                                            horizontalAlignment: Text.AlignHCenter
                                            color: backend.upstreamSection === "corpus" ? theme.accentForeground : theme.foreground
                                        }
                                    }
                                    Button {
                                        Layout.fillWidth: true
                                        visible: backend.hasSkills
                                        highlighted: backend.upstreamSection === "skills"
                                        flat: backend.upstreamSection !== "skills"
                                        Material.roundedScale: theme.radius
                                        onClicked: backend.upstreamSection = "skills"
                                        contentItem: Label {
                                            text: qsTr("Skills")
                                            textFormat: Text.PlainText
                                            horizontalAlignment: Text.AlignHCenter
                                            color: backend.upstreamSection === "skills" ? theme.accentForeground : theme.foreground
                                        }
                                    }
                                    Button {
                                        Layout.fillWidth: true
                                        visible: backend.hasAssets
                                        highlighted: backend.upstreamSection === "assets"
                                        flat: backend.upstreamSection !== "assets"
                                        Material.roundedScale: theme.radius
                                        onClicked: backend.upstreamSection = "assets"
                                        contentItem: Label {
                                            text: qsTr("Assets")
                                            textFormat: Text.PlainText
                                            horizontalAlignment: Text.AlignHCenter
                                            color: backend.upstreamSection === "assets" ? theme.accentForeground : theme.foreground
                                        }
                                    }
                                }

                                // Corpus category + provenance filters
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: backend.upstreamSection === "corpus" && backend.hasProblems
                                    spacing: 6

                                    ComboBox {
                                        Layout.fillWidth: true
                                        model: backend.upstreamCategories
                                        textRole: "label"
                                        currentIndex: {
                                            for (let i = 0; i < backend.upstreamCategories.length; ++i) {
                                                if (backend.upstreamCategories[i].key === backend.upstreamCategory)
                                                    return i
                                            }
                                            return 0
                                        }
                                        onActivated: function(idx) {
                                            if (idx >= 0 && idx < backend.upstreamCategories.length)
                                                backend.upstreamCategory = backend.upstreamCategories[idx].key
                                        }
                                    }

                                    ComboBox {
                                        Layout.preferredWidth: 138
                                        model: [
                                            { key: "", label: qsTr("All status") },
                                            { key: "ok", label: qsTr("Audited ok") },
                                            { key: "corrected", label: qsTr("Corrected") },
                                            { key: "danger", label: qsTr("Danger") },
                                            { key: "unaudited", label: qsTr("Unaudited") }
                                        ]
                                        textRole: "label"
                                        onActivated: function(idx) {
                                            backend.upstreamStatusFilter = model[idx].key
                                        }
                                    }
                                }

                                Label {
                                    Layout.fillWidth: true
                                    textFormat: Text.PlainText
                                    font.pixelSize: 11
                                    color: win.mutedColor
                                    text: qsTr("Showing %1 of %2").arg(backend.upstreamItems.length).arg(backend.upstreamTotalCount)
                                }

                                Item {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true

                                    ListView {
                                        id: upstreamList
                                        objectName: "upstreamList"
                                        anchors.fill: parent
                                        clip: true
                                        spacing: 3
                                        model: backend.upstreamItems
                                        delegate: Rectangle {
                                            required property int index
                                            required property var modelData
                                            width: ListView.view.width
                                            height: 54
                                            radius: Math.min(4, theme.radius)
                                            color: modelData.id === backend.selectedUpstreamId ? win.borderColor : "transparent"

                                            RowLayout {
                                                anchors.fill: parent
                                                anchors.leftMargin: 10
                                                anchors.rightMargin: 10
                                                spacing: 8

                                                Rectangle {
                                                    Layout.preferredWidth: 8
                                                    Layout.preferredHeight: 8
                                                    radius: 4
                                                    color: win.auditDotColor(modelData)
                                                }

                                                ColumnLayout {
                                                    Layout.fillWidth: true
                                                    Layout.minimumWidth: 0
                                                    spacing: 2

                                                    Label {
                                                        Layout.fillWidth: true
                                                        text: modelData.title || ""
                                                        textFormat: Text.PlainText
                                                        elide: Text.ElideRight
                                                        font.pixelSize: 13
                                                        color: theme.foreground
                                                    }
                                                    Label {
                                                        Layout.fillWidth: true
                                                        text: (modelData.subtitle || "")
                                                            + (modelData.severity ? " · " + modelData.severity : "")
                                                            + (modelData.hasLocalLink ? " · " + qsTr("linked") : "")
                                                        textFormat: Text.PlainText
                                                        elide: Text.ElideRight
                                                        font.pixelSize: 11
                                                        color: win.mutedColor
                                                    }
                                                }
                                            }

                                            MouseArea {
                                                anchors.fill: parent
                                                onClicked: {
                                                    upstreamList.currentIndex = index
                                                    backend.selectUpstream(modelData.id)
                                                    if (win.compactWidth)
                                                        win.compactDetailOpen = true
                                                }
                                            }
                                        }
                                    }

                                    Label {
                                        anchors.centerIn: parent
                                        visible: upstreamList.count === 0
                                        text: qsTr("No matching upstream records")
                                        textFormat: Text.PlainText
                                        color: win.mutedColor
                                    }
                                }
                            }
                        }

                        Rectangle {
                            visible: !win.compactWidth
                            Layout.preferredWidth: 1
                            Layout.fillHeight: true
                            color: win.borderColor
                            opacity: 0.5
                        }

                        // Right upstream detail pane (read-only + create linked override/clone/note)
                        Item {
                            visible: !win.compactWidth || win.compactDetailOpen
                            Layout.fillWidth: true
                            Layout.fillHeight: true

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 12

                                // Action strip
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    visible: !!backend.selectedUpstream.id

                                    Button {
                                        visible: win.compactWidth
                                        flat: true
                                        Material.roundedScale: theme.radius
                                        text: qsTr("Back")
                                        onClicked: win.compactDetailOpen = false
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        text: backend.selectedUpstream.slug || ""
                                        textFormat: Text.PlainText
                                        elide: Text.ElideRight
                                        font.pixelSize: 12
                                        color: win.mutedColor
                                    }

                                    Button {
                                        objectName: "createOverrideBtn"
                                        visible: backend.selectedUpstream.kind !== "asset"
                                        highlighted: true
                                        Material.roundedScale: theme.radius
                                        onClicked: win.startFromUpstream("override")
                                        contentItem: Label {
                                            text: qsTr("Override")
                                            textFormat: Text.PlainText
                                            horizontalAlignment: Text.AlignHCenter
                                            color: theme.accentForeground
                                        }
                                    }
                                    Button {
                                        objectName: "cloneLocalBtn"
                                        visible: backend.selectedUpstream.kind !== "asset"
                                        Material.roundedScale: theme.radius
                                        onClicked: win.startFromUpstream("clone")
                                        contentItem: Label {
                                            text: qsTr("Clone")
                                            textFormat: Text.PlainText
                                            horizontalAlignment: Text.AlignHCenter
                                            color: theme.foreground
                                        }
                                    }
                                    Button {
                                        objectName: "addNoteBtn"
                                        visible: backend.selectedUpstream.kind !== "asset"
                                        Material.roundedScale: theme.radius
                                        onClicked: win.startFromUpstream("note")
                                        contentItem: Label {
                                            text: qsTr("Add Note")
                                            textFormat: Text.PlainText
                                            horizontalAlignment: Text.AlignHCenter
                                            color: theme.foreground
                                        }
                                    }
                                }

                                Flickable {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    contentWidth: width
                                    contentHeight: upDetailCol.implicitHeight
                                    clip: true
                                    visible: !!backend.selectedUpstream.id
                                    ScrollBar.vertical: ScrollBar {}

                                    ColumnLayout {
                                        id: upDetailCol
                                        width: parent.width
                                        spacing: 12

                                        Label {
                                            objectName: "upstreamDetailTitle"
                                            Layout.fillWidth: true
                                            text: backend.selectedUpstream.title || ""
                                            textFormat: Text.PlainText
                                            wrapMode: Text.Wrap
                                            font.pixelSize: 22
                                            font.bold: true
                                            color: theme.foreground
                                        }

                                        // Metadata & provenance strip
                                        Flow {
                                            Layout.fillWidth: true
                                            spacing: 6
                                            visible: backend.selectedUpstream.kind === "corpus"

                                            Repeater {
                                                model: {
                                                    var d = backend.selectedUpstream
                                                    var pills = []
                                                    if (d.auditStatus) pills.push("audit: " + d.auditStatus)
                                                    if (d.severity) pills.push(d.severity)
                                                    if (d.category) pills.push(d.category)
                                                    if (d.checkedAgainst) pills.push("checked: " + d.checkedAgainst)
                                                    return pills
                                                }
                                                delegate: Rectangle {
                                                    required property string modelData
                                                    radius: Math.min(4, theme.radius)
                                                    color: win.surfaceColor
                                                    border.color: win.borderColor
                                                    implicitWidth: pillLbl.implicitWidth + 14
                                                    implicitHeight: 24
                                                    Label {
                                                        id: pillLbl
                                                        anchors.centerIn: parent
                                                        text: modelData
                                                        textFormat: Text.PlainText
                                                        font.pixelSize: 11
                                                        color: theme.foreground
                                                    }
                                                }
                                            }
                                        }

                                        // Danger callout
                                        Rectangle {
                                            Layout.fillWidth: true
                                            visible: !!(backend.selectedUpstream.danger && backend.selectedUpstream.danger !== "")
                                            radius: Math.min(6, theme.radius)
                                            color: win.surfaceColor
                                            border.color: win.dangerColor
                                            border.width: 1.5
                                            implicitHeight: dangerCol.implicitHeight + 18

                                            ColumnLayout {
                                                id: dangerCol
                                                anchors.fill: parent
                                                anchors.margins: 10
                                                spacing: 4
                                                Label {
                                                    text: qsTr("DANGER")
                                                    textFormat: Text.PlainText
                                                    font.pixelSize: 11
                                                    font.bold: true
                                                    color: win.dangerColor
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: backend.selectedUpstream.danger || ""
                                                    textFormat: Text.PlainText
                                                    wrapMode: Text.Wrap
                                                    color: theme.foreground
                                                }
                                            }
                                        }

                                        // Linked local entries strip
                                        Rectangle {
                                            Layout.fillWidth: true
                                            visible: backend.selectedUpstream.linkedLocal && backend.selectedUpstream.linkedLocal.length > 0
                                            radius: Math.min(6, theme.radius)
                                            color: win.surfaceColor
                                            border.color: theme.accent
                                            border.width: 1
                                            implicitHeight: linkedCol.implicitHeight + 16

                                            ColumnLayout {
                                                id: linkedCol
                                                anchors.fill: parent
                                                anchors.margins: 10
                                                spacing: 6
                                                Label {
                                                    text: qsTr("Linked Local Entries")
                                                    textFormat: Text.PlainText
                                                    font.pixelSize: 11
                                                    font.bold: true
                                                    color: theme.accent
                                                }
                                                Flow {
                                                    Layout.fillWidth: true
                                                    spacing: 6
                                                    Repeater {
                                                        model: backend.selectedUpstream.linkedLocal || []
                                                        delegate: Button {
                                                            required property var modelData
                                                            Material.roundedScale: theme.radius
                                                            onClicked: {
                                                                backend.selectLocal(modelData.id)
                                                                win.loadLocalEditorFromSelection()
                                                                win.mode = 1
                                                                win.compactDetailOpen = true
                                                            }
                                                            contentItem: Label {
                                                                text: "[" + (modelData.relation || modelData.kind) + "] " + modelData.title
                                                                textFormat: Text.PlainText
                                                                font.pixelSize: 12
                                                                color: theme.foreground
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }

                                        // Corpus sections
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            visible: backend.selectedUpstream.kind === "corpus"
                                            spacing: 10

                                            Label {
                                                text: qsTr("SYMPTOM")
                                                textFormat: Text.PlainText
                                                font.pixelSize: 11
                                                font.bold: true
                                                color: win.mutedColor
                                            }
                                            Label {
                                                Layout.fillWidth: true
                                                text: backend.selectedUpstream.symptom || ""
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                color: theme.foreground
                                            }

                                            Label {
                                                visible: !!(backend.selectedUpstream.cause && backend.selectedUpstream.cause !== "")
                                                text: qsTr("CAUSE")
                                                textFormat: Text.PlainText
                                                font.pixelSize: 11
                                                font.bold: true
                                                color: win.mutedColor
                                            }
                                            Label {
                                                visible: !!(backend.selectedUpstream.cause && backend.selectedUpstream.cause !== "")
                                                Layout.fillWidth: true
                                                text: backend.selectedUpstream.cause || ""
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                color: theme.foreground
                                            }

                                            Label {
                                                visible: !!(backend.selectedUpstream.auditNote && backend.selectedUpstream.auditNote !== "")
                                                text: qsTr("AUDIT NOTE")
                                                textFormat: Text.PlainText
                                                font.pixelSize: 11
                                                font.bold: true
                                                color: win.infoColor
                                            }
                                            Label {
                                                visible: !!(backend.selectedUpstream.auditNote && backend.selectedUpstream.auditNote !== "")
                                                Layout.fillWidth: true
                                                text: backend.selectedUpstream.auditNote || ""
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                color: theme.foreground
                                            }

                                            Label {
                                                text: qsTr("FIX")
                                                textFormat: Text.PlainText
                                                font.pixelSize: 11
                                                font.bold: true
                                                color: win.okColor
                                            }
                                            Rectangle {
                                                Layout.fillWidth: true
                                                radius: Math.min(6, theme.radius)
                                                color: win.surfaceColor
                                                border.color: win.borderColor
                                                implicitHeight: fixText.implicitHeight + 20
                                                TextEdit {
                                                    id: fixText
                                                    anchors.fill: parent
                                                    anchors.margins: 10
                                                    readOnly: true
                                                    selectByMouse: true
                                                    wrapMode: TextEdit.Wrap
                                                    textFormat: TextEdit.PlainText
                                                    text: backend.selectedUpstream.fix || ""
                                                    color: theme.foreground
                                                    font.family: "monospace"
                                                }
                                            }

                                            Label {
                                                visible: !!(backend.selectedUpstream.verify && backend.selectedUpstream.verify !== "")
                                                text: qsTr("VERIFY")
                                                textFormat: Text.PlainText
                                                font.pixelSize: 11
                                                font.bold: true
                                                color: win.mutedColor
                                            }
                                            Label {
                                                visible: !!(backend.selectedUpstream.verify && backend.selectedUpstream.verify !== "")
                                                Layout.fillWidth: true
                                                text: backend.selectedUpstream.verify || ""
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                color: theme.foreground
                                            }
                                        }

                                        // Skill doc or Asset body
                                        Rectangle {
                                            Layout.fillWidth: true
                                            visible: backend.selectedUpstream.kind === "skill" || backend.selectedUpstream.kind === "asset"
                                            radius: Math.min(6, theme.radius)
                                            color: win.surfaceColor
                                            border.color: win.borderColor
                                            implicitHeight: bodyPreview.implicitHeight + 20

                                            TextEdit {
                                                id: bodyPreview
                                                anchors.fill: parent
                                                anchors.margins: 10
                                                readOnly: true
                                                selectByMouse: true
                                                wrapMode: TextEdit.Wrap
                                                textFormat: TextEdit.PlainText
                                                text: backend.selectedUpstream.body || ""
                                                color: theme.foreground
                                                font.family: "monospace"
                                            }
                                        }
                                    }
                                }

                                Label {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    visible: !backend.selectedUpstream.id
                                    horizontalAlignment: Text.AlignHCenter
                                    verticalAlignment: Text.AlignVCenter
                                    text: qsTr("Select an upstream record to inspect")
                                    textFormat: Text.PlainText
                                    color: win.mutedColor
                                }
                            }
                        }
                    }
                }

                // ==================== MODE 1: LOCAL (READ-WRITE SQLITE) ====================
                Item {
                    RowLayout {
                        anchors.fill: parent
                        spacing: 0

                        // Left local list pane
                        Rectangle {
                            visible: !win.compactWidth || !win.compactDetailOpen
                            Layout.preferredWidth: win.compactWidth ? win.width : 330
                            Layout.fillWidth: win.compactWidth
                            Layout.fillHeight: true
                            color: win.surfaceColor

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 10
                                spacing: 8

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6

                                    TextField {
                                        id: localSearchField
                                        objectName: "localSearch"
                                        Layout.fillWidth: true
                                        placeholderText: qsTr("Search local.db...")
                                        text: backend.localSearch
                                        onTextChanged: backend.localSearch = text
                                    }

                                    Button {
                                        objectName: "newLocalBtn"
                                        highlighted: true
                                        Material.roundedScale: theme.radius
                                        onClicked: win.startNewLocalEntry(null)
                                        contentItem: Label {
                                            text: qsTr("+ New")
                                            textFormat: Text.PlainText
                                            horizontalAlignment: Text.AlignHCenter
                                            color: theme.accentForeground
                                        }
                                    }
                                }

                                Flow {
                                    Layout.fillWidth: true
                                    spacing: 2

                                    Repeater {
                                        model: [
                                            { key: "all", label: qsTr("All") },
                                            { key: "override", label: qsTr("Overrides") },
                                            { key: "logbook", label: qsTr("Logbook") },
                                            { key: "device", label: qsTr("Device") },
                                            { key: "archived", label: qsTr("Archived") }
                                        ]
                                        delegate: Button {
                                            required property var modelData
                                            highlighted: backend.localKindFilter === modelData.key
                                            flat: backend.localKindFilter !== modelData.key
                                            leftPadding: 8
                                            rightPadding: 8
                                            Material.roundedScale: theme.radius
                                            onClicked: backend.localKindFilter = modelData.key
                                            contentItem: Label {
                                                text: modelData.label
                                                textFormat: Text.PlainText
                                                font.pixelSize: 12
                                                color: backend.localKindFilter === modelData.key ? theme.accentForeground : theme.foreground
                                            }
                                        }
                                    }
                                }

                                Item {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true

                                    ListView {
                                        id: localList
                                        objectName: "localList"
                                        anchors.fill: parent
                                        clip: true
                                        spacing: 3
                                        model: backend.localItems
                                        delegate: Rectangle {
                                            required property int index
                                            required property var modelData
                                            width: ListView.view.width
                                            height: 54
                                            radius: Math.min(4, theme.radius)
                                            color: (!win.localEditingNew && modelData.id === backend.selectedLocalId) ? win.borderColor : "transparent"

                                            ColumnLayout {
                                                anchors.fill: parent
                                                anchors.leftMargin: 10
                                                anchors.rightMargin: 10
                                                anchors.topMargin: 6
                                                anchors.bottomMargin: 6
                                                spacing: 2

                                                Label {
                                                    Layout.fillWidth: true
                                                    text: modelData.title || ""
                                                    textFormat: Text.PlainText
                                                    elide: Text.ElideRight
                                                    font.pixelSize: 13
                                                    color: theme.foreground
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: modelData.kind
                                                        + (modelData.sourceSlug ? " -> " + modelData.sourceSlug : "")
                                                        + (modelData.updatedAt ? " · " + modelData.updatedAt.slice(0, 10) : "")
                                                    textFormat: Text.PlainText
                                                    elide: Text.ElideRight
                                                    font.pixelSize: 11
                                                    color: win.mutedColor
                                                }
                                            }

                                            MouseArea {
                                                anchors.fill: parent
                                                onClicked: {
                                                    localList.currentIndex = index
                                                    win.localEditingNew = false
                                                    backend.selectLocal(modelData.id)
                                                    win.loadLocalEditorFromSelection()
                                                    if (win.compactWidth)
                                                        win.compactDetailOpen = true
                                                }
                                            }
                                        }
                                    }

                                    Label {
                                        anchors.centerIn: parent
                                        visible: localList.count === 0
                                        text: qsTr("No local entries yet. Press Ctrl+N to create one.")
                                        textFormat: Text.PlainText
                                        wrapMode: Text.Wrap
                                        width: parent.width - 24
                                        horizontalAlignment: Text.AlignHCenter
                                        color: win.mutedColor
                                    }
                                }
                            }
                        }

                        Rectangle {
                            visible: !win.compactWidth
                            Layout.preferredWidth: 1
                            Layout.fillHeight: true
                            color: win.borderColor
                            opacity: 0.5
                        }

                        // Right local read/write editor pane
                        Item {
                            visible: !win.compactWidth || win.compactDetailOpen
                            Layout.fillWidth: true
                            Layout.fillHeight: true

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 18
                                spacing: 10

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8

                                    Button {
                                        visible: win.compactWidth
                                        flat: true
                                        Material.roundedScale: theme.radius
                                        text: qsTr("Back")
                                        onClicked: win.compactDetailOpen = false
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        textFormat: Text.PlainText
                                        font.pixelSize: 16
                                        font.bold: true
                                        color: theme.foreground
                                        text: win.localEditingNew
                                            ? qsTr("New Local Entry")
                                            : (win.editId !== "" ? "local:" + win.editId : qsTr("Local Editor"))
                                    }

                                    Button {
                                        id: saveLocalBtn
                                        objectName: "saveLocalBtn"
                                        highlighted: true
                                        enabled: win.editTitle.trim() !== "" && win.editBody.trim() !== ""
                                        Material.roundedScale: theme.radius
                                        onClicked: win.saveCurrentLocal()
                                        contentItem: Label {
                                            text: qsTr("Save")
                                            textFormat: Text.PlainText
                                            horizontalAlignment: Text.AlignHCenter
                                            color: saveLocalBtn.enabled ? theme.accentForeground : win.mutedColor
                                            opacity: saveLocalBtn.enabled ? 1.0 : 0.7
                                        }
                                    }
                                    Button {
                                        objectName: "archiveLocalBtn"
                                        visible: !win.localEditingNew && win.editId !== ""
                                        Material.roundedScale: theme.radius
                                        onClicked: backend.setLocalActive(win.editId, !(backend.selectedLocal.active === true))
                                        contentItem: Label {
                                            text: backend.selectedLocal.active === false ? qsTr("Restore") : qsTr("Archive")
                                            textFormat: Text.PlainText
                                            color: theme.foreground
                                        }
                                    }
                                    Button {
                                        objectName: "deleteLocalBtn"
                                        visible: !win.localEditingNew && win.editId !== ""
                                        Material.roundedScale: theme.radius
                                        onClicked: deleteConfirmDialog.open()
                                        contentItem: Label {
                                            text: qsTr("Delete")
                                            textFormat: Text.PlainText
                                            color: win.dangerColor
                                        }
                                    }
                                }

                                Flickable {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    contentWidth: width
                                    contentHeight: editorForm.implicitHeight
                                    clip: true
                                    ScrollBar.vertical: ScrollBar {}

                                    ColumnLayout {
                                        id: editorForm
                                        width: parent.width
                                        spacing: 10

                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 10

                                            ComboBox {
                                                id: localKindBox
                                                objectName: "localKindBox"
                                                Layout.preferredWidth: 150
                                                model: ["override", "logbook", "device"]
                                                currentIndex: Math.max(0, model.indexOf(win.editKind))
                                                onActivated: function(idx) {
                                                    win.editKind = model[idx]
                                                    win.editDirty = true
                                                }
                                            }

                                            TextField {
                                                id: localIdField
                                                objectName: "localIdField"
                                                Layout.fillWidth: true
                                                placeholderText: qsTr("Entry ID (optional, auto-generated)")
                                                text: win.editId
                                                readOnly: !win.localEditingNew && win.editId !== ""
                                                onTextEdited: { win.editId = text; win.editDirty = true }
                                            }
                                        }

                                        TextField {
                                            id: localTitleField
                                            objectName: "localTitleField"
                                            Layout.fillWidth: true
                                            placeholderText: qsTr("Title")
                                            text: win.editTitle
                                            onTextEdited: { win.editTitle = text; win.editDirty = true }
                                        }

                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 10

                                            TextField {
                                                Layout.fillWidth: true
                                                placeholderText: qsTr("Linked upstream slug (optional)")
                                                text: win.editSourceSlug
                                                onTextEdited: { win.editSourceSlug = text; win.editDirty = true }
                                            }

                                            ComboBox {
                                                Layout.preferredWidth: 150
                                                model: [
                                                    { key: "", label: qsTr("Link: none") },
                                                    { key: "override", label: qsTr("Link: override") },
                                                    { key: "clone", label: qsTr("Link: clone") },
                                                    { key: "note", label: qsTr("Link: note") }
                                                ]
                                                textRole: "label"
                                                currentIndex: {
                                                    for (let i = 0; i < model.length; ++i) {
                                                        if (model[i].key === win.editRelation)
                                                            return i
                                                    }
                                                    return 0
                                                }
                                                onActivated: function(idx) {
                                                    win.editRelation = model[idx].key
                                                    win.editDirty = true
                                                }
                                            }

                                            Button {
                                                visible: win.editSourceSlug.trim() !== ""
                                                Material.roundedScale: theme.radius
                                                onClicked: {
                                                    if (backend.openUpstreamBySlug(win.editSourceSlug)) {
                                                        win.mode = 0
                                                        win.compactDetailOpen = true
                                                    }
                                                }
                                                contentItem: Label {
                                                    text: qsTr("View Upstream")
                                                    textFormat: Text.PlainText
                                                    color: theme.foreground
                                                }
                                            }
                                        }

                                        TextField {
                                            Layout.fillWidth: true
                                            visible: win.editKind === "override"
                                            placeholderText: qsTr("Supersedes (commands, tools, or slugs)")
                                            text: win.editSupersedes
                                            onTextEdited: { win.editSupersedes = text; win.editDirty = true }
                                        }

                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 10

                                            TextField {
                                                Layout.fillWidth: true
                                                placeholderText: qsTr("Summary (optional)")
                                                text: win.editSummary
                                                onTextEdited: { win.editSummary = text; win.editDirty = true }
                                            }
                                            TextField {
                                                Layout.preferredWidth: 220
                                                placeholderText: qsTr("Tags (space or comma separated)")
                                                text: win.editTags
                                                onTextEdited: { win.editTags = text; win.editDirty = true }
                                            }
                                        }

                                        TextArea {
                                            id: localBodyField
                                            objectName: "localBodyField"
                                            Layout.fillWidth: true
                                            Layout.minimumHeight: 220
                                            placeholderText: qsTr("Body (commands, rules, notes, or cloned guide)")
                                            wrapMode: TextArea.Wrap
                                            font.family: "monospace"
                                            text: win.editBody
                                            onTextChanged: {
                                                if (text !== win.editBody) {
                                                    win.editBody = text
                                                    win.editDirty = true
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // ==================== MODE 2: MAINTENANCE & PACKS ====================
                Item {
                    Flickable {
                        anchors.fill: parent
                        anchors.margins: 18
                        contentWidth: width
                        contentHeight: maintCol.implicitHeight
                        clip: true
                        ScrollBar.vertical: ScrollBar {}

                        ColumnLayout {
                            id: maintCol
                            width: parent.width
                            spacing: 14

                            // Status cards grid
                            GridLayout {
                                Layout.fillWidth: true
                                columns: win.compactWidth ? 1 : 2
                                columnSpacing: 12
                                rowSpacing: 12

                                // Upstream DB card
                                Rectangle {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    radius: Math.min(6, theme.radius)
                                    color: win.surfaceColor
                                    border.color: win.borderColor
                                    implicitHeight: upCard.implicitHeight + 24

                                    ColumnLayout {
                                        id: upCard
                                        anchors.fill: parent
                                        anchors.margins: 12
                                        spacing: 6

                                        RowLayout {
                                            Layout.fillWidth: true
                                            Label {
                                                Layout.fillWidth: true
                                                text: qsTr("Upstream Store (Read-Only)")
                                                textFormat: Text.PlainText
                                                font.bold: true
                                                color: theme.foreground
                                            }
                                            Button {
                                                flat: true
                                                visible: !!(backend.packStatus.upstreamSha256 && backend.packStatus.upstreamSha256 !== "")
                                                Material.roundedScale: theme.radius
                                                onClicked: backend.copyToClipboard(backend.packStatus.upstreamSha256)
                                                contentItem: Label {
                                                    text: qsTr("Copy SHA")
                                                    textFormat: Text.PlainText
                                                    font.pixelSize: 11
                                                    color: win.mutedColor
                                                }
                                            }
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            wrapMode: Text.WrapAnywhere
                                            font.pixelSize: 12
                                            color: win.mutedColor
                                            text: backend.packStatus.upstreamPath || qsTr("Not configured")
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: 12
                                            color: theme.foreground
                                            text: qsTr("Integrity: %1 · Corpus: %2 · Skills: %3 · Assets: %4")
                                                .arg(backend.packStatus.upstreamIntegrityOk ? "ok" : "FAIL")
                                                .arg(backend.packStatus.corpusCount || 0)
                                                .arg(backend.packStatus.skillCount || 0)
                                                .arg(backend.packStatus.assetCount || 0)
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: 12
                                            font.family: "monospace"
                                            color: win.mutedColor
                                            elide: Text.ElideMiddle
                                            text: "SHA-256: " + (backend.packStatus.upstreamSha256 || "n/a")
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: 12
                                            color: win.mutedColor
                                            text: qsTr("Commit: %1 · Built: %2 · Update: %3")
                                                .arg((backend.packStatus.gitCommit || "n/a").slice(0, 10))
                                                .arg(backend.packStatus.builtAt || "n/a")
                                                .arg(backend.packStatus.updateState || "unchecked")
                                        }
                                    }
                                }

                                // Local DB + Install card
                                Rectangle {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    radius: Math.min(6, theme.radius)
                                    color: win.surfaceColor
                                    border.color: win.borderColor
                                    implicitHeight: locCard.implicitHeight + 24

                                    ColumnLayout {
                                        id: locCard
                                        anchors.fill: parent
                                        anchors.margins: 12
                                        spacing: 6

                                        Label {
                                            text: qsTr("Local Store (Read-Write) & Install")
                                            textFormat: Text.PlainText
                                            font.bold: true
                                            color: theme.foreground
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            wrapMode: Text.WrapAnywhere
                                            font.pixelSize: 12
                                            color: win.mutedColor
                                            text: backend.packStatus.localPath || qsTr("Not configured")
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: 12
                                            color: theme.foreground
                                            text: qsTr("Overrides: %1 · Device: %2 · Logbook: %3 · Linked: %4 · Archived: %5")
                                                .arg(backend.packStatus.overrideCount || 0)
                                                .arg(backend.packStatus.deviceCount || 0)
                                                .arg(backend.packStatus.logbookCount || 0)
                                                .arg(backend.packStatus.linkedCount || 0)
                                                .arg(backend.packStatus.archivedCount || 0)
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: 12
                                            color: theme.foreground
                                            text: qsTr("Skill routers: %1 / %2")
                                                .arg(backend.packStatus.routersInstalled || 0)
                                                .arg(backend.packStatus.routersExpected || 0)
                                                + (backend.packStatus.missingRouters ? " (" + backend.packStatus.missingRouters + ")" : "")
                                        }
                                    }
                                }
                            }

                            // Maintenance actions
                            Flow {
                                Layout.fillWidth: true
                                spacing: 8

                                Button {
                                    objectName: "verifyHashBtn"
                                    enabled: !backend.busy
                                    Material.roundedScale: theme.radius
                                    onClicked: backend.runVerifyHash()
                                    contentItem: Label { text: qsTr("Verify Hash & Integrity"); textFormat: Text.PlainText; color: theme.foreground }
                                }
                                Button {
                                    objectName: "checkUpdatesBtn"
                                    enabled: !backend.busy
                                    highlighted: true
                                    Material.roundedScale: theme.radius
                                    onClicked: backend.runCheckUpdates()
                                    contentItem: Label { text: qsTr("Check Upstream Updates"); textFormat: Text.PlainText; color: theme.accentForeground }
                                }
                                Button {
                                    enabled: !backend.busy
                                    Material.roundedScale: theme.radius
                                    onClicked: backend.runApplyUpdate(false)
                                    contentItem: Label { text: qsTr("Rebuild & Apply"); textFormat: Text.PlainText; color: theme.foreground }
                                }
                                Button {
                                    enabled: !backend.busy
                                    Material.roundedScale: theme.radius
                                    onClicked: backend.runApplyUpdate(true)
                                    contentItem: Label { text: qsTr("Pull & Rebuild"); textFormat: Text.PlainText; color: theme.foreground }
                                }
                                Button {
                                    enabled: !backend.busy
                                    Material.roundedScale: theme.radius
                                    onClicked: backend.runDiscoverSave()
                                    contentItem: Label { text: qsTr("Refresh Device Snapshot"); textFormat: Text.PlainText; color: theme.foreground }
                                }
                                Button {
                                    enabled: !backend.busy
                                    Material.roundedScale: theme.radius
                                    onClicked: backend.runReinstallRouters()
                                    contentItem: Label { text: qsTr("Install Skill Routers"); textFormat: Text.PlainText; color: theme.foreground }
                                }
                                Button {
                                    enabled: !backend.busy
                                    Material.roundedScale: theme.radius
                                    onClicked: addPackDialog.open()
                                    contentItem: Label { text: qsTr("+ Register Pack"); textFormat: Text.PlainText; color: theme.foreground }
                                }
                            }

                            // Registered packs list
                            Rectangle {
                                Layout.fillWidth: true
                                radius: Math.min(6, theme.radius)
                                color: win.surfaceColor
                                border.color: win.borderColor
                                implicitHeight: packsCol.implicitHeight + 20

                                ColumnLayout {
                                    id: packsCol
                                    anchors.fill: parent
                                    anchors.margins: 12
                                    spacing: 6

                                    Label {
                                        text: qsTr("Registered Opinionated Packs (%1)").arg(backend.packs.length)
                                        textFormat: Text.PlainText
                                        font.bold: true
                                        color: theme.foreground
                                    }

                                    Repeater {
                                        model: backend.packs
                                        delegate: RowLayout {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            spacing: 8

                                            Label {
                                                Layout.fillWidth: true
                                                textFormat: Text.PlainText
                                                elide: Text.ElideRight
                                                color: theme.foreground
                                                text: modelData.name + " (" + modelData.id + ")  ·  " + modelData.upstreamDb
                                            }
                                            Button {
                                                flat: true
                                                enabled: modelData.id !== backend.activePackId
                                                Material.roundedScale: theme.radius
                                                onClicked: backend.selectPack(modelData.id)
                                                contentItem: Label {
                                                    text: modelData.id === backend.activePackId ? qsTr("Active") : qsTr("Switch")
                                                    textFormat: Text.PlainText
                                                    color: modelData.id === backend.activePackId ? theme.accent : theme.foreground
                                                }
                                            }
                                            Button {
                                                flat: true
                                                visible: backend.packs.length > 1
                                                Material.roundedScale: theme.radius
                                                onClicked: backend.removePack(modelData.id)
                                                contentItem: Label {
                                                    text: qsTr("Remove")
                                                    textFormat: Text.PlainText
                                                    color: win.dangerColor
                                                }
                                            }
                                        }
                                    }
                                }
                            }

                            // Live backend command output log
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.minimumHeight: 170
                                radius: Math.min(6, theme.radius)
                                color: win.surfaceColor
                                border.color: win.borderColor
                                implicitHeight: Math.max(170, logCol.implicitHeight + 20)

                                ColumnLayout {
                                    id: logCol
                                    anchors.fill: parent
                                    anchors.margins: 12
                                    spacing: 6

                                    RowLayout {
                                        Layout.fillWidth: true
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.bold: true
                                            color: theme.foreground
                                            text: backend.busy
                                                ? qsTr("Running: %1...").arg(backend.busyAction)
                                                : qsTr("Backend Output")
                                        }
                                        Button {
                                            flat: true
                                            Material.roundedScale: theme.radius
                                            onClicked: backend.clearLog()
                                            contentItem: Label { text: qsTr("Clear"); textFormat: Text.PlainText; color: win.mutedColor }
                                        }
                                    }

                                    TextEdit {
                                        Layout.fillWidth: true
                                        readOnly: true
                                        selectByMouse: true
                                        wrapMode: TextEdit.Wrap
                                        textFormat: TextEdit.PlainText
                                        font.family: "monospace"
                                        font.pixelSize: 12
                                        color: theme.foreground
                                        text: backend.maintenanceLog !== ""
                                            ? backend.maintenanceLog
                                            : qsTr("Run a check or rebuild action to see output here.")
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // Bottom subtle status bar (fixed height so nothing shifts layout)
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 26
                color: win.surfaceColor

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 14

                    Label {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        font.pixelSize: 11
                        color: win.mutedColor
                        elide: Text.ElideRight
                        text: backend.busy
                            ? qsTr("Working: %1...").arg(backend.busyAction)
                            : (backend.notice !== "" ? backend.notice : qsTr("1/2/3 tabs · / search · Ctrl+N new · Ctrl+S save · ? help"))
                    }
                }
            }
        }
    }

    // Add / register another Opinionated dual-DB pack dialog
    Dialog {
        id: addPackDialog
        objectName: "addPackDialog"
        anchors.centerIn: Overlay.overlay
        modal: true
        title: qsTr("Register Opinionated Pack")
        Material.roundedScale: theme.radius
        background: Rectangle {
            color: theme.background
            border.color: win.borderColor
            radius: theme.radius
        }
        standardButtons: Dialog.Ok | Dialog.Cancel
        onOpened: {
            packIdField.text = ""
            packNameField.text = ""
            packUpField.text = ""
            packLocField.text = ""
            packCliField.text = ""
            packRepoField.text = ""
            packNameField.forceActiveFocus()
        }
        onAccepted: backend.addPack(
            packIdField.text, packNameField.text, "",
            packUpField.text, packLocField.text, packCliField.text, "", packRepoField.text
        )

        ColumnLayout {
            implicitWidth: 440
            spacing: 8
            LayoutMirroring.enabled: win.rightToLeft
            LayoutMirroring.childrenInherit: true

            TextField { id: packNameField; Layout.fillWidth: true; placeholderText: qsTr("Pack display name (e.g. Luddite Scout)") }
            TextField { id: packIdField; Layout.fillWidth: true; placeholderText: qsTr("Pack ID (optional slug)") }
            TextField { id: packUpField; Layout.fillWidth: true; placeholderText: qsTr("Path to read-only upstream.db") }
            TextField { id: packLocField; Layout.fillWidth: true; placeholderText: qsTr("Path to writable local.db") }
            TextField { id: packCliField; Layout.fillWidth: true; placeholderText: qsTr("Path to CLI script (optional)") }
            TextField { id: packRepoField; Layout.fillWidth: true; placeholderText: qsTr("Upstream GitHub owner/repo (optional)") }
        }
    }

    // Delete local entry confirmation dialog
    Dialog {
        id: deleteConfirmDialog
        objectName: "deleteConfirmDialog"
        anchors.centerIn: Overlay.overlay
        modal: true
        title: qsTr("Delete local entry?")
        Material.roundedScale: theme.radius
        background: Rectangle {
            color: theme.background
            border.color: win.borderColor
            radius: theme.radius
        }
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: backend.deleteLocalEntry(win.editId)

        Item {
            implicitWidth: 340
            implicitHeight: delMsgLabel.implicitHeight
            LayoutMirroring.enabled: win.rightToLeft
            LayoutMirroring.childrenInherit: true

            Label {
                id: delMsgLabel
                anchors.left: parent.left
                anchors.right: parent.right
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                color: theme.foreground
                text: qsTr("Permanently remove local:%1 from local.db? You can archive entries instead to keep them hidden.").arg(win.editId)
            }
        }
    }

    // Keyboard shortcuts help popup
    Popup {
        id: helpPopup
        objectName: "helpPopup"
        anchors.centerIn: Overlay.overlay
        modal: true
        focus: true
        padding: 18
        background: Rectangle {
            color: theme.background
            border.color: win.borderColor
            radius: theme.radius
        }

        ColumnLayout {
            implicitWidth: 360
            spacing: 6
            LayoutMirroring.enabled: win.rightToLeft
            LayoutMirroring.childrenInherit: true

            Label {
                text: qsTr("Keyboard Shortcuts")
                textFormat: Text.PlainText
                font.bold: true
                font.pixelSize: 16
                color: theme.foreground
            }
            Label { text: qsTr("1 / 2 / 3  Switch Upstream, Local, Maintenance"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("/ or Ctrl+K  Focus search"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Up / Down  Move through list"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Ctrl+N  Create new local entry"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Ctrl+S  Save active local entry"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("? or F1  Show this help"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Q or Ctrl+Q  Quit"); textFormat: Text.PlainText; color: theme.foreground }
        }
    }
}
