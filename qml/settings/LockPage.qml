pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../components"
import "../theme"

ColumnLayout {
    id: root
    spacing: 20

    SettingsCard {
        title: "Lock screen"
        description: "The shell's own ext-session-lock screen (Super+L). Wallpaper comes from the desktop; blur and widgets follow these choices."
        PreferenceSwitch {
            title: "Blur the lock wallpaper"
            detail: "Soft MultiEffect blur behind the lock screen. Turns off automatically while battery saver is on."
            preference: "lockBlur"
        }
        PreferenceSwitch {
            title: "Show weather on the lock screen"
            detail: "The bottom-left readout. Set a location in Settings → Weather first."
            preference: "lockWeather"
        }
        PreferenceSwitch {
            title: "Show the media card"
            detail: "Cover art and playback controls while something is playing."
            preference: "lockMediaWidget"
        }
        LabelText {
            text: "Keep an escape hatch ready:"
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: Theme.labelSize
        }
        LabelText {
            text: "loginctl unlock-sessions\nquickshell -c lme-shell ipc call lock deactivate"
            Layout.fillWidth: true; wrapMode: Text.WrapAnywhere; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: Theme.labelSize
        }
    }

    SettingsCard {
        title: "Keyring"
        PreferenceSwitch {
            title: "Unlock the keyring with the password"
            detail: "Feed the accepted lock password to the login keyring, so secrets are ready right after unlock."
            preference: "lockKeyringUnlock"
        }
        LabelText {
            text: "Uses the session's gnome-keyring; the password never leaves the unlock attempt."
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted
        }
    }
}
