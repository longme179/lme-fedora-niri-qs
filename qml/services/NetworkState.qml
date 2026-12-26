pragma Singleton
import QtQuick
import Quickshell.Networking
import "NativeCache.js" as NativeCache
import "WifiModel.js" as WifiModel

QtObject {
    id: root

    readonly property var devices: Networking.devices.values

    readonly property var wifi: devices.filter(device => device.type === DeviceType.Wifi)
        .find(device => device.connected) || devices.find(device => device.type === DeviceType.Wifi) || null
    readonly property var wired: devices.find(device => device.type === DeviceType.Wired) || null

    property bool watching: false
    property var scannerDevice: null
    property var allSavedProfiles: []
    property string activeIp4: ""
    property CommandRunner metaRunner: CommandRunner {}
    property CommandRunner forgetRunner: CommandRunner {}
    property Timer metaRefreshDelay: Timer {
        interval: 500
        repeat: false
        onTriggered: if (root.watching) root.refreshMetadata()
    }
    property Connections wifiStateWatch: Connections {
        target: root.wifi
        function onConnectedChanged() {
            if (!root.wifi || !root.wifi.connected)
                root.activeIp4 = "";
            if (root.watching)
                root.metaRefreshDelay.restart();
        }
    }
    property Connections radioStateWatch: Connections {
        target: Networking
        function onWifiEnabledChanged() {
            if (!Networking.wifiEnabled)
                root.activeIp4 = "";
            if (root.watching)
                root.metaRefreshDelay.restart();
        }
    }
    onWatchingChanged: {
        applyScanner();
        if (watching) refreshMetadata();
    }
    onWifiChanged: {
        applyScanner();
        if (watching) refreshMetadata();
    }
    function applyScanner() {
        const device = watching ? wifi : null;
        if (scannerDevice === device) return;
        if (scannerDevice) scannerDevice.scannerEnabled = false;
        scannerDevice = device;
        if (device) device.scannerEnabled = true;
    }

    function refreshMetadata() {
        metaRunner.dispatch("wifiSavedList", ["nmcli", "-t", "-f", "UUID,NAME,TYPE", "connection", "show"], 4000, 131072, (ok, out) => {
            if (ok) root.allSavedProfiles = WifiModel.parseSavedWifiProfiles(out);
        });
        const devName = wifi && wifi.connected && Networking.wifiEnabled ? String(wifi.name || "") : "";
        if (!devName) {
            activeIp4 = "";
            return;
        }
        metaRunner.dispatch("wifiActiveDetails", ["nmcli", "-t", "-f", "IP4.ADDRESS,IP4.GATEWAY", "device", "show", devName], 4000, 32768, (ok, out) => {
            if (ok) root.activeIp4 = WifiModel.parseActiveWifiDetails(out).ip4;
        });
    }

    readonly property var emptyList: []
    readonly property var state: {
        const section = {available: true, enabled: Networking.wifiEnabled, connected: false,
                         wifiConnected: false, ssid: "", strength: null, device: wifi ? wifi.name : "",
                         activeIp4: "", networks: emptyList, saved: emptyList, allSaved: emptyList};
        for (const device of devices)
            if (device.connected) {
                section.connected = true;
                if (device.type === DeviceType.Wired) section.ssid = "Ethernet";
            }
        if (wifi && wifi.connected && Networking.wifiEnabled) {
            const active = wifi.networks.values.find(network => network.connected) || null;
            section.wifiConnected = true;
            section.ssid = active ? active.name : "";
            section.strength = active ? Math.round(active.signalStrength * 100) : null;
            section.activeIp4 = activeIp4;
        }
        if (watching) {
            section.networks = networksList();
            section.saved = savedList();
            section.allSaved = allSavedProfiles.length ? allSavedProfiles : section.saved;
        }
        return NativeCache.dedupeNetwork(section);
    }

    function networksList() {
        if (!wifi) return [];
        const rows = [];
        for (const network of wifi.networks.values) {
            if (!network.name) continue;
            const settingsList = network.nmSettings || [];
            const firstSaved = settingsList.length ? settingsList[0] : null;
            rows.push({ssid: network.name, strength: bandStrength(network.signalStrength),
                       connected: network.connected === true,
                       saved: settingsList.length > 0,
                       savedUuid: firstSaved ? firstSaved.uuid : "",
                       security: securityName(network.security), secured: isSecured(network.security),
                       enterprise: isEnterprise(network.security), bssid: ""});
        }
        rows.sort((a, b) => {
            if (a.connected !== b.connected) return a.connected ? -1 : 1;
            if (a.saved !== b.saved) return a.saved ? -1 : 1;
            return b.strength - a.strength || a.ssid.localeCompare(b.ssid);
        });
        return rows.slice(0, 60);
    }

    function bandStrength(signalStrength) {
        return Math.round(Math.round(signalStrength * 100) / 8) * 8;
    }

    // Quickshell 0.3.2 does not enumerate hotspot (ap) mode profiles.
    function savedList() {
        if (!wifi) return [];
        const rows = [];
        for (const network of wifi.networks.values)
            for (const settings of network.nmSettings || [])
                rows.push({uuid: settings.uuid, name: settings.id});
        rows.sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()) || a.uuid.localeCompare(b.uuid));
        return rows;
    }

    function securityName(security) {
        switch (security) {
        case WifiSecurityType.Wpa3SuiteB192: return "WPA3";
        case WifiSecurityType.Sae: return "WPA3";
        case WifiSecurityType.Wpa2Eap: return "WPA2 Enterprise";
        case WifiSecurityType.Wpa2Psk: return "WPA2";
        case WifiSecurityType.WpaEap: return "WPA Enterprise";
        case WifiSecurityType.WpaPsk: return "WPA";
        case WifiSecurityType.StaticWep: return "WEP";
        case WifiSecurityType.DynamicWep: return "WEP";
        case WifiSecurityType.Leap: return "LEAP";
        case WifiSecurityType.Owe: return "OWE";
        default: return "";
        }
    }
    function isSecured(security) {
        return security !== WifiSecurityType.Open && security !== WifiSecurityType.Unknown;
    }
    function isEnterprise(security) {
        return security === WifiSecurityType.Wpa2Eap || security === WifiSecurityType.WpaEap
            || security === WifiSecurityType.Leap || security === WifiSecurityType.DynamicWep;
    }

    // Qt 6 V4 lacks TextEncoder; each %XX escape in encodeURIComponent is one UTF-8 byte.
    function utf8Length(text) {
        const escaped = encodeURIComponent(text);
        let percents = 0;
        for (let index = 0; index < escaped.length; index++)
            if (escaped.charAt(index) === "%") percents++;
        return escaped.length - 2 * percents;
    }

    function passwordProblem(password, security, forConnect) {
        const nul = String.fromCharCode(0);
        if (typeof password !== "string" || password.length > 128
                || password.indexOf("\r") >= 0 || password.indexOf("\n") >= 0 || password.indexOf(nul) >= 0)
            return "Invalid Wi-Fi password";
        if (!password || !forConnect) return "";
        if (security !== WifiSecurityType.WpaPsk && security !== WifiSecurityType.Wpa2Psk) return "";
        const bytes = utf8Length(password);
        if (bytes >= 8 && bytes <= 63) return "";
        if (bytes === 64 && /^[0-9a-fA-F]{64}$/.test(password)) return "";
        return "WPA/WPA2 passwords need 8–63 bytes or 64 hexadecimal digits.";
    }

    readonly property var handledActions: ["wifiScan", "wifiConnect", "wifiSaved", "wifiDisconnect", "wifiForget", "wifiToggle"]
    function handles(action) { return handledActions.includes(action); }

    function perform(action, request, done) {
        if (action === "wifiToggle") {
            const nextEnabled = !Networking.wifiEnabled;
            if (!nextEnabled) activeIp4 = "";
            Networking.wifiEnabled = nextEnabled;
            return done(true, "Wi-Fi toggled");
        }
        if (!wifi) return done(false, "No Wi-Fi adapter is available");
        if (action === "wifiScan") {
            wifi.scannerEnabled = false;
            wifi.scannerEnabled = true;  // false->true re-arms RequestScan (rate-limited ~10 s)
            if (!watching) wifi.scannerEnabled = false;
            return done(true, "Wi-Fi scan requested");
        }
        if (action === "wifiDisconnect") {
            wifi.disconnect();
            activeIp4 = "";
            if (watching) metaRefreshDelay.restart();
            return done(true, "Wi-Fi disconnected");
        }
        if (action === "wifiForget") {
            const targetUuid = String(request.uuid || "").trim();
            const normUuid = targetUuid.toLowerCase();
            const settings = findSettings(targetUuid);
            if (settings) {
                allSavedProfiles = allSavedProfiles.filter(p => !p || String(p.uuid || "").toLowerCase() !== normUuid);
                settings.forget();
                if (watching) metaRefreshDelay.restart();
                return done(true, "Saved network removed");
            }
            if (!WifiModel.UUID_RE.test(targetUuid))
                return done(false, "Saved network is no longer available");
            forgetRunner.dispatch("wifiForget", ["nmcli", "connection", "delete", "uuid", targetUuid], 6000, 16384, (ok, _out, err) => {
                if (ok)
                    allSavedProfiles = allSavedProfiles.filter(p => !p || String(p.uuid || "").toLowerCase() !== normUuid);
                if (watching) metaRefreshDelay.restart();
                done(ok, ok ? "Saved network removed" : (err || "Could not remove saved network"));
            });
            return;
        }
        const saved = action === "wifiSaved";
        const network = saved
            ? (findNetworkByUuid(String(request.uuid || "")) || findNetworkBySsid(String(request.ssid || "")))
            : findNetworkBySsid(String(request.ssid || ""));
        if (!network) return done(false, saved ? "Saved network is no longer available" : "Network is no longer visible; scan again");
        if (isEnterprise(network.security))
            return done(false, "Enterprise Wi-Fi needs a certificate or account. Use Advanced network settings.");
        const problem = passwordProblem(request.password, network.security, !saved);
        if (problem) return done(false, problem);
        beginConnect(network, request.password || "", done);
    }

    function findSettings(uuid) {
        if (!wifi || !uuid) return null;
        const target = String(uuid).toLowerCase();
        for (const network of wifi.networks.values)
            for (const settings of network.nmSettings || [])
                if (String(settings.uuid || "").toLowerCase() === target) return settings;
        return null;
    }
    function findNetworkByUuid(uuid) {
        if (!wifi || !uuid) return null;
        const target = String(uuid).toLowerCase();
        for (const network of wifi.networks.values)
            for (const settings of network.nmSettings || [])
                if (String(settings.uuid || "").toLowerCase() === target) return network;
        return null;
    }
    function findNetworkBySsid(ssid) {
        if (!wifi || !ssid) return null;
        return wifi.networks.values.find(network => network.name === ssid) || null;
    }

    property var connectTarget: null
    property var connectDone: null
    property bool connectHadPassword: false
    property Timer connectTimeout: Timer {
        interval: 45000
        onTriggered: root.finishConnect(false, "Wi-Fi connection timed out. Check the signal and try again.")
    }
    property Connections connectWatch: Connections {
        target: root.connectTarget
        function onStateChanged() {
            if (root.connectTarget && root.connectTarget.connected) root.finishConnect(true, "Wi-Fi connected");
        }
        function onConnectionFailed(reason) { root.failConnect(reason); }
    }
    function beginConnect(network, password, done) {
        connectTarget = network; connectDone = done; connectHadPassword = !!password;
        connectTimeout.restart();
        if (password) network.connectWithPsk(password); else network.connect();
        if (network.connected) finishConnect(true, "Wi-Fi connected");
    }
    function finishConnect(ok, message, extra) {
        const done = connectDone;
        connectTarget = null; connectDone = null; connectHadPassword = false;
        connectTimeout.stop();
        if (ok && watching) refreshMetadata();
        if (done) done(ok, message, extra);
    }
    function failConnect(reason) {
        const ssid = connectTarget ? String(connectTarget.name || "") : "";
        if (reason === ConnectionFailReason.NoSecrets)
            return finishConnect(false, connectHadPassword ? "Wi-Fi needs a valid password. Check it and try again."
                                                           : "Enter a Wi-Fi password to connect.", {needsPassword: true, ssid: ssid});
        if (reason === ConnectionFailReason.WifiClientDisconnected || reason === ConnectionFailReason.WifiClientFailed)
            return finishConnect(false, "Wi-Fi needs a valid password. Check it and try again.", {needsPassword: true, ssid: ssid});
        if (reason === ConnectionFailReason.WifiAuthTimeout)
            return finishConnect(false, "Wi-Fi authentication did not finish. Check the password or signal and try again.", {needsPassword: true, ssid: ssid});
        finishConnect(false, "Wi-Fi connection timed out. Check the signal and try again.");
    }
}
