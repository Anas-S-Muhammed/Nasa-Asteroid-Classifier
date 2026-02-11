import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from skyfield.api import load, EarthSatellite, wgs84
from skyfield.framelib import itrs
import requests
from datetime import datetime, timedelta
import pandas as pd

print("🛰️  Advanced Satellite Tracker - Loading...")

# ============================================
# CONFIGURATION
# ============================================
TLE_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=tle"
N_SATS = 800  # Total satellites to track
ANIMATION_FRAMES = 100  # Number of animation frames
TIME_SPAN_HOURS = 6  # How many hours to animate
TRAIL_LENGTH = 30  # Points in satellite trail

R_EARTH = 6371.0
LEO_MAX = 2000
MEO_MAX = 20000
GEO_ALT = 35786

# ============================================
# DOWNLOAD & PARSE TLE DATA
# ============================================
print("📡 Downloading satellite data from NORAD...")
resp = requests.get(TLE_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
resp.raise_for_status()
lines = [ln.strip() for ln in resp.text.splitlines() if ln.strip()]

sats = []
i = 0
while i + 2 < len(lines):
    name, l1, l2 = lines[i], lines[i+1], lines[i+2]
    if l1.startswith("1 ") and l2.startswith("2 "):
        sats.append(EarthSatellite(l1, l2, name))
        i += 3
    else:
        i += 1

if len(sats) == 0:
    raise RuntimeError("Failed to download satellite data")

sats = sats[:N_SATS]
print(f"✅ Loaded {len(sats)} satellites")

ts = load.timescale()
t_start = ts.now()

# ============================================
# HELPER FUNCTIONS
# ============================================
def classify_orbit(altitude):
    """Classify satellite by orbit altitude"""
    if altitude < LEO_MAX:
        return 'LEO', 0
    elif altitude < MEO_MAX:
        return 'MEO', 1
    elif abs(altitude - GEO_ALT) < 3000:
        return 'GEO', 2
    else:
        return 'HEO', 3

def get_satellite_data(sats, t):
    """Get position, velocity, and orbital data for all satellites at time t"""
    positions = []
    velocities = []
    altitudes = []
    orbit_types = []
    orbit_codes = []
    names = []
    
    for sat in sats:
        try:
            geocentric = sat.at(t)
            pos = geocentric.frame_xyz(itrs).km
            vel = geocentric.velocity.km_per_s
            
            alt = float(np.linalg.norm(pos) - R_EARTH)
            orbit_type, orbit_code = classify_orbit(alt)
            
            positions.append(pos)
            velocities.append(np.linalg.norm(vel))
            altitudes.append(alt)
            orbit_types.append(orbit_type)
            orbit_codes.append(orbit_code)
            names.append(sat.name[:40])  # Truncate long names
        except:
            continue
    
    return {
        'positions': np.array(positions),
        'velocities': np.array(velocities),
        'altitudes': np.array(altitudes),
        'orbit_types': orbit_types,
        'orbit_codes': np.array(orbit_codes),
        'names': names
    }

def create_earth_sphere():
    """Create Earth sphere mesh"""
    u = np.linspace(0, 2 * np.pi, 100)
    v = np.linspace(0, np.pi, 50)
    x = R_EARTH * np.outer(np.cos(u), np.sin(v))
    y = R_EARTH * np.outer(np.sin(u), np.sin(v))
    z = R_EARTH * np.outer(np.ones(np.size(u)), np.cos(v))
    return x, y, z

def create_orbit_shell(radius, opacity=0.1):
    """Create transparent orbital shell"""
    u = np.linspace(0, 2 * np.pi, 50)
    v = np.linspace(0, np.pi, 25)
    x = radius * np.outer(np.cos(u), np.sin(v))
    y = radius * np.outer(np.sin(u), np.sin(v))
    z = radius * np.outer(np.ones(np.size(u)), np.cos(v))
    return x, y, z

# ============================================
# GENERATE ANIMATION DATA
# ============================================
print("🎬 Generating animation frames...")
time_points = [t_start.tt + (i * TIME_SPAN_HOURS / ANIMATION_FRAMES) / 24 
               for i in range(ANIMATION_FRAMES)]

frames_data = []
for i, tt in enumerate(time_points):
    t = ts.tt_jd(tt)
    data = get_satellite_data(sats, t)
    frames_data.append(data)
    if (i + 1) % 20 == 0:
        print(f"  Frame {i+1}/{ANIMATION_FRAMES}")

print("✅ Animation data ready")

# ============================================
# CREATE FIGURE
# ============================================
print("🎨 Building visualization...")

# Initial data
init_data = frames_data[0]
positions = init_data['positions']
orbit_codes = init_data['orbit_codes']
names = init_data['names']
altitudes = init_data['altitudes']
velocities = init_data['velocities']

# Color scheme
colors = ['cyan', 'yellow', 'orange', 'red']
color_map = [colors[int(code)] for code in orbit_codes]

# Hover text
hover_text = [
    f"<b>{name}</b><br>" +
    f"Altitude: {alt:,.0f} km<br>" +
    f"Velocity: {vel:.2f} km/s<br>" +
    f"Type: {otype}"
    for name, alt, vel, otype in zip(names, altitudes, velocities, init_data['orbit_types'])
]

# Create figure
fig = go.Figure()

# Add Earth
x_earth, y_earth, z_earth = create_earth_sphere()
fig.add_trace(go.Surface(
    x=x_earth, y=y_earth, z=z_earth,
    colorscale=[
        [0, '#1a472a'],
        [0.3, '#2d5a3d'],
        [0.5, '#3d6e4f'],
        [0.7, '#4d8261'],
        [1, '#5d9673']
    ],
    showscale=False,
    opacity=0.95,
    name='Earth',
    hoverinfo='skip',
    lighting=dict(ambient=0.4, diffuse=0.8, specular=0.2)
))

# Add orbital shells
leo_shell = create_orbit_shell(R_EARTH + LEO_MAX)
fig.add_trace(go.Surface(
    x=leo_shell[0], y=leo_shell[1], z=leo_shell[2],
    colorscale=[[0, 'cyan'], [1, 'cyan']],
    showscale=False,
    opacity=0.05,
    name='LEO Shell',
    hoverinfo='skip'
))

meo_shell = create_orbit_shell(R_EARTH + MEO_MAX)
fig.add_trace(go.Surface(
    x=meo_shell[0], y=meo_shell[1], z=meo_shell[2],
    colorscale=[[0, 'yellow'], [1, 'yellow']],
    showscale=False,
    opacity=0.03,
    name='MEO Shell',
    hoverinfo='skip'
))

geo_shell = create_orbit_shell(R_EARTH + GEO_ALT)
fig.add_trace(go.Surface(
    x=geo_shell[0], y=geo_shell[1], z=geo_shell[2],
    colorscale=[[0, 'orange'], [1, 'orange']],
    showscale=False,
    opacity=0.02,
    name='GEO Shell',
    hoverinfo='skip'
))

# Add satellites
fig.add_trace(go.Scatter3d(
    x=positions[:, 0],
    y=positions[:, 1],
    z=positions[:, 2],
    mode='markers',
    marker=dict(
        size=4,
        color=color_map,
        opacity=0.9,
        line=dict(width=0.5, color='white')
    ),
    text=hover_text,
    hoverinfo='text',
    name='Satellites'
))

# ============================================
# ANIMATION FRAMES
# ============================================
frames = []
for i, frame_data in enumerate(frames_data):
    positions = frame_data['positions']
    orbit_codes = frame_data['orbit_codes']
    color_map = [colors[int(code)] for code in orbit_codes]
    
    hover_text = [
        f"<b>{name}</b><br>" +
        f"Altitude: {alt:,.0f} km<br>" +
        f"Velocity: {vel:.2f} km/s<br>" +
        f"Type: {otype}"
        for name, alt, vel, otype in zip(
            frame_data['names'],
            frame_data['altitudes'],
            frame_data['velocities'],
            frame_data['orbit_types']
        )
    ]
    
    frames.append(go.Frame(
        data=[
            go.Surface(x=x_earth, y=y_earth, z=z_earth),  # Earth (unchanged)
            go.Surface(x=leo_shell[0], y=leo_shell[1], z=leo_shell[2]),  # LEO shell
            go.Surface(x=meo_shell[0], y=meo_shell[1], z=meo_shell[2]),  # MEO shell
            go.Surface(x=geo_shell[0], y=geo_shell[1], z=geo_shell[2]),  # GEO shell
            go.Scatter3d(
                x=positions[:, 0],
                y=positions[:, 1],
                z=positions[:, 2],
                mode='markers',
                marker=dict(
                    size=4,
                    color=color_map,
                    opacity=0.9,
                    line=dict(width=0.5, color='white')
                ),
                text=hover_text,
                hoverinfo='text'
            )
        ],
        name=f"frame{i}",
        traces=[0, 1, 2, 3, 4]
    ))

fig.frames = frames

# ============================================
# LAYOUT & CONTROLS
# ============================================
current_time = datetime.now()
end_time = current_time + timedelta(hours=TIME_SPAN_HOURS)

fig.update_layout(
    scene=dict(
        xaxis=dict(visible=False, range=[-45000, 45000]),
        yaxis=dict(visible=False, range=[-45000, 45000]),
        zaxis=dict(visible=False, range=[-45000, 45000]),
        bgcolor='#000000',
        camera=dict(
            eye=dict(x=1.8, y=1.8, z=1.3),
            center=dict(x=0, y=0, z=0)
        ),
        aspectmode='cube'
    ),
    paper_bgcolor='#0a0a0a',
    plot_bgcolor='#0a0a0a',
    font=dict(color='white', family='Arial, sans-serif'),
    margin=dict(l=0, r=0, t=80, b=0),
    showlegend=False,
    title=dict(
        text=f'🛰️ <b>Real-Time Global Satellite Tracker</b><br>' +
             f'<sub>{len(sats)} Active Satellites | {current_time.strftime("%Y-%m-%d %H:%M UTC")}</sub>',
        font=dict(size=24, color='white'),
        x=0.5,
        xanchor='center'
    ),
    updatemenus=[
        dict(
            type='buttons',
            showactive=False,
            buttons=[
                dict(
                    label='▶️ Play',
                    method='animate',
                    args=[None, dict(
                        frame=dict(duration=100, redraw=True),
                        fromcurrent=True,
                        mode='immediate',
                        transition=dict(duration=0)
                    )]
                ),
                dict(
                    label='⏸️ Pause',
                    method='animate',
                    args=[[None], dict(
                        frame=dict(duration=0, redraw=False),
                        mode='immediate',
                        transition=dict(duration=0)
                    )]
                )
            ],
            direction='left',
            pad=dict(r=10, t=10),
            x=0.1,
            xanchor='left',
            y=1.15,
            yanchor='top',
            bgcolor='#1a1a1a',
            bordercolor='#444444',
            borderwidth=2,
            font=dict(size=14, color='white')
        )
    ],
    sliders=[dict(
        active=0,
        yanchor='top',
        y=-0.05,
        xanchor='left',
        x=0.1,
        len=0.8,
        currentvalue=dict(
            prefix='Time: ',
            visible=True,
            xanchor='center',
            font=dict(size=16, color='white')
        ),
        pad=dict(b=10, t=50),
        steps=[dict(
            args=[[f'frame{i}'], dict(
                frame=dict(duration=0, redraw=True),
                mode='immediate',
                transition=dict(duration=0)
            )],
            label=f'+{i * TIME_SPAN_HOURS / ANIMATION_FRAMES:.1f}h',
            method='animate'
        ) for i in range(ANIMATION_FRAMES)],
        bgcolor='#1a1a1a',
        bordercolor='#444444',
        borderwidth=2,
        tickcolor='white'
    )]
)

# Add legend annotation
orbit_stats = pd.Series(init_data['orbit_types']).value_counts()
legend_text = '<b>Orbit Types:</b><br>'
legend_text += f'<span style="color:cyan">● LEO</span>: {orbit_stats.get("LEO", 0)} sats<br>'
legend_text += f'<span style="color:yellow">● MEO</span>: {orbit_stats.get("MEO", 0)} sats<br>'
legend_text += f'<span style="color:orange">● GEO</span>: {orbit_stats.get("GEO", 0)} sats<br>'
legend_text += f'<span style="color:red">● HEO</span>: {orbit_stats.get("HEO", 0)} sats'

fig.add_annotation(
    text=legend_text,
    xref="paper", yref="paper",
    x=0.02, y=0.98,
    xanchor='left', yanchor='top',
    showarrow=False,
    font=dict(size=12, color='white', family='monospace'),
    bgcolor='rgba(0,0,0,0.7)',
    bordercolor='#444444',
    borderwidth=2,
    borderpad=10
)

# ============================================
# SHOW FIGURE
# ============================================
print("✅ Launching visualization...")
print("\n" + "="*60)
print("🎮 CONTROLS:")
print("  • Click 'Play' to animate satellite motion")
print("  • Use slider to scrub through time")
print("  • Drag to rotate, scroll to zoom")
print("  • Hover over satellites for info")
print("="*60 + "\n")

fig.show()

print("🚀 Satellite tracker is live!")
print(f"📊 Tracking {len(sats)} satellites over {TIME_SPAN_HOURS} hours")
print("💡 Cyan=LEO | Yellow=MEO | Orange=GEO | Red=HEO\n")
