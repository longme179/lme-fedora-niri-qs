.pragma library

// Shared 24x24 SVG path definitions for ShellIcon (stroke + optional fill).
// Stored in a pragma library so all ShellIcon instances share one immutable table
// without per-icon Canvas FBO allocations or CPU rasterization on color changes.
const CLOUD = "M 6 16 C -1 16 0 8 6 8 C 8 1 17 2 18 9 C 25 9 24 16 18 16 Z";
const BELL = "M 5 17 L 7 14 L 7 9 C 7 2.5 17 2.5 17 9 L 17 14 L 19 17 Z M 10 20 C 10.8 21.4 13.2 21.4 14 20";

const ICONS = {
    "power": {
        stroke: "M 16.00 6.07 A 8 8 0 1 1 8.00 6.07 M 12 2 L 12 12",
        fill: ""
    },
    "camera": {
        stroke: "M 5 5 H 14 A 2 2 0 0 1 16 7 V 17 A 2 2 0 0 1 14 19 H 5 A 2 2 0 0 1 3 17 V 7 A 2 2 0 0 1 5 5 Z M 16 9 L 22 6 L 22 18 L 16 15 Z",
        fill: ""
    },
    "screen-share": {
        stroke: "M 4 3 H 20 A 2 2 0 0 1 22 5 V 16 A 2 2 0 0 1 20 18 H 4 A 2 2 0 0 1 2 16 V 5 A 2 2 0 0 1 4 3 Z M 8 22 H 16 M 12 18 V 22",
        fill: ""
    },
    "record": {
        stroke: "M 20 12 A 8 8 0 1 0 4 12 A 8 8 0 1 0 20 12 Z",
        fill: "M 16 12 A 4 4 0 1 0 8 12 A 4 4 0 1 0 16 12 Z"
    },
    "clipboard": {
        stroke: "M 7 4 H 17 A 2 2 0 0 1 19 6 V 20 A 2 2 0 0 1 17 22 H 7 A 2 2 0 0 1 5 20 V 6 A 2 2 0 0 1 7 4 Z M 9 11 H 15 M 9 15 H 15 M 9 18 H 15",
        fill: "M 10 2 H 14 A 1 1 0 0 1 15 3 V 6 A 1 1 0 0 1 14 7 H 10 A 1 1 0 0 1 9 6 V 3 A 1 1 0 0 1 10 2 Z"
    },
    "lock": {
        stroke: "M 7 10 H 17 A 2 2 0 0 1 19 12 V 19 A 2 2 0 0 1 17 21 H 7 A 2 2 0 0 1 5 19 V 12 A 2 2 0 0 1 7 10 Z M 8 10 V 7 A 4 4 0 0 1 16 7 V 10 M 12 14 V 17",
        fill: ""
    },
    "applications": {
        stroke: "M 5.4 4 H 8.6 A 1.4 1.4 0 0 1 10 5.4 V 8.6 A 1.4 1.4 0 0 1 8.6 10 H 5.4 A 1.4 1.4 0 0 1 4 8.6 V 5.4 A 1.4 1.4 0 0 1 5.4 4 Z M 5.4 14 H 8.6 A 1.4 1.4 0 0 1 10 15.4 V 18.6 A 1.4 1.4 0 0 1 8.6 20 H 5.4 A 1.4 1.4 0 0 1 4 18.6 V 15.4 A 1.4 1.4 0 0 1 5.4 14 Z M 15.4 4 H 18.6 A 1.4 1.4 0 0 1 20 5.4 V 8.6 A 1.4 1.4 0 0 1 18.6 10 H 15.4 A 1.4 1.4 0 0 1 14 8.6 V 5.4 A 1.4 1.4 0 0 1 15.4 4 Z M 15.4 14 H 18.6 A 1.4 1.4 0 0 1 20 15.4 V 18.6 A 1.4 1.4 0 0 1 18.6 20 H 15.4 A 1.4 1.4 0 0 1 14 18.6 V 15.4 A 1.4 1.4 0 0 1 15.4 14 Z",
        fill: ""
    },
    "overview": {
        stroke: "M 5 4 H 9 A 2 2 0 0 1 11 6 V 18 A 2 2 0 0 1 9 20 H 5 A 2 2 0 0 1 3 18 V 6 A 2 2 0 0 1 5 4 Z M 5 9 H 9 M 15 4 H 19 A 2 2 0 0 1 21 6 V 18 A 2 2 0 0 1 19 20 H 15 A 2 2 0 0 1 13 18 V 6 A 2 2 0 0 1 15 4 Z M 15 9 H 19",
        fill: ""
    },
    "image": {
        stroke: "M 5 4 H 19 A 2 2 0 0 1 21 6 V 18 A 2 2 0 0 1 19 20 H 5 A 2 2 0 0 1 3 18 V 6 A 2 2 0 0 1 5 4 Z M 5 18 L 11 12 L 14 15 L 17 11 L 20 14",
        fill: "M 10 9 A 2 2 0 1 0 6 9 A 2 2 0 1 0 10 9 Z"
    },
    "tray": {
        stroke: "M 8 17 L 12 21 L 16 17",
        fill: "M 6.1 5 A 1.1 1.1 0 1 0 3.9 5 A 1.1 1.1 0 1 0 6.1 5 Z M 6.1 11 A 1.1 1.1 0 1 0 3.9 11 A 1.1 1.1 0 1 0 6.1 11 Z M 12.1 5 A 1.1 1.1 0 1 0 9.9 5 A 1.1 1.1 0 1 0 12.1 5 Z M 12.1 11 A 1.1 1.1 0 1 0 9.9 11 A 1.1 1.1 0 1 0 12.1 11 Z M 18.1 5 A 1.1 1.1 0 1 0 15.9 5 A 1.1 1.1 0 1 0 18.1 5 Z M 18.1 11 A 1.1 1.1 0 1 0 15.9 11 A 1.1 1.1 0 1 0 18.1 11 Z"
    },
    "settings": {
        stroke: "M 21.00 12.00 L 18.76 13.81 L 18.06 15.50 L 18.36 18.36 L 16.50 19.79 L 13.81 18.76 L 12.00 19.00 L 9.67 20.69 L 7.50 19.79 L 7.05 16.95 L 5.94 15.50 L 3.31 14.33 L 3.00 12.00 L 5.24 10.19 L 5.94 8.50 L 5.64 5.64 L 7.50 4.21 L 10.19 5.24 L 12.00 5.00 L 14.33 3.31 L 16.50 4.21 L 16.95 7.05 L 18.06 8.50 L 20.69 9.67 Z M 15 12 A 3 3 0 1 0 9 12 A 3 3 0 1 0 15 12 Z",
        fill: ""
    },
    "refresh": {
        stroke: "M 18.60 16.52 A 8 8 0 1 1 18.47 7.30 M 15 3 L 20 6 L 15 8",
        fill: ""
    },
    "clock": {
        stroke: "M 21 12 A 9 9 0 1 0 3 12 A 9 9 0 1 0 21 12 Z M 12 6 L 12 12 L 16 14",
        fill: ""
    },
    "wifi": {
        stroke: "M 8.46 15.46 A 5 5 0 0 1 15.54 15.46 M 5.64 12.64 A 9 9 0 0 1 18.36 12.64 M 2.81 9.81 A 13 13 0 0 1 21.19 9.81",
        fill: "M 13 19 A 1 1 0 1 0 11 19 A 1 1 0 1 0 13 19 Z"
    },
    "bluetooth": {
        stroke: "M 6 7 L 18 17 L 12 22 L 12 2 L 18 7 L 6 17",
        fill: ""
    },
    "microphone": {
        stroke: "M 12 2 A 4 4 0 0 1 16 6 V 11 A 4 4 0 0 1 8 11 V 6 A 4 4 0 0 1 12 2 Z M 5 10 V 12 C 5 21 19 21 19 12 V 10 M 12 19 V 23 M 8 23 H 16",
        fill: ""
    },
    "audio": {
        stroke: "M 3 9 L 7 9 L 12 5 L 12 19 L 7 15 L 3 15 Z M 15.48 8.41 A 5 5 0 0 1 15.48 15.59 M 18.27 5.54 A 9 9 0 0 1 18.27 18.46",
        fill: ""
    },
    "battery": {
        stroke: "M 5 7 H 18 A 2 2 0 0 1 20 9 V 15 A 2 2 0 0 1 18 17 H 5 A 2 2 0 0 1 3 15 V 9 A 2 2 0 0 1 5 7 Z M 22 10 V 14",
        fill: "M 6 10 H 16 V 14 H 6 Z"
    },
    "media": {
        stroke: "M 9 17 L 9 5 L 20 3 L 20 15",
        fill: "M 9 16.5 A 3.5 2.5 0 1 0 2 16.5 A 3.5 2.5 0 1 0 9 16.5 Z M 20 14.5 A 3.5 2.5 0 1 0 13 14.5 A 3.5 2.5 0 1 0 20 14.5 Z"
    },
    "weather-sun": {
        stroke: "M 16 12 A 4 4 0 1 0 8 12 A 4 4 0 1 0 16 12 Z M 19.00 12.00 L 22.00 12.00 M 16.95 16.95 L 19.07 19.07 M 12.00 19.00 L 12.00 22.00 M 7.05 16.95 L 4.93 19.07 M 5.00 12.00 L 2.00 12.00 M 7.05 7.05 L 4.93 4.93 M 12.00 5.00 L 12.00 2.00 M 16.95 7.05 L 19.07 4.93",
        fill: ""
    },
    "weather-rain": {
        stroke: CLOUD + " M 6 19 L 5 22 M 12 19 L 11 22 M 18 19 L 17 22",
        fill: ""
    },
    "weather-snow": {
        stroke: CLOUD,
        fill: "M 6.8 21 A 0.8 0.8 0 1 0 5.2 21 A 0.8 0.8 0 1 0 6.8 21 Z M 12.8 21 A 0.8 0.8 0 1 0 11.2 21 A 0.8 0.8 0 1 0 12.8 21 Z M 18.8 21 A 0.8 0.8 0 1 0 17.2 21 A 0.8 0.8 0 1 0 18.8 21 Z"
    },
    "weather-storm": {
        stroke: CLOUD + " M 13 17 L 10 20 L 14 20 L 11 23",
        fill: ""
    },
    "resources": {
        stroke: "M 8 6 H 16 A 2 2 0 0 1 18 8 V 16 A 2 2 0 0 1 16 18 H 8 A 2 2 0 0 1 6 16 V 8 A 2 2 0 0 1 8 6 Z M 8 3 V 6 M 8 18 V 21 M 3 8 H 6 M 18 8 H 21 M 12 3 V 6 M 12 18 V 21 M 3 12 H 6 M 18 12 H 21 M 16 3 V 6 M 16 18 V 21 M 3 16 H 6 M 18 16 H 21",
        fill: ""
    },
    "bell-off": {
        stroke: BELL + " M 3 3 L 21 21",
        fill: ""
    }
};

const WEATHER_CLOUD = { stroke: CLOUD, fill: "" };
const DEFAULT_BELL = { stroke: BELL, fill: "" };

function icon(name) {
    if (name && ICONS[name]) return ICONS[name];
    if (name && name.startsWith("weather-")) return WEATHER_CLOUD;
    return DEFAULT_BELL;
}
