// The chapter text of the built-in reader. Drawn by Qt itself, because the
// browser engine can't keep up with screens faster than 60 Hz.
import QtQuick

Rectangle {
    id: root

    property string heading: ""
    property var blocks: []
    property int fontSize: 20
    property int columnWidth: 760
    property string fontFamily: "serif"
    property color textColor: "#d5d7db"
    property color titleColor: "#d8b04a"
    property color barColor: "#3d4350"
    property real stiffness: 28

    // How far down the chapter you are, from 0 to 1
    readonly property real part: range > 0 ? page.contentY / range : 0
    readonly property real range: Math.max(0, page.contentHeight - page.height)
    // A place to go to as soon as the text is laid out (-1: none)
    property real wantedPart: -1

    function show(chapter) {
        const data = JSON.parse(chapter)
        glide.stop()
        wantedPart = -1
        blocks = []
        page.contentY = 0
        heading = data.heading
        blocks = data.blocks
        goTo(data.part)
    }

    function goTo(newPart) {
        glide.stop()
        wantedPart = newPart
        applyWanted()
    }

    function applyWanted() {
        if (wantedPart >= 0) { page.contentY = snap(wantedPart * range) }
    }

    // Text is sharpest on whole screen pixels
    function snap(y) {
        const scale = Screen.devicePixelRatio
        return Math.round(y * scale) / scale
    }

    function wheel(notches) { moveBy(-notches * 110) }

    // Touchpads: the page moves exactly with the fingers
    function drag(pixels) {
        glide.stop()
        wantedPart = -1
        page.contentY = Math.max(0, Math.min(page.contentY - pixels, range))
    }

    function moveBy(amount) {
        moveTo((glide.running ? glide.target : page.contentY) + amount)
    }

    function moveTo(y) {
        wantedPart = -1
        glide.target = Math.max(0, Math.min(y, range))
        if (!glide.running) {
            glide.position = page.contentY
            glide.speed = 0
            glide.start()
        }
    }

    // Returns true if the key was used
    function key(code, shift) {
        const screenful = page.height * 0.88
        if (code === Qt.Key_Down) { moveBy(77) }
        else if (code === Qt.Key_Up) { moveBy(-77) }
        else if (code === Qt.Key_PageDown || (code === Qt.Key_Space && !shift)) { moveBy(screenful) }
        else if (code === Qt.Key_PageUp || code === Qt.Key_Space) { moveBy(-screenful) }
        else if (code === Qt.Key_Home) { moveTo(0) }
        else if (code === Qt.Key_End) { moveTo(range) }
        else { return false }
        return true
    }

    onRangeChanged: applyWanted()

    // The page follows a target like a weight on a damped spring, so it starts
    // and stops softly and quick turns of the wheel add up
    FrameAnimation {
        id: glide
        property real target: 0
        property real position: 0
        property real speed: 0
        // Never slower than this (pixels per second), or it crawls to a stop
        readonly property real slowest: 180

        onTriggered: {
            const seconds = Math.min(frameTime, 0.05)
            if (seconds <= 0) { return }
            const distance = position - target
            const change = (speed + root.stiffness * distance) * seconds
            const fade = Math.exp(-root.stiffness * seconds)
            let left = (distance + change) * fade
            speed = (speed - root.stiffness * change) * fade
            if (Math.abs(speed) < slowest && Math.abs(distance) < 40) {
                left = Math.sign(distance) * Math.min(Math.abs(left), Math.max(0, Math.abs(distance) - slowest * seconds))
            }
            if (Math.abs(left) < 0.5 || Math.sign(left) !== Math.sign(distance)) {
                position = target
                speed = 0
                stop()
            } else {
                position = target + left
            }
            page.contentY = root.snap(position)
        }
    }

    Flickable {
        id: page
        objectName: "page"
        anchors.fill: parent
        contentWidth: width
        contentHeight: column.height + 168
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        interactive: false

        Column {
            id: column
            objectName: "column"
            x: Math.round((page.width - width) / 2)
            y: 48
            width: Math.min(root.columnWidth, page.width - 48)
            spacing: Math.round(root.fontSize * 1.1)

            Text {
                width: parent.width
                bottomPadding: Math.round(root.fontSize * 1.1)
                text: root.heading
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: root.titleColor
                font.family: root.fontFamily
                font.pixelSize: Math.round(root.fontSize * 1.4)
                renderType: Text.NativeRendering
            }

            Repeater {
                model: root.blocks
                delegate: Loader {
                    required property var modelData
                    width: column.width
                    sourceComponent: modelData.kind === "image" ? imageBlock
                        : modelData.kind === "rule" ? ruleBlock : textBlock
                }
            }
        }
    }

    Component {
        id: textBlock
        Text {
            text: parent.modelData.text
            // StyledText is faster, RichText knows tables and lists
            textFormat: parent.modelData.kind === "rich" ? Text.RichText : Text.StyledText
            wrapMode: Text.Wrap
            color: root.textColor
            font.family: root.fontFamily
            font.pixelSize: root.fontSize
            lineHeightMode: Text.FixedHeight
            lineHeight: Math.round(root.fontSize * 1.75)
            renderType: Text.NativeRendering
        }
    }

    Component {
        id: ruleBlock
        Item {
            height: root.fontSize
            Rectangle {
                anchors.centerIn: parent
                width: parent.width / 3
                height: 1
                color: root.barColor
            }
        }
    }

    Component {
        id: imageBlock
        Item {
            height: picture.status === Image.Ready ? picture.height : note.height
            Image {
                id: picture
                source: parent.parent.modelData.text
                width: Math.min(implicitWidth, parent.width)
                height: implicitWidth > 0 ? width * implicitHeight / implicitWidth : 0
                asynchronous: true
                anchors.horizontalCenter: parent.horizontalCenter
            }
            Text {
                id: note
                visible: picture.status !== Image.Ready
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: picture.status === Image.Error
                    ? "There's an image here. Turn off Reader mode to see it." : "Loading image\u2026"
                color: root.barColor
                font.pixelSize: Math.round(root.fontSize * 0.8)
            }
        }
    }

    Rectangle {
        id: bar
        objectName: "bar"
        visible: root.range > 0
        anchors.right: parent.right
        anchors.rightMargin: 3
        width: 9
        radius: 4
        color: barArea.containsMouse || barArea.pressed ? root.textColor : root.barColor
        opacity: barArea.containsMouse || barArea.pressed ? 0.6 : 1
        height: Math.max(48, page.height * page.height / Math.max(1, page.contentHeight))
        y: root.part * (page.height - height)
    }

    MouseArea {
        id: barArea
        anchors.right: parent.right
        width: 18
        height: parent.height
        hoverEnabled: true
        property real grab: 0

        function follow(y) {
            const space = page.height - bar.height
            if (space > 0) { root.moveTo((y - grab) / space * root.range) }
        }
        onPressed: mouse => {
            const inside = mouse.y >= bar.y && mouse.y <= bar.y + bar.height
            grab = inside ? mouse.y - bar.y : bar.height / 2
            follow(mouse.y)
        }
        onPositionChanged: mouse => { if (pressed) { follow(mouse.y) } }
    }
}
