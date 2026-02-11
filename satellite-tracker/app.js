// Satellite Data Generator
// Generates realistic satellite data for testing the visualization

function generateSatelliteData(count = 200) {
    const satellites = [];
    const now = new Date();
    
    // LEO satellites (200-2000 km altitude)
    const leoCount = Math.floor(count * 0.6);
    for (let i = 0; i < leoCount; i++) {
        satellites.push({
            id: `LEO-${i}`,
            name: `LEO Satellite ${i}`,
            lat: Math.random() * 180 - 90,
            lng: Math.random() * 360 - 180,
            altitude: 400 + Math.random() * 1600, // 400-2000 km
            type: 'LEO',
            velocity: 7.5 + Math.random() * 0.5, // km/s
            timestamp: now.toISOString()
        });
    }
    
    // MEO satellites (2000-35786 km altitude)
    const meoCount = Math.floor(count * 0.25);
    for (let i = 0; i < meoCount; i++) {
        satellites.push({
            id: `MEO-${i}`,
            name: `MEO Satellite ${i}`,
            lat: Math.random() * 180 - 90,
            lng: Math.random() * 360 - 180,
            altitude: 2000 + Math.random() * 31000, // 2000-33000 km
            type: 'MEO',
            velocity: 3.0 + Math.random() * 1.0, // km/s
            timestamp: now.toISOString()
        });
    }
    
    // GEO satellites (around 35786 km altitude)
    const geoCount = Math.floor(count * 0.15);
    for (let i = 0; i < geoCount; i++) {
        satellites.push({
            id: `GEO-${i}`,
            name: `GEO Satellite ${i}`,
            lat: Math.random() * 10 - 5, // Stay near equator
            lng: Math.random() * 360 - 180,
            altitude: 35786 + (Math.random() * 1000 - 500), // ±500 km from GEO
            type: 'GEO',
            velocity: 3.07, // km/s (roughly stationary)
            timestamp: now.toISOString()
        });
    }
    
    return satellites;
}

// Export for use in Node.js or browser
if (typeof module !== 'undefined' && module.exports) {
    module.exports = generateSatelliteData;
}

// Example usage:
console.log(generateSatelliteData(200));