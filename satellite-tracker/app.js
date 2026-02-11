// ============================================
// CONFIGURATION
// ============================================
const YOUR_CESIUM_TOKEN = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJqdGkiOiI4MmVhYWZlNy03NTVjLTQwYjAtYmUzMy1hNmUxYmFjYzU1YWMiLCJpZCI6Mzg5NTIyLCJpYXQiOjE3NzA4Mjk3ODh9.I4Gs57aHxo7SdTtP131MugDBKcmcxvYj-k84_lLTzrI';
const TLE_URL = 'https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=tle';
const MAX_SATELLITES = 1000;
const UPDATE_INTERVAL_MS = 100;

// Orbit classification thresholds (km)
const R_EARTH = 6371;
const LEO_MAX = 2000;
const MEO_MAX = 20000;
const GEO_ALT = 35786;
const GEO_TOLERANCE = 3000;

// ============================================
// INITIALIZE CESIUM
// ============================================
Cesium.Ion.defaultAccessToken = YOUR_CESIUM_TOKEN;

const viewer = new Cesium.Viewer('cesiumContainer', {
    imageryProvider: Cesium.OpenStreetMapImageryProvider.fromUrl(
        Cesium.OpenStreetMapImageryProvider.Style.MAPNIK
    ),
    baseLayerPicker: false,
    geocoder: false,
    homeButton: false,
    sceneModePicker: false,
    navigationHelpButton: false,
    animation: false,
    timeline: false,
    fullscreenButton: false,
    vrButton: false,
    scene3DOnly: true,
    orderIndependentTranslucency: false,
    contextOptions: {
        webgl: {
            alpha: false,
            antialias: true,
            preserveDrawingBuffer: true,
            failIfMajorPerformanceCaveat: false,
            depth: true,
            stencil: false,
            anisotropic: true
        }
    }
});

// Enable lighting
viewer.scene.globe.enableLighting = true;
viewer.scene.globe.atmosphereLightIntensity = 3.0;
viewer.scene.globe.atmosphereSaturationShift = 0.1;

// Set initial camera position
viewer.camera.setView({
    destination: Cesium.Cartesian3.fromDegrees(0, 0, 25000000),
    orientation: {
        heading: 0.0,
        pitch: -Cesium.Math.PI_OVER_TWO,
        roll: 0.0
    }
});

// ============================================
// GLOBAL STATE
// ============================================
let satellites = [];
let entities = [];
let isPlaying = true;
let speedMultiplier = 1;
let stats = { leo: 0, meo: 0, geo: 0, heo: 0 };

// ============================================
// TLE PARSING & SATELLITE CREATION
// ============================================
async function loadSatellites() {
    try {
        const response = await fetch(TLE_URL);
        const text = await response.text();
        const lines = text.split('\n').map(l => l.trim()).filter(l => l);
        
        let count = 0;
        for (let i = 0; i + 2 < lines.length && count < MAX_SATELLITES; i += 3) {
            const name = lines[i];
            const line1 = lines[i + 1];
            const line2 = lines[i + 2];
            
            if (line1.startsWith('1 ') && line2.startsWith('2 ')) {
                satellites.push({ name, line1, line2 });
                count++;
            }
        }
        
        console.log(`Loaded ${satellites.length} satellites`);
        createSatelliteEntities();
        
    } catch (error) {
        console.error('Failed to load satellites:', error);
        alert('Failed to load satellite data. Check console for details.');
    }
}

function classifyOrbit(position, time) {
    const cartographic = Cesium.Cartographic.fromCartesian(position);
    const altitude = cartographic.height / 1000; // Convert to km
    
    if (altitude < LEO_MAX) {
        return { type: 'LEO', color: Cesium.Color.CYAN };
    } else if (altitude < MEO_MAX) {
        return { type: 'MEO', color: Cesium.Color.YELLOW };
    } else if (Math.abs(altitude - GEO_ALT) < GEO_TOLERANCE) {
        return { type: 'GEO', color: Cesium.Color.ORANGE };
    } else {
        return { type: 'HEO', color: Cesium.Color.RED };
    }
}

function createSatelliteEntities() {
    satellites.forEach(sat => {
        try {
            // Create Cesium SatelliteEntityCollection from TLE
            const satrec = satellite.twoline2satrec(sat.line1, sat.line2);
            
            const entity = viewer.entities.add({
                name: sat.name,
                position: new Cesium.CallbackProperty((time, result) => {
                    const date = Cesium.JulianDate.toDate(time);
                    const positionAndVelocity = satellite.propagate(satrec, date);
                    
                    if (positionAndVelocity.position && !positionAndVelocity.position.error) {
                        const positionEci = positionAndVelocity.position;
                        
                        // Convert ECI to ECEF (Cesium's coordinate system)
                        const gmst = satellite.gstime(date);
                        const positionEcef = satellite.eciToEcf(positionEci, gmst);
                        
                        return Cesium.Cartesian3.fromArray([
                            positionEcef.x * 1000,
                            positionEcef.y * 1000,
                            positionEcef.z * 1000
                        ], 0, result);
                    }
                    return undefined;
                }, false),
                point: {
                    pixelSize: 6,
                    color: new Cesium.CallbackProperty((time) => {
                        const pos = entity.position.getValue(time);
                        if (pos) {
                            return classifyOrbit(pos, time).color;
                        }
                        return Cesium.Color.WHITE;
                    }, false),
                    outlineColor: Cesium.Color.WHITE,
                    outlineWidth: 1
                },
                description: `
                    <h3>${sat.name}</h3>
                    <p><b>NORAD ID:</b> ${sat.line1.substring(2, 7)}</p>
                    <p>Click for more information</p>
                `
            });
            
            entities.push(entity);
            
        } catch (error) {
            console.error(`Failed to create entity for ${sat.name}:`, error);
        }
    });
    
    document.getElementById('loading').style.display = 'none';
    updateStats();
}

function updateStats() {
    const time = viewer.clock.currentTime;
    stats = { leo: 0, meo: 0, geo: 0, heo: 0 };
    
    entities.forEach(entity => {
        try {
            const pos = entity.position.getValue(time);
            if (pos) {
                const orbitType = classifyOrbit(pos, time).type;
                stats[orbitType.toLowerCase()]++;
            }
        } catch (e) {
            // Skip if position unavailable
        }
    });
    
    document.getElementById('totalSats').textContent = satellites.length;
    document.getElementById('leoCount').textContent = stats.leo;
    document.getElementById('meoCount').textContent = stats.meo;
    document.getElementById('geoCount').textContent = stats.geo;
}

// ============================================
// CONTROLS
// ============================================
document.getElementById('playPause').addEventListener('click', () => {
    isPlaying = !isPlaying;
    viewer.clock.shouldAnimate = isPlaying;
    document.getElementById('playPause').textContent = isPlaying ? '⏸️ Pause' : '▶️ Play';
});

document.getElementById('resetView').addEventListener('click', () => {
    viewer.camera.flyTo({
        destination: Cesium.Cartesian3.fromDegrees(0, 0, 25000000),
        duration: 2.0
    });
});

document.getElementById('speedUp').addEventListener('click', () => {
    speedMultiplier *= 2;
    if (speedMultiplier > 64) speedMultiplier = 64;
    viewer.clock.multiplier = speedMultiplier;
    document.getElementById('speedDisplay').textContent = `${speedMultiplier}x`;
});

document.getElementById('slowDown').addEventListener('click', () => {
    speedMultiplier /= 2;
    if (speedMultiplier < 0.25) speedMultiplier = 0.25;
    viewer.clock.multiplier = speedMultiplier;
    document.getElementById('speedDisplay').textContent = `${speedMultiplier}x`;
});

// Update stats periodically
setInterval(updateStats, 2000);

// ============================================
// LOAD SATELLITE.JS LIBRARY & START
// ============================================
const script = document.createElement('script');
script.src = 'https://cdn.jsdelivr.net/npm/satellite.js@4.1.4/dist/satellite.min.js';
script.onload = () => {
    console.log('Satellite.js loaded');
    loadSatellites();
};
document.head.appendChild(script);

console.log('🛰️ Satellite Tracker initialized');