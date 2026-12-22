// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (C) 2026 Illia Miroshnichenko
// Adapted for LME hybrid glass; source and changes: third_party/Serpantinum-NOTICE.
.pragma library

function nestLevel(item, stopAt) {
    let count = 0;
    let carrier = item;
    let a = item.parent;
    let depth = 0;
    while (a && a !== stopAt && depth < 48) {
        const kids = a.children;
        if (kids) {
            for (let i = 0; i < kids.length; i++) {
                const k = kids[i];
                if (k && k !== carrier && k.isGlassFill === true && k.allowed === true && k.visible !== false) {
                    count++;
                    break;
                }
            }
        }
        carrier = a;
        a = a.parent;
        depth++;
    }
    return count;
}

function findParkingHosts(item, stopAt) {
    let page = null;
    let slide = null;
    let a = item ? item.parent : null;
    let depth = 0;
    while (a && a !== stopAt && depth < 48) {
        if (!page && a.isPageHostSlot === true) page = a;
        if (!slide && a.isSlideLoader === true) slide = a;
        if (page && slide) break;
        a = a.parent;
        depth++;
    }
    return {page: page, slide: slide};
}
