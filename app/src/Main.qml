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
    title: qsTr("Opinionated AI")
    color: theme.background
    font.family: theme.fontFamily
    font.pixelSize: win.px(12)

    Material.theme: theme.light ? Material.Light : Material.Dark
    Material.accent: theme.accent
    Material.background: theme.background
    Material.foreground: theme.foreground

    function px(base) { return Math.max(9, Math.round(base * theme.textScale)) }

    readonly property bool rightToLeft: Qt.application.layoutDirection === Qt.RightToLeft
    readonly property bool compactWidth: win.width < 840
    readonly property color surfaceColor: theme.colors.lighter_background || theme.background
    readonly property color borderColor: theme.colors.selection || theme.foreground
    readonly property color subtleBorder: Qt.rgba(win.borderColor.r, win.borderColor.g, win.borderColor.b, theme.light ? 0.35 : 0.48)
    readonly property color selectedRowBg: Qt.rgba(theme.accent.r, theme.accent.g, theme.accent.b, theme.light ? 0.14 : 0.16)
    readonly property color hoverRowBg: Qt.rgba(theme.foreground.r, theme.foreground.g, theme.foreground.b, theme.light ? 0.05 : 0.06)
    readonly property color mutedColor: Qt.rgba(theme.foreground.r, theme.foreground.g, theme.foreground.b, theme.light ? 0.60 : 0.64)
    readonly property color dangerColor: theme.colors.red || "#e06c75"
    readonly property color warnColor: theme.colors.yellow || "#e5c07b"
    readonly property color okColor: theme.colors.green || theme.accent
    readonly property color infoColor: theme.colors.cyan || theme.colors.blue || theme.accent

    // 0 = Upstream (RO), 1 = Local (RW), 2 = Maintenance & Packs
    property int mode: initialTab === "local" ? 1 : (initialTab === "maintenance" ? 2 : 0)
    property bool compactDetailOpen: false
    property int draftReturnMode: -1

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
        || maintConfirmDialog.opened
        || (activeFocusItem instanceof TextInput)
        || (activeFocusItem instanceof TextEdit)

    property string pendingMaintAction: ""
    property string pendingMaintTitle: ""
    property string pendingMaintBody: ""
    property string pendingRemovePackId: ""

    function askMaintConfirm(actionKey, titleText, bodyText, packId) {
        pendingMaintAction = actionKey
        pendingMaintTitle = titleText
        pendingMaintBody = bodyText
        pendingRemovePackId = packId || ""
        maintConfirmDialog.open()
    }

    function runConfirmedMaintAction() {
        var act = pendingMaintAction
        var pid = pendingRemovePackId
        pendingMaintAction = ""
        pendingRemovePackId = ""
        if (act === "rebuild")
            backend.runApplyUpdate(false)
        else if (act === "pull-rebuild")
            backend.runApplyUpdate(true)
        else if (act === "discover")
            backend.runDiscoverSave()
        else if (act === "install-routers")
            backend.runReinstallRouters()
        else if (act === "remove-pack" && pid !== "")
            backend.removePack(pid)
    }

    // Unified Omarchy button: strictly centered horizontally and vertically on every page.
    component UiBtn: Button {
        id: ctrl
        property bool accentFill: false
        property bool subtle: false
        property bool destructive: false
        property bool compact: false

        implicitHeight: Math.max(compact ? 30 : 36, Math.round((compact ? 28 : 34) * theme.textScale))
        topPadding: 0
        bottomPadding: 0
        leftPadding: compact ? 10 : 14
        rightPadding: compact ? 10 : 14
        topInset: 0
        bottomInset: 0
        leftInset: 0
        rightInset: 0
        hoverEnabled: true

        background: Rectangle {
            radius: Math.min(ctrl.compact ? 4 : 6, theme.radius)
            color: {
                if (!ctrl.enabled)
                    return Qt.rgba(theme.foreground.r, theme.foreground.g, theme.foreground.b, 0.05)
                if (ctrl.accentFill)
                    return ctrl.down ? Qt.darker(theme.accent, 1.12)
                        : (ctrl.hovered ? Qt.lighter(theme.accent, 1.07) : theme.accent)
                if (ctrl.subtle)
                    return ctrl.down ? Qt.rgba(theme.foreground.r, theme.foreground.g, theme.foreground.b, 0.12)
                        : (ctrl.hovered ? win.hoverRowBg : "transparent")
                return ctrl.down ? Qt.rgba(theme.foreground.r, theme.foreground.g, theme.foreground.b, 0.12)
                    : (ctrl.hovered ? Qt.rgba(theme.foreground.r, theme.foreground.g, theme.foreground.b, 0.07) : win.surfaceColor)
            }
            border.width: (ctrl.accentFill || ctrl.subtle) ? 0 : 1
            border.color: ctrl.destructive ? win.dangerColor : win.subtleBorder
        }

        contentItem: Label {
            text: ctrl.text
            textFormat: Text.PlainText
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            font.family: theme.fontFamily
            font.pixelSize: ctrl.compact ? win.px(11) : win.px(12)
            font.weight: ctrl.accentFill ? Font.DemiBold : Font.Normal
            font.letterSpacing: 0.2
            color: {
                if (!ctrl.enabled)
                    return win.mutedColor
                if (ctrl.accentFill)
                    return theme.accentForeground
                if (ctrl.destructive)
                    return win.dangerColor
                return theme.foreground
            }
            opacity: ctrl.enabled ? 1.0 : 0.65
        }
    }

    function loadLocalEditorFromSelection() {
        var sel = backend.selectedLocal
        localEditingNew = false
        draftReturnMode = -1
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

    function startNewLocalEntry(draft, returnMode) {
        draftReturnMode = (returnMode !== undefined && returnMode >= 0) ? returnMode : -1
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
            startNewLocalEntry(draft, 0)
    }

    function cancelLocalEdit() {
        var backTo = draftReturnMode
        loadLocalEditorFromSelection()
        focusSink.forceActiveFocus()
        if (backTo >= 0) {
            win.mode = backTo
            win.compactDetailOpen = win.compactWidth
        } else if (win.compactWidth && editId === "") {
            win.compactDetailOpen = false
        }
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
            draftReturnMode = -1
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
    Shortcut { sequence: "Ctrl+N"; onActivated: win.startNewLocalEntry(null, -1) }
    Shortcut { sequence: "Ctrl+S"; enabled: win.mode === 1; onActivated: win.saveCurrentLocal() }
    Shortcut {
        sequence: "Escape"
        enabled: !helpPopup.opened && !addPackDialog.opened && !deleteConfirmDialog.opened && !maintConfirmDialog.opened
            && ((win.mode === 1 && (win.localEditingNew || win.editDirty)) || win.compactDetailOpen)
        onActivated: {
            if (win.mode === 1 && (win.localEditingNew || win.editDirty))
                win.cancelLocalEdit()
            else if (win.compactDetailOpen)
                win.compactDetailOpen = false
        }
    }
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
    Shortcut { sequence: "Q"; enabled: !win.typing; onActivated: Qt.quit() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

    Item {
        id: focusSink
        focus: true
        anchors.fill: parent
        LayoutMirroring.enabled: win.rightToLeft
        LayoutMirroring.childrenInherit: true

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            // Top toolbar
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

                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            spacing: 2

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8

                                Label {
                                    text: qsTr("Opinionated AI")
                                    textFormat: Text.PlainText
                                    font.pixelSize: win.px(15)
                                    font.weight: Font.DemiBold
                                    font.letterSpacing: 0.3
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
                                    implicitHeight: 32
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
                                    visible: !win.compactWidth && backend.packs.length <= 1 && backend.activePackName !== ""
                                    radius: Math.min(4, theme.radius)
                                    color: "transparent"
                                    border.color: win.subtleBorder
                                    border.width: 1
                                    implicitWidth: singlePackLabel.implicitWidth + 14
                                    implicitHeight: Math.max(22, win.px(19))

                                    Label {
                                        id: singlePackLabel
                                        anchors.centerIn: parent
                                        text: backend.activePackName
                                        textFormat: Text.PlainText
                                        font.pixelSize: win.px(10)
                                        color: win.mutedColor
                                    }
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                font.pixelSize: win.px(11)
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
                            spacing: 6

                            Repeater {
                                model: [
                                    { idx: 0, obj: "tabUpstream", label: qsTr("Upstream (RO)") },
                                    { idx: 1, obj: "tabLocal", label: qsTr("Local (RW)") },
                                    { idx: 2, obj: "tabMaintenance", label: qsTr("Maintenance") }
                                ]

                                delegate: UiBtn {
                                    required property var modelData
                                    objectName: modelData.obj
                                    text: modelData.label
                                    compact: win.compactWidth
                                    accentFill: win.mode === modelData.idx
                                    subtle: win.mode !== modelData.idx
                                    onClicked: {
                                        focusSink.forceActiveFocus()
                                        win.mode = modelData.idx
                                        win.compactDetailOpen = false
                                    }
                                }
                            }

                            UiBtn {
                                objectName: "helpButton"
                                text: "?"
                                subtle: true
                                Layout.preferredWidth: 34
                                leftPadding: 0
                                rightPadding: 0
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
                            Layout.preferredWidth: win.compactWidth ? win.width : 350
                            Layout.fillWidth: win.compactWidth
                            Layout.fillHeight: true
                            color: win.surfaceColor

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 12
                                spacing: 10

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
                                    spacing: 6

                                    UiBtn {
                                        Layout.fillWidth: true
                                        visible: backend.hasProblems
                                        text: qsTr("Corpus")
                                        accentFill: backend.upstreamSection === "corpus"
                                        subtle: backend.upstreamSection !== "corpus"
                                        onClicked: backend.upstreamSection = "corpus"
                                    }
                                    UiBtn {
                                        Layout.fillWidth: true
                                        visible: backend.hasSkills
                                        text: qsTr("Skills")
                                        accentFill: backend.upstreamSection === "skills"
                                        subtle: backend.upstreamSection !== "skills"
                                        onClicked: backend.upstreamSection = "skills"
                                    }
                                    UiBtn {
                                        Layout.fillWidth: true
                                        visible: backend.hasAssets
                                        text: qsTr("Assets")
                                        accentFill: backend.upstreamSection === "assets"
                                        subtle: backend.upstreamSection !== "assets"
                                        onClicked: backend.upstreamSection = "assets"
                                    }
                                }

                                // Corpus category + provenance filters
                                RowLayout {
                                    Layout.fillWidth: true
                                    visible: backend.upstreamSection === "corpus" && backend.hasProblems
                                    spacing: 8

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
                                        Layout.preferredWidth: 140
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
                                    font.pixelSize: win.px(10)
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
                                            id: upRow
                                            required property int index
                                            required property var modelData
                                            width: ListView.view.width
                                            height: Math.max(54, Math.round(50 * theme.textScale))
                                            radius: Math.min(4, theme.radius)
                                            color: modelData.id === backend.selectedUpstreamId
                                                ? win.selectedRowBg
                                                : (upRowMouse.containsMouse ? win.hoverRowBg : "transparent")
                                            border.width: modelData.id === backend.selectedUpstreamId ? 1 : 0
                                            border.color: Qt.rgba(theme.accent.r, theme.accent.g, theme.accent.b, 0.45)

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
                                                    spacing: 3

                                                    Label {
                                                        Layout.fillWidth: true
                                                        text: modelData.title || ""
                                                        textFormat: Text.PlainText
                                                        elide: Text.ElideRight
                                                        font.pixelSize: win.px(11.5)
                                                        font.weight: modelData.id === backend.selectedUpstreamId ? Font.Medium : Font.Normal
                                                        color: theme.foreground
                                                    }
                                                    Label {
                                                        Layout.fillWidth: true
                                                        text: (modelData.subtitle || "")
                                                            + (modelData.severity ? " · " + modelData.severity : "")
                                                            + (modelData.hasLocalLink ? " · " + qsTr("linked") : "")
                                                        textFormat: Text.PlainText
                                                        elide: Text.ElideRight
                                                        font.pixelSize: win.px(10)
                                                        color: win.mutedColor
                                                    }
                                                }
                                            }

                                            MouseArea {
                                                id: upRowMouse
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                cursorShape: Qt.PointingHandCursor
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

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    visible: !!backend.selectedUpstream.id

                                    UiBtn {
                                        visible: win.compactWidth
                                        subtle: true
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

                                    UiBtn {
                                        objectName: "createOverrideBtn"
                                        visible: backend.selectedUpstream.kind !== "asset"
                                        accentFill: true
                                        text: qsTr("Override")
                                        onClicked: win.startFromUpstream("override")
                                    }
                                    UiBtn {
                                        objectName: "cloneLocalBtn"
                                        visible: backend.selectedUpstream.kind !== "asset"
                                        text: qsTr("Clone")
                                        onClicked: win.startFromUpstream("clone")
                                    }
                                    UiBtn {
                                        objectName: "addNoteBtn"
                                        visible: backend.selectedUpstream.kind !== "asset"
                                        text: qsTr("Add Note")
                                        onClicked: win.startFromUpstream("note")
                                    }
                                }

                                Flickable {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    contentWidth: width
                                    contentHeight: upDetailCol.implicitHeight + 12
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
                                            font.pixelSize: win.px(17)
                                            font.weight: Font.DemiBold
                                            font.letterSpacing: 0.1
                                            color: theme.foreground
                                        }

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
                                                    border.color: win.subtleBorder
                                                    implicitWidth: pillLbl.implicitWidth + 14
                                                    implicitHeight: Math.max(24, win.px(21))
                                                    Label {
                                                        id: pillLbl
                                                        anchors.centerIn: parent
                                                        text: modelData
                                                        textFormat: Text.PlainText
                                                        font.pixelSize: win.px(10)
                                                        color: win.mutedColor
                                                    }
                                                }
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            visible: !!(backend.selectedUpstream.danger && backend.selectedUpstream.danger !== "")
                                            radius: Math.min(6, theme.radius)
                                            color: Qt.rgba(win.dangerColor.r, win.dangerColor.g, win.dangerColor.b, 0.08)
                                            border.color: Qt.rgba(win.dangerColor.r, win.dangerColor.g, win.dangerColor.b, 0.65)
                                            border.width: 1
                                            implicitHeight: dangerCol.implicitHeight + 22

                                            ColumnLayout {
                                                id: dangerCol
                                                anchors.fill: parent
                                                anchors.margins: 11
                                                spacing: 5
                                                Label {
                                                    text: qsTr("DANGER")
                                                    textFormat: Text.PlainText
                                                    font.pixelSize: win.px(10)
                                                    font.weight: Font.Medium
                                                    font.letterSpacing: 1.0
                                                    color: win.dangerColor
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: backend.selectedUpstream.danger || ""
                                                    textFormat: Text.PlainText
                                                    wrapMode: Text.Wrap
                                                    lineHeight: 1.32
                                                    color: theme.foreground
                                                }
                                            }
                                        }

                                        Rectangle {
                                            Layout.fillWidth: true
                                            visible: backend.selectedUpstream.linkedLocal && backend.selectedUpstream.linkedLocal.length > 0
                                            radius: Math.min(6, theme.radius)
                                            color: Qt.rgba(theme.accent.r, theme.accent.g, theme.accent.b, 0.07)
                                            border.color: Qt.rgba(theme.accent.r, theme.accent.g, theme.accent.b, 0.5)
                                            border.width: 1
                                            implicitHeight: linkedCol.implicitHeight + 22

                                            ColumnLayout {
                                                id: linkedCol
                                                anchors.fill: parent
                                                anchors.margins: 11
                                                spacing: 8
                                                Label {
                                                    text: qsTr("Linked Local Entries")
                                                    textFormat: Text.PlainText
                                                    font.pixelSize: win.px(10)
                                                    font.weight: Font.Medium
                                                    font.letterSpacing: 0.9
                                                    color: theme.accent
                                                }
                                                Flow {
                                                    Layout.fillWidth: true
                                                    spacing: 6
                                                    Repeater {
                                                        model: backend.selectedUpstream.linkedLocal || []
                                                        delegate: UiBtn {
                                                            required property var modelData
                                                            compact: true
                                                            text: "[" + (modelData.relation || modelData.kind) + "] " + modelData.title
                                                            onClicked: {
                                                                backend.selectLocal(modelData.id)
                                                                win.loadLocalEditorFromSelection()
                                                                win.mode = 1
                                                                win.compactDetailOpen = true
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
                                                font.pixelSize: win.px(10)
                                                font.weight: Font.Medium
                                                font.letterSpacing: 1.0
                                                color: win.mutedColor
                                            }
                                            Label {
                                                Layout.fillWidth: true
                                                text: backend.selectedUpstream.symptom || ""
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                lineHeight: 1.32
                                                color: theme.foreground
                                            }

                                            Label {
                                                visible: !!(backend.selectedUpstream.cause && backend.selectedUpstream.cause !== "")
                                                text: qsTr("CAUSE")
                                                textFormat: Text.PlainText
                                                font.pixelSize: win.px(10)
                                                font.weight: Font.Medium
                                                font.letterSpacing: 1.0
                                                color: win.mutedColor
                                            }
                                            Label {
                                                visible: !!(backend.selectedUpstream.cause && backend.selectedUpstream.cause !== "")
                                                Layout.fillWidth: true
                                                text: backend.selectedUpstream.cause || ""
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                lineHeight: 1.32
                                                color: theme.foreground
                                            }

                                            Label {
                                                visible: !!(backend.selectedUpstream.auditNote && backend.selectedUpstream.auditNote !== "")
                                                text: qsTr("AUDIT NOTE")
                                                textFormat: Text.PlainText
                                                font.pixelSize: win.px(10)
                                                font.weight: Font.Medium
                                                font.letterSpacing: 1.0
                                                color: win.infoColor
                                            }
                                            Label {
                                                visible: !!(backend.selectedUpstream.auditNote && backend.selectedUpstream.auditNote !== "")
                                                Layout.fillWidth: true
                                                text: backend.selectedUpstream.auditNote || ""
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                lineHeight: 1.32
                                                color: theme.foreground
                                            }

                                            Label {
                                                text: qsTr("FIX")
                                                textFormat: Text.PlainText
                                                font.pixelSize: win.px(10)
                                                font.weight: Font.Medium
                                                font.letterSpacing: 1.0
                                                color: win.okColor
                                            }
                                            Rectangle {
                                                Layout.fillWidth: true
                                                radius: Math.min(6, theme.radius)
                                                color: win.surfaceColor
                                                border.color: win.subtleBorder
                                                implicitHeight: fixText.implicitHeight + 22
                                                TextEdit {
                                                    id: fixText
                                                    anchors.fill: parent
                                                    anchors.margins: 11
                                                    readOnly: true
                                                    selectByMouse: true
                                                    wrapMode: TextEdit.Wrap
                                                    textFormat: TextEdit.PlainText
                                                    text: backend.selectedUpstream.fix || ""
                                                    color: theme.foreground
                                                    font.family: theme.fontFamily
                                                    font.pixelSize: win.px(11)
                                                }
                                            }

                                            Label {
                                                visible: !!(backend.selectedUpstream.verify && backend.selectedUpstream.verify !== "")
                                                text: qsTr("VERIFY")
                                                textFormat: Text.PlainText
                                                font.pixelSize: win.px(10)
                                                font.weight: Font.Medium
                                                font.letterSpacing: 1.0
                                                color: win.mutedColor
                                            }
                                            Label {
                                                visible: !!(backend.selectedUpstream.verify && backend.selectedUpstream.verify !== "")
                                                Layout.fillWidth: true
                                                text: backend.selectedUpstream.verify || ""
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                lineHeight: 1.32
                                                color: theme.foreground
                                            }

                                            Label {
                                                visible: backend.selectedUpstream.sources && backend.selectedUpstream.sources.length > 0
                                                text: qsTr("SOURCES")
                                                textFormat: Text.PlainText
                                                font.pixelSize: win.px(10)
                                                font.weight: Font.Medium
                                                font.letterSpacing: 1.0
                                                color: win.mutedColor
                                            }
                                            ColumnLayout {
                                                Layout.fillWidth: true
                                                visible: backend.selectedUpstream.sources && backend.selectedUpstream.sources.length > 0
                                                spacing: 3
                                                Repeater {
                                                    model: backend.selectedUpstream.sources || []
                                                    delegate: Label {
                                                        required property string modelData
                                                        Layout.fillWidth: true
                                                        text: modelData
                                                        textFormat: Text.PlainText
                                                        wrapMode: Text.WrapAnywhere
                                                        font.pixelSize: win.px(10.5)
                                                        color: win.mutedColor
                                                    }
                                                }
                                            }
                                        }

                                        // Skill doc or Asset body
                                        Rectangle {
                                            Layout.fillWidth: true
                                            visible: backend.selectedUpstream.kind === "skill" || backend.selectedUpstream.kind === "asset"
                                            radius: Math.min(6, theme.radius)
                                            color: win.surfaceColor
                                            border.color: win.subtleBorder
                                            implicitHeight: bodyPreview.implicitHeight + 22

                                            TextEdit {
                                                id: bodyPreview
                                                anchors.fill: parent
                                                anchors.margins: 11
                                                readOnly: true
                                                selectByMouse: true
                                                wrapMode: TextEdit.Wrap
                                                textFormat: TextEdit.PlainText
                                                text: backend.selectedUpstream.body || ""
                                                color: theme.foreground
                                                font.family: theme.fontFamily
                                                font.pixelSize: win.px(11)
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
                            Layout.preferredWidth: win.compactWidth ? win.width : 350
                            Layout.fillWidth: win.compactWidth
                            Layout.fillHeight: true
                            color: win.surfaceColor

                            ColumnLayout {
                                anchors.fill: parent
                                anchors.margins: 12
                                spacing: 10

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8

                                    TextField {
                                        id: localSearchField
                                        objectName: "localSearch"
                                        Layout.fillWidth: true
                                        placeholderText: qsTr("Search local.db...")
                                        text: backend.localSearch
                                        onTextChanged: backend.localSearch = text
                                    }

                                    UiBtn {
                                        objectName: "newLocalBtn"
                                        accentFill: true
                                        text: qsTr("+ New")
                                        onClicked: win.startNewLocalEntry(null, -1)
                                    }
                                }

                                // Single crisp row for all 5 kind filters
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 4

                                    Repeater {
                                        model: [
                                            { key: "all", label: qsTr("All") },
                                            { key: "override", label: qsTr("Overrides") },
                                            { key: "logbook", label: qsTr("Logbook") },
                                            { key: "device", label: qsTr("Device") },
                                            { key: "archived", label: qsTr("Archived") }
                                        ]
                                        delegate: UiBtn {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            compact: true
                                            leftPadding: 4
                                            rightPadding: 4
                                            text: modelData.label
                                            accentFill: backend.localKindFilter === modelData.key
                                            subtle: backend.localKindFilter !== modelData.key
                                            onClicked: backend.localKindFilter = modelData.key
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
                                            id: locRow
                                            required property int index
                                            required property var modelData
                                            width: ListView.view.width
                                            height: Math.max(54, Math.round(50 * theme.textScale))
                                            radius: Math.min(4, theme.radius)
                                            color: (!win.localEditingNew && modelData.id === backend.selectedLocalId)
                                                ? win.selectedRowBg
                                                : (locRowMouse.containsMouse ? win.hoverRowBg : "transparent")
                                            border.width: (!win.localEditingNew && modelData.id === backend.selectedLocalId) ? 1 : 0
                                            border.color: Qt.rgba(theme.accent.r, theme.accent.g, theme.accent.b, 0.45)

                                            ColumnLayout {
                                                anchors.fill: parent
                                                anchors.leftMargin: 10
                                                anchors.rightMargin: 10
                                                anchors.topMargin: 6
                                                anchors.bottomMargin: 6
                                                spacing: 3

                                                Label {
                                                    Layout.fillWidth: true
                                                    text: modelData.title || ""
                                                    textFormat: Text.PlainText
                                                    elide: Text.ElideRight
                                                    font.pixelSize: win.px(11.5)
                                                    font.weight: (!win.localEditingNew && modelData.id === backend.selectedLocalId) ? Font.Medium : Font.Normal
                                                    color: theme.foreground
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: modelData.kind
                                                        + (modelData.sourceSlug ? " -> " + modelData.sourceSlug : "")
                                                        + (modelData.updatedAt ? " · " + modelData.updatedAt.slice(0, 10) : "")
                                                    textFormat: Text.PlainText
                                                    elide: Text.ElideRight
                                                    font.pixelSize: win.px(10)
                                                    color: win.mutedColor
                                                }
                                            }

                                            MouseArea {
                                                id: locRowMouse
                                                anchors.fill: parent
                                                hoverEnabled: true
                                                cursorShape: Qt.PointingHandCursor
                                                onClicked: {
                                                    localList.currentIndex = index
                                                    win.localEditingNew = false
                                                    win.draftReturnMode = -1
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
                                spacing: 12

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8

                                    UiBtn {
                                        visible: win.compactWidth
                                        subtle: true
                                        text: qsTr("Back")
                                        onClicked: win.compactDetailOpen = false
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        textFormat: Text.PlainText
                                        font.pixelSize: win.px(14)
                                        font.weight: Font.DemiBold
                                        font.letterSpacing: 0.2
                                        elide: Text.ElideRight
                                        color: theme.foreground
                                        text: win.localEditingNew
                                            ? qsTr("New Local Entry")
                                            : (win.editId !== "" ? "local:" + win.editId : qsTr("Local Editor"))
                                    }

                                    UiBtn {
                                        id: cancelLocalBtn
                                        objectName: "cancelLocalBtn"
                                        visible: win.localEditingNew || win.editDirty
                                        text: qsTr("Cancel")
                                        onClicked: win.cancelLocalEdit()
                                    }

                                    UiBtn {
                                        id: saveLocalBtn
                                        objectName: "saveLocalBtn"
                                        accentFill: true
                                        enabled: win.editTitle.trim() !== "" && win.editBody.trim() !== ""
                                        text: qsTr("Save")
                                        onClicked: win.saveCurrentLocal()
                                    }
                                    UiBtn {
                                        objectName: "archiveLocalBtn"
                                        visible: !win.localEditingNew && win.editId !== ""
                                        text: backend.selectedLocal.active === false ? qsTr("Restore") : qsTr("Archive")
                                        onClicked: backend.setLocalActive(win.editId, !(backend.selectedLocal.active === true))
                                    }
                                    UiBtn {
                                        objectName: "deleteLocalBtn"
                                        visible: !win.localEditingNew && win.editId !== ""
                                        destructive: true
                                        text: qsTr("Delete")
                                        onClicked: deleteConfirmDialog.open()
                                    }
                                }

                                Flickable {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    contentWidth: width
                                    contentHeight: editorForm.implicitHeight + 24
                                    clip: true
                                    ScrollBar.vertical: ScrollBar {}

                                    ColumnLayout {
                                        id: editorForm
                                        width: parent.width
                                        spacing: 14

                                        // Top spacer so Material's floating placeholder never clips at y=0
                                        Item { Layout.preferredHeight: 6 }

                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 10

                                            ComboBox {
                                                id: localKindBox
                                                objectName: "localKindBox"
                                                Layout.preferredWidth: 150
                                                Layout.alignment: Qt.AlignVCenter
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
                                                Layout.alignment: Qt.AlignVCenter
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
                                                Layout.alignment: Qt.AlignVCenter
                                                placeholderText: qsTr("Linked upstream slug (optional)")
                                                text: win.editSourceSlug
                                                onTextEdited: { win.editSourceSlug = text; win.editDirty = true }
                                            }

                                            ComboBox {
                                                Layout.preferredWidth: 150
                                                Layout.alignment: Qt.AlignVCenter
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

                                            UiBtn {
                                                visible: win.editSourceSlug.trim() !== ""
                                                Layout.alignment: Qt.AlignVCenter
                                                text: qsTr("View Upstream")
                                                onClicked: {
                                                    if (backend.openUpstreamBySlug(win.editSourceSlug)) {
                                                        win.mode = 0
                                                        win.compactDetailOpen = true
                                                    }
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
                                                Layout.preferredWidth: 3
                                                placeholderText: qsTr("Summary (optional)")
                                                text: win.editSummary
                                                onTextEdited: { win.editSummary = text; win.editDirty = true }
                                            }
                                            TextField {
                                                Layout.fillWidth: true
                                                Layout.preferredWidth: 2
                                                placeholderText: qsTr("Tags (space or comma separated)")
                                                text: win.editTags
                                                onTextEdited: { win.editTags = text; win.editDirty = true }
                                            }
                                        }

                                        // Cleanly framed multiline body editor (static inner placeholder so Material never floats it over the border)
                                        Rectangle {
                                            Layout.fillWidth: true
                                            Layout.minimumHeight: 260
                                            implicitHeight: Math.max(260, localBodyField.implicitHeight + 24)
                                            radius: Math.min(6, theme.radius)
                                            color: win.surfaceColor
                                            border.width: localBodyField.activeFocus ? 2 : 1
                                            border.color: localBodyField.activeFocus ? theme.accent : win.subtleBorder

                                            Label {
                                                anchors.left: parent.left
                                                anchors.right: parent.right
                                                anchors.top: parent.top
                                                anchors.margins: 12
                                                visible: localBodyField.text.length === 0
                                                text: qsTr("Body (commands, rules, notes, or cloned guide)")
                                                textFormat: Text.PlainText
                                                wrapMode: Text.Wrap
                                                font.family: theme.fontFamily
                                                font.pixelSize: win.px(11)
                                                color: win.mutedColor
                                                opacity: 0.72
                                            }

                                            TextArea {
                                                id: localBodyField
                                                objectName: "localBodyField"
                                                anchors.fill: parent
                                                topPadding: 12
                                                bottomPadding: 12
                                                leftPadding: 12
                                                rightPadding: 12
                                                background: Item {}
                                                wrapMode: TextArea.Wrap
                                                font.family: theme.fontFamily
                                                font.pixelSize: win.px(11)
                                                color: theme.foreground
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
                }

                // ==================== MODE 2: MAINTENANCE & PACKS ====================
                Item {
                    Flickable {
                        anchors.fill: parent
                        anchors.margins: 18
                        contentWidth: width
                        contentHeight: maintCol.implicitHeight + 12
                        clip: true
                        ScrollBar.vertical: ScrollBar {}

                        ColumnLayout {
                            id: maintCol
                            width: parent.width
                            spacing: 14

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
                                    border.color: win.subtleBorder
                                    implicitHeight: upCard.implicitHeight + 26

                                    ColumnLayout {
                                        id: upCard
                                        anchors.fill: parent
                                        anchors.margins: 13
                                        spacing: 7

                                        RowLayout {
                                            Layout.fillWidth: true
                                            Label {
                                                Layout.fillWidth: true
                                                text: qsTr("Upstream Store (Read-Only)")
                                                textFormat: Text.PlainText
                                                font.pixelSize: win.px(12)
                                                font.weight: Font.DemiBold
                                                font.letterSpacing: 0.2
                                                color: theme.foreground
                                            }
                                            UiBtn {
                                                compact: true
                                                subtle: true
                                                visible: !!(backend.packStatus.upstreamSha256 && backend.packStatus.upstreamSha256 !== "")
                                                text: qsTr("Copy SHA")
                                                onClicked: backend.copyToClipboard(backend.packStatus.upstreamSha256)
                                            }
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            wrapMode: Text.WrapAnywhere
                                            font.pixelSize: win.px(10.5)
                                            color: win.mutedColor
                                            text: backend.packStatus.upstreamPath || qsTr("Not configured")
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: win.px(11)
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
                                            font.pixelSize: win.px(10.5)
                                            font.family: theme.fontFamily
                                            color: win.mutedColor
                                            elide: Text.ElideMiddle
                                            text: "SHA-256: " + (backend.packStatus.upstreamSha256 || "n/a")
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: win.px(10.5)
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
                                    border.color: win.subtleBorder
                                    implicitHeight: locCard.implicitHeight + 26

                                    ColumnLayout {
                                        id: locCard
                                        anchors.fill: parent
                                        anchors.margins: 13
                                        spacing: 7

                                        Label {
                                            text: qsTr("Local Store (Read-Write) & Install")
                                            textFormat: Text.PlainText
                                            font.pixelSize: win.px(12)
                                            font.weight: Font.DemiBold
                                            font.letterSpacing: 0.2
                                            color: theme.foreground
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            wrapMode: Text.WrapAnywhere
                                            font.pixelSize: win.px(10.5)
                                            color: win.mutedColor
                                            text: backend.packStatus.localPath || qsTr("Not configured")
                                        }
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: win.px(11)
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
                                            font.pixelSize: win.px(11)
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

                                UiBtn {
                                    objectName: "verifyHashBtn"
                                    enabled: !backend.busy
                                    text: qsTr("Verify Hash & Integrity")
                                    onClicked: backend.runVerifyHash()
                                }
                                UiBtn {
                                    objectName: "checkUpdatesBtn"
                                    enabled: !backend.busy
                                    accentFill: true
                                    text: qsTr("Check Upstream Updates")
                                    onClicked: backend.runCheckUpdates()
                                }
                                UiBtn {
                                    objectName: "rebuildApplyBtn"
                                    enabled: !backend.busy
                                    text: qsTr("Rebuild & Apply")
                                    onClicked: win.askMaintConfirm(
                                        "rebuild",
                                        qsTr("Rebuild and apply upstream.db?"),
                                        qsTr("This rebuilds upstream.db from the local repository and updates user skill symlinks. Your local.db entries are preserved."),
                                        ""
                                    )
                                }
                                UiBtn {
                                    objectName: "pullRebuildBtn"
                                    enabled: !backend.busy
                                    text: qsTr("Pull & Rebuild")
                                    onClicked: win.askMaintConfirm(
                                        "pull-rebuild",
                                        qsTr("Pull upstream commits and rebuild?"),
                                        qsTr("This runs git pull --ff-only in the pack repository, rebuilds upstream.db, and refreshes user skill symlinks. Your local.db entries are preserved."),
                                        ""
                                    )
                                }
                                UiBtn {
                                    objectName: "discoverSaveBtn"
                                    enabled: !backend.busy
                                    text: qsTr("Refresh Device Snapshot")
                                    onClicked: win.askMaintConfirm(
                                        "discover",
                                        qsTr("Refresh host device snapshot?"),
                                        qsTr("This inspects host hardware and OS info (read-only) and overwrites local:host-snapshot in local.db."),
                                        ""
                                    )
                                }
                                UiBtn {
                                    objectName: "installRoutersBtn"
                                    enabled: !backend.busy
                                    text: qsTr("Install Skill Routers")
                                    onClicked: win.askMaintConfirm(
                                        "install-routers",
                                        qsTr("Install skill routers?"),
                                        qsTr("This runs install.sh to update ~/.local/bin/tdos and user skill symlinks. /usr/share/omarchy is never modified."),
                                        ""
                                    )
                                }
                                UiBtn {
                                    enabled: !backend.busy
                                    text: qsTr("+ Register Pack")
                                    onClicked: addPackDialog.open()
                                }
                            }

                            // Registered packs list
                            Rectangle {
                                Layout.fillWidth: true
                                radius: Math.min(6, theme.radius)
                                color: win.surfaceColor
                                border.color: win.subtleBorder
                                implicitHeight: packsCol.implicitHeight + 26

                                ColumnLayout {
                                    id: packsCol
                                    anchors.fill: parent
                                    anchors.margins: 13
                                    spacing: 8

                                    Label {
                                        text: qsTr("Registered Opinionated AI Packs (%1)").arg(backend.packs.length)
                                        textFormat: Text.PlainText
                                        font.pixelSize: win.px(12)
                                        font.weight: Font.DemiBold
                                        font.letterSpacing: 0.2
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
                                            UiBtn {
                                                compact: true
                                                subtle: true
                                                enabled: modelData.id !== backend.activePackId
                                                text: modelData.id === backend.activePackId ? qsTr("Active") : qsTr("Switch")
                                                onClicked: backend.selectPack(modelData.id)
                                            }
                                            UiBtn {
                                                compact: true
                                                subtle: true
                                                destructive: true
                                                visible: backend.packs.length > 1
                                                text: qsTr("Remove")
                                                onClicked: win.askMaintConfirm(
                                                    "remove-pack",
                                                    qsTr("Remove registered pack?"),
                                                    qsTr("Unregister %1 from Opinionated AI's pack list? No database files on disk will be deleted.").arg(modelData.name),
                                                    modelData.id
                                                )
                                            }
                                        }
                                    }
                                }
                            }

                            // Live backend command output log
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.minimumHeight: 180
                                radius: Math.min(6, theme.radius)
                                color: win.surfaceColor
                                border.color: win.subtleBorder
                                implicitHeight: Math.max(180, logCol.implicitHeight + 26)

                                ColumnLayout {
                                    id: logCol
                                    anchors.fill: parent
                                    anchors.margins: 13
                                    spacing: 8

                                    RowLayout {
                                        Layout.fillWidth: true
                                        Label {
                                            Layout.fillWidth: true
                                            textFormat: Text.PlainText
                                            font.pixelSize: win.px(12)
                                            font.weight: Font.DemiBold
                                            font.letterSpacing: 0.2
                                            color: theme.foreground
                                            text: backend.busy
                                                ? qsTr("Running: %1...").arg(backend.busyAction)
                                                : qsTr("Backend Output")
                                        }
                                        UiBtn {
                                            compact: true
                                            subtle: true
                                            text: qsTr("Clear")
                                            onClicked: backend.clearLog()
                                        }
                                    }

                                    TextEdit {
                                        Layout.fillWidth: true
                                        readOnly: true
                                        selectByMouse: true
                                        wrapMode: TextEdit.Wrap
                                        textFormat: TextEdit.PlainText
                                        font.family: theme.fontFamily
                                        font.pixelSize: win.px(11)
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

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: win.borderColor
                opacity: 0.45
            }

            // Bottom subtle status bar (fixed height so nothing shifts layout)
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 28
                color: win.surfaceColor

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 14
                    anchors.rightMargin: 14

                    Label {
                        Layout.fillWidth: true
                        textFormat: Text.PlainText
                        font.pixelSize: win.px(10)
                        color: win.mutedColor
                        elide: Text.ElideRight
                        text: backend.busy
                            ? qsTr("Working: %1...").arg(backend.busyAction)
                            : (backend.notice !== "" ? backend.notice : qsTr("1/2/3 tabs · / search · Ctrl+N new · Ctrl+S save · Esc cancel · ? help"))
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
        title: qsTr("Register Opinionated AI Pack")
        Material.roundedScale: theme.radius
        background: Rectangle {
            color: theme.background
            border.color: win.subtleBorder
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
            spacing: 12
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
            border.color: win.subtleBorder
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

    // Confirmation dialog for change-driving Maintenance actions
    Dialog {
        id: maintConfirmDialog
        objectName: "maintConfirmDialog"
        anchors.centerIn: Overlay.overlay
        modal: true
        title: win.pendingMaintTitle
        Material.roundedScale: theme.radius
        background: Rectangle {
            color: theme.background
            border.color: win.subtleBorder
            radius: theme.radius
        }
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: win.runConfirmedMaintAction()
        onRejected: {
            win.pendingMaintAction = ""
            win.pendingRemovePackId = ""
            focusSink.forceActiveFocus()
        }

        Item {
            implicitWidth: 380
            implicitHeight: maintConfirmLbl.implicitHeight
            LayoutMirroring.enabled: win.rightToLeft
            LayoutMirroring.childrenInherit: true

            Label {
                id: maintConfirmLbl
                anchors.left: parent.left
                anchors.right: parent.right
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                color: theme.foreground
                text: win.pendingMaintBody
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
            border.color: win.subtleBorder
            radius: theme.radius
        }

        ColumnLayout {
            implicitWidth: 370
            spacing: 6
            LayoutMirroring.enabled: win.rightToLeft
            LayoutMirroring.childrenInherit: true

            Label {
                text: qsTr("Keyboard Shortcuts")
                textFormat: Text.PlainText
                font.weight: Font.DemiBold
                font.pixelSize: win.px(14)
                color: theme.foreground
            }
            Label { text: qsTr("1 / 2 / 3  Switch Upstream, Local, Maintenance"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("/ or Ctrl+K  Focus search"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Up / Down  Move through list"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Ctrl+N  Create new local entry"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Ctrl+S  Save active local entry"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Esc  Cancel draft or close detail"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("? or F1  Show this help"); textFormat: Text.PlainText; color: theme.foreground }
            Label { text: qsTr("Q or Ctrl+Q  Quit"); textFormat: Text.PlainText; color: theme.foreground }
        }
    }
}
