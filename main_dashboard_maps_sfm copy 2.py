import streamlit as st
import geopandas as gpd
import pandas as pd
import folium
from streamlit_folium import st_folium
import os
import requests
from requests.auth import HTTPBasicAuth
import plotly.graph_objects as go
import urllib3
from PIL import Image
import io
import base64

# Disable SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

st.set_page_config(page_title="Dashboard ACH/GROWTH YTD",
                   page_icon="🗺️",
                   layout="wide")

st.markdown("""
<style>
    .main-title {
        text-align: left;
        color: #1f77b4;
        font-size: 0.8em;
        font-weight: bold;
        margin-bottom: 0 em;
    }
    .section-title {
        background-color: #1f77b4;
        color: white;
        font-weight: bold;
        margin-bottom: 0.5em;
    }
    .contribution-text {
        font-size: 1em;
        padding: 0.4rem;
        border-left: 4px solid #1f77b4;
        background-color: #f8f9fa;
        margin-top: 0.5em;
        margin-bottom: 0.5em;
    }
    div[data-testid="stHorizontalBlock"] {
        gap: 0.2rem;
    }
    .stDataFrame {
        border: 1px solid #ddd;
    }
    h2 {
        margin-top: 0;
        margin-bottom: 0.5em;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if 'merged_gdf' not in st.session_state:
    st.session_state['merged_gdf'] = None
if 'data_loaded' not in st.session_state:
    st.session_state['data_loaded'] = False
if 'category5_list' not in st.session_state:
    st.session_state['category5_list'] = []
if 'selected_category5' not in st.session_state:
    st.session_state['selected_category5'] = 'All'

API_URL = "https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDSV_MAPBRAND_CDS/ZCDSV_MAPBRAND"
USERNAME = "wim-rfc"
PASSWORD = "Initial@999@"

@st.cache_data
def fetch_category5_from_api():
    try:
        response = requests.get(
            API_URL,
            auth=HTTPBasicAuth(USERNAME, PASSWORD),
            headers={'Accept': 'application/json'},
            timeout=30,
            verify=False  # Disable SSL verification
        )
        
        if response.status_code == 200:
            data = response.json()
            results = data.get('d', {}).get('results', [])
            category5_values = list(set([r.get('category5', '') for r in results if r.get('category5')]))
            return sorted(category5_values)
        else:
            st.error(f"API Error: {response.status_code}")
            return []
    except Exception as e:
        st.error(f"Error fetching from API: {str(e)}")
        return []

@st.cache_data
def load_shapefile_local(filename="regional.shp"):
    try:
        if os.path.exists(filename):
            gdf = gpd.read_file(filename)
        else:
            raise FileNotFoundError(f"File {filename} tidak ditemukan")
        
        if 'geometry' not in gdf.columns:
            raise ValueError(f"Shapefile tidak mengandung kolom 'geometry'")

        if gdf.geometry.isna().all():
            raise ValueError("Shapefile memiliki kolom geometry tetapi semua nilainya NULL")

        if gdf.crs is None:
            gdf = gdf.set_crs("EPSG:4326")
        if gdf.crs.to_string() != "EPSG:4326":
            gdf = gdf.to_crs("EPSG:4326")

        return gdf
    except Exception as e:
        st.error(f"Error loading shapefile: {str(e)}")
        return None

@st.cache_data
def load_csv_local(filename="regional_dummy.csv"):
    try:
        if os.path.exists(filename):
            encodings = ['utf-8', 'latin-1', 'iso-8859-1', 'cp1252']
            for encoding in encodings:
                try:
                    df = pd.read_csv(filename, encoding=encoding, on_bad_lines='skip')
                    return df
                except (UnicodeDecodeError, pd.errors.ParserError):
                    continue
            raise ValueError(f"Tidak bisa membaca CSV")
        else:
            raise FileNotFoundError(f"File {filename} tidak ditemukan")
    except Exception as e:
        st.error(f"Error loading CSV: {str(e)}")
        return None

def join_data(gdf, df, id_field_shp, id_field_csv):
    gdf = gdf.copy()
    df = df.copy()
    
    try:
        gdf[id_field_shp] = pd.to_numeric(gdf[id_field_shp], errors='coerce').astype('Int64')
        df[id_field_csv] = pd.to_numeric(df[id_field_csv], errors='coerce').astype('Int64')
    except Exception:
        gdf[id_field_shp] = gdf[id_field_shp].astype(str)
        df[id_field_csv] = df[id_field_csv].astype(str)
    
    merged = gdf.merge(df, left_on=id_field_shp, right_on=id_field_csv, how='left', validate="m:1")
    return merged

def create_compact_speedometer(value, title, metric_type="Achievement"):
    """Compact speedometer for sidebar - smaller size"""
    if metric_type == "Achievement":
        color_ranges = [(0, 85, "#D32F2F"), (85, 95, "#FF6B6B"), (95, 100, "#FFA726"),
                        (100, 110, "#90EE90"), (110, 150, "#2E7D32")]
        range_max = 150
        range_min = 0
    else:
        color_ranges = [(-30, -10, "#D32F2F"), (-10, 0, "#FF5252"), (0, 20, "#FFA726"),
                        (20, 30, "#FFD93D"), (30, 60, "#2E7D32")]
        range_max = 60
        range_min = -30
    
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value if value is not None else 0,
        domain={'x': [0, 1], 'y': [0, 1]},
        title={'text': title, 'font': {'size': 13, 'color': '#1f77b4'}},
        number={'suffix': "%", 'font': {'size': 26, 'color': '#2c3e50'}, 'valueformat': '.1f'},
        gauge={
            'axis': {'range': [range_min, range_max], 'tickwidth': 1, 'tickcolor': "#34495e", 'tickfont': {'size': 9}},
            'bar': {'color': "#1f77b4", 'thickness': 0.2},
            'bgcolor': "#ecf0f1",
            'borderwidth': 2,
            'bordercolor': "#34495e",
            'steps': [{'range': [r[0], r[1]], 'color': r[2]} for r in color_ranges],
            'threshold': {'line': {'color': "#2c3e50", 'width': 3}, 'thickness': 0.7,
                         'value': value if value is not None else 0}
        }
    ))
    
    fig.update_layout(
        height=180,
        margin=dict(l=5, r=5, t=35, b=5),
        paper_bgcolor="rgba(255,255,255,0.95)",
        font={'color': "#2c3e50"}
    )
    
    return fig

def create_map_with_fixed_pins(gdf, total_achievement):
    
    fixed_positions = {
        'R1': {'lat': 3.5, 'lon': 98.0},      # Medan
        'R2': {'lat': -6.5, 'lon': 106.5},    # Jakarta
        'R3': {'lat': -7.8, 'lon': 110.0},    # Solo - moved left
        'R4': {'lat': -7.0, 'lon': 113.5},    # Surabaya - moved right
        'R5': {'lat': -3.5, 'lon': 115.0},    # Banjarmasin
        'R6': {'lat': -0.5, 'lon': 101.5},    # Pekanbaru area
    }
    
    minx, miny, maxx, maxy = gdf.total_bounds
    center_lat = (miny + maxy) / 2
    center_lon = (minx + maxx) / 2
    
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=10,
        tiles='CartoDB positron',
        dragging=False,
        zoom_control=False,
        scrollWheelZoom=False,
        doubleClickZoom=False,
        touchZoom=False
    )
    bounds = gdf.total_bounds 
    m.fit_bounds([[bounds[1], bounds[0]], [bounds[3], bounds[2]]])
    # m.fit_bounds([[miny, minx], [maxy, maxx]])
    
    def get_color_by_achievement(v):
        if v is None:
            return '#CCCCCC'
        if v < 85:
            return '#D32F2F'
        elif v < 90:
            return '#FF5252'
        elif v < 95:
            return '#FF6B6B'
        elif v < 100:
            return '#FFA726'
        elif v < 105:
            return '#90EE90'
        elif v < 110:
            return '#66BB6A'
        else:
            return '#2E7D32'
    
    def style_function(feature):
        ach_value = feature['properties'].get('Achievement')
        try:
            v = float(ach_value) if ach_value is not None else None
        except:
            v = None
        
        color = get_color_by_achievement(v)
        
        return {
            'fillColor': color,
            'color': '#000000',
            'weight': 0.6,
            'fillOpacity': 0.7
        }
    
    folium.GeoJson(
        data=gdf.__geo_interface__,
        name="Layer",
        style_function=style_function
    ).add_to(m)
    
    for idx, row in gdf.iterrows():
        try:
            regional_name = str(row.get('Regional', row.get('RegionalDesc', f"R{idx+1}")))
            if 'Regional' in regional_name:
                short_name = regional_name.replace('Regional ', 'R').replace('regional ', 'R')
            else:
                short_name = regional_name if regional_name.startswith('R') else f"R{idx+1}"
            pin_info = fixed_positions.get(short_name, fixed_positions.get(f'R{idx+1}'))
            if pin_info:
                pin_lat = pin_info['lat']
                pin_lon = pin_info['lon']
            else:
                centroid = row.geometry.centroid
                pin_lat = centroid.y
                pin_lon = centroid.x
            
            ach_val = row.get('Achievement')
            growth_val = row.get('Growth')
            
            # Calculate contribution percentage
            if ach_val is not None and total_achievement > 0:
                contribution = (float(ach_val) / total_achievement) * 100
            else:
                contribution = 0
            
            ach_str = f"{float(ach_val):.0f}%" if ach_val is not None else "N/A"
            growth_str = f"{float(growth_val):.0f}%" if growth_val is not None else "N/A"
            label_text = f"📍 {short_name}({contribution:.0f}%): {ach_str} | {growth_str}"
            
            folium.Marker(
                location=[pin_lat, pin_lon],
                icon=folium.DivIcon(html=f'''
                    <div style="
                        font-size: 11px; 
                        font-weight: bold;
                        color: #000000;
                        white-space: nowrap;
                        text-shadow: 
                            -1px -1px 0 #fff,
                            1px -1px 0 #fff,
                            -1px 1px 0 #fff,
                            1px 1px 0 #fff,
                            -2px 0 0 #fff,
                            2px 0 0 #fff,
                            0 -2px 0 #fff,
                            0 2px 0 #fff;
                    ">
                    {label_text}
                    </div>
                ''')
            ).add_to(m)
        
        except Exception as e:
            pass
    
    # Add legend
    legend_html = '''
    <div style="position: fixed; bottom: 40px; right: 40px; width: 180px;
                background: #fff; z-index:9999; font-size:10px;
                border:2px solid #666; padding: 10px; border-radius:8px;">
    <b style="font-size: 12px;">📊 Achievement</b><br><br>
    <i style="background:#D32F2F;width:18px;height:10px;display:inline-block;"></i>&nbsp; < 85%<br>
    <i style="background:#FF5252;width:18px;height:10px;display:inline-block;"></i>&nbsp; 85-89%<br>
    <i style="background:#FF6B6B;width:18px;height:10px;display:inline-block;"></i>&nbsp; 90-94%<br>
    <i style="background:#FFA726;width:18px;height:10px;display:inline-block;"></i>&nbsp; 95-99%<br>
    <i style="background:#90EE90;width:18px;height:10px;display:inline-block;"></i>&nbsp; 100-104%<br>
    <i style="background:#66BB6A;width:18px;height:10px;display:inline-block;"></i>&nbsp; 105-110%<br>
    <i style="background:#2E7D32;width:18px;height:10px;display:inline-block;"></i>&nbsp; > 110%<br>
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))
    
    return m

def create_download_html(merged_gdf, avg_achievement, avg_growth, contribution_text):
    speedometer_ach = create_compact_speedometer(avg_achievement, "Achievement", "Achievement")
    speedometer_growth = create_compact_speedometer(avg_growth, "Growth", "Growth")
    ach_img = speedometer_ach.to_image(format="png", width=300, height=180)
    growth_img = speedometer_growth.to_image(format="png", width=300, height=180)
    ach_b64 = base64.b64encode(ach_img).decode()
    growth_b64 = base64.b64encode(growth_img).decode()
    total_achievement = merged_gdf['Achievement'].sum()
    map_obj = create_map_with_fixed_pins(merged_gdf, total_achievement)
    map_html = map_obj._repr_html_()
    try:
        display_df = merged_gdf.drop(columns=['geometry'])
    except:
        display_df = merged_gdf
    
    table_html = display_df.to_html(index=False, classes='table table-striped', border=0)
    
    # Combine all into one HTML
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>Dashboard ACH/GROWTH YTD</title>
        <style>
            body {{
                font-family: Arial, sans-serif;
                margin: 20px;
                background-color: #fff;
            }}
            .header {{
            }}
            .title {{
                color: #1f77b4;
                font-size: 1.5em;
                font-weight: bold;
            }}
            .main-container {{
                display: flex;
                margin-bottom: 15px;
            }}
            .map-container {{
                flex: 4.5;
            }}
            .speedometer-container {{
                flex: 1;
                display: flex;
                flex-direction: column;
                gap: 10px;
            }}
            .section-title {{
                background-color: #1f77b4;
                color: white;
                padding: 8px 15px;
                font-size: 1em;
                font-weight: bold;
                margin-bottom: 10px;
            }}
            .contribution {{
                font-size: 1em;
                border-left: 4px solid #1f77b4;
                background-color: #f8f9fa;
                margin: 15px 0;
            }}
            .table-container {{
                margin-top: 20px;
            }}
            table {{
                width: 100%;
                border-collapse: collapse;
                font-size: 0.9em;
            }}
            table th {{
                background-color: #1f77b4;
                color: white;
                padding: 8px;
                text-align: left;
            }}
            table td {{
                padding: 6px 8px;
                border: 1px solid #ddd;
            }}
            table tr:nth-child(even) {{
                background-color: #f8f9fa;
            }}
            .speedometer-title {{
                font-size: 1.1em;
                font-weight: bold;
                text-align: center;
                margin-bottom: 5px;
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <div class="title">NASIONAL</div>
            <div class="title">ACH | GROWTH YTD</div>
        </div>
        
        <div class="main-container">
            <div class="map-container">
                <div class="section-title">🗺️ MAP ACH | GROWTH YTD</div>
                <div style="width: 100%; height: 500px;">
                    {map_html}
                </div>
            </div>
            
            <div class="speedometer-container">
                <div>
                    <div class="speedometer-title">ACH YTD</div>
                    <img src="data:image/png;base64,{ach_b64}" style="width: 100%;">
                </div>
                <div>
                    <div class="speedometer-title">GROWTH YTD</div>
                    <img src="data:image/png;base64,{growth_b64}" style="width: 100%;">
                </div>
            </div>
        </div>
        
        <div class="contribution">{contribution_text}</div>
        
        <div class="table-container">
            <div class="section-title">📋 VOLUME BY CYCLE</div>
            {table_html}
        </div>
    </body>
    </html>
    """
    
    return html_content

st.markdown("<div class='main-title'>NASIONAL ACH | GROWTH YTD</div>", unsafe_allow_html=True)
with st.sidebar:
    st.header("⚙️ Filter")
    
    if not st.session_state['category5_list']:
        with st.spinner("Loading Category5 from API..."):
            category5_list = fetch_category5_from_api()
            st.session_state['category5_list'] = category5_list
    
    category5_options = ['All'] + st.session_state['category5_list']
    selected_category5 = st.selectbox(
        "Brand",
        options=category5_options,
        index=0,
        key="category5_filter"
    )
    st.session_state['selected_category5'] = selected_category5
    
    st.divider()
    st.info(f"📊 **Selected Filter:**\nCategory5: {selected_category5}")

try:
    if not st.session_state['data_loaded']:
        gdf = load_shapefile_local("regional.shp")
        df_csv = load_csv_local("regional_dummy.csv")
        
        if gdf is not None and df_csv is not None:
            join_col_shp = None
            join_col_csv = None
            
            for col in ['RegKey', 'ID', 'id', 'regkey']:
                if col in gdf.columns:
                    join_col_shp = col
                    break
            
            for col in ['RegKey', 'ID', 'id', 'regkey']:
                if col in df_csv.columns:
                    join_col_csv = col
                    break
            
            if join_col_shp and join_col_csv:
                merged_gdf = join_data(gdf, df_csv, join_col_shp, join_col_csv)
                st.session_state['merged_gdf'] = merged_gdf
                st.session_state['data_loaded'] = True
    
    if st.session_state['data_loaded'] and st.session_state['merged_gdf'] is not None:
        merged_gdf = st.session_state['merged_gdf'].copy()
        
        # Calculate metrics
        total_achievement = merged_gdf['Achievement'].sum()
        avg_achievement = merged_gdf['Achievement'].mean()
        avg_growth = merged_gdf['Growth'].mean()
        
        # Create contribution text
        contributions = []
        for idx, row in merged_gdf.iterrows():
            regional_name = str(row.get('Regional', f"R{idx+1}"))
            short_name = regional_name.replace('Regional ', 'R') if 'Regional' in regional_name else regional_name
            ach_val = row.get('Achievement', 0)
            contrib = (float(ach_val) / total_achievement * 100) if total_achievement > 0 else 0
            contributions.append(f"{short_name} {contrib:.0f}%")
        
        contribution_text = "Contribution: " + " | ".join(contributions)
        
        # Download button at top
        # try:
        #     html_content = create_download_html(merged_gdf, avg_achievement, avg_growth, contribution_text)
        #     st.download_button(
        #         label="📥 Download Dashboard as HTML",
        #         data=html_content,
        #         file_name="dashboard_ach_growth.html",
        #         mime="text/html",
        #         use_container_width=False
        #     )
        # except Exception as e:
        #     st.warning(f"Download feature: {str(e)}")
        
        # Layout: Map + Speedometers (adjusted size)
        col_map, col_speedometer = st.columns([4.5, 1])
        
        with col_map:
            st.markdown("<div class='section-title'>🗺️ MAP ACH | GROWTH YTD</div>", unsafe_allow_html=True)
            map_obj = create_map_with_fixed_pins(merged_gdf, total_achievement)
            st_folium(map_obj, width=1050, height=350, key="main_map")
        
        with col_speedometer:
            speedometer_ach = create_compact_speedometer(avg_achievement, "Achievement", "Achievement")
            st.plotly_chart(speedometer_ach, use_container_width=True, key="ach_speed")
            
            speedometer_growth = create_compact_speedometer(avg_growth, "Growth", "Growth")
            st.plotly_chart(speedometer_growth, use_container_width=True, key="growth_speed")
        
        st.markdown(f"<div class='contribution-text'>{contribution_text}</div>", unsafe_allow_html=True)
        
        st.divider()
        
        st.markdown("<div class='section-title'>📋 VOLUME BY CYCLE</div>", unsafe_allow_html=True)
        
        try:
            display_df = merged_gdf.drop(columns=['geometry'])
            st.dataframe(display_df, use_container_width=True, height=200)
        except Exception:
            st.dataframe(merged_gdf, use_container_width=True, height=200)

except Exception as e:
    st.error(f"❌ Error: {str(e)}")
    st.exception(e)