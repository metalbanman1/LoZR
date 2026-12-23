"use strict";
// The tracker's Python (tracker.html): reads a seed's data from its ROM with trackerData.py, then draws its map.

importScripts("https://cdn.jsdelivr.net/pyodide/v0.23.0/full/pyodide.js");

async function start() {
    self.pyodide = await loadPyodide();
    await self.pyodide.loadPackage("pillow");
    await self.pyodide.unpackArchive(await(await fetch("ladxr.tar.gz")).arrayBuffer(), "gztar");
}
let ready = start();

self.onmessage = async (event) => {
    try {
        await ready;
    } catch (error) {
        self.postMessage({success: false, message: "Starting Python failed: " + error});
        return;
    }
    try {
        self.pyodide.FS.writeFile("/tracker.gbc", event.data.rom);
        const seed = self.pyodide.runPython(
            "import json, trackerData\njson.dumps(trackerData.fromRom(open('/tracker.gbc', 'rb').read()))");
        self.postMessage({success: true, seed: seed});
        const map = self.pyodide.runPython("trackerData.mapFromRom(open('/tracker.gbc', 'rb').read())");
        self.postMessage({success: true, map: map, header: JSON.parse(seed).header});
    } catch (error) {
        self.postMessage({success: false, message: error.message});
    }
};
