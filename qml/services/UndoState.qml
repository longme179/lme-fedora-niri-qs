// Pattern adapted from snowarch/iNiR services/Undo.qml @ edca6cc (GPL-3.0; no upstream code redistributed, see THIRD_PARTY.md).
pragma Singleton
pragma ComponentBehavior: Bound
import QtQuick

QtObject {
    id: root

    signal offered(string text)

    property string label: ""
    readonly property bool pending: _undo !== null
    property var _undo: null
    property var _commit: null

    function offer(text, undo, commit) {
        settle();
        _undo = undo || null;
        _commit = commit || null;
        label = text;
        offered(text);
    }

    function undo() {
        const back = _undo;
        if (!back) return false;
        _undo = null;
        _commit = null;
        label = "";
        back();
        return true;
    }

    function settle() {
        const finish = _commit;
        _undo = null;
        _commit = null;
        label = "";
        if (finish) finish();
    }
}
