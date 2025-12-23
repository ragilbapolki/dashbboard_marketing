import streamlit as st
import geopandas as gpd
import pandas as pd
import folium
from streamlit_folium import st_folium
from pathlib import Path
import os
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
import time
import plotly.graph_objects as go

st.set_page_config(page_title="Dashboard ACH/GROWTH YTD",
                   page_icon="🗺️",
                   layout="wide")

st.markdown("""
<style>
    .main-title {
        text-align: center;
        color: #1f77b4;
        font-size: 2.5em;
        font-weight: bold;
        margin-bottom: 0.5em;
        text-shadow: 2px 2px 4px rgba(0,0,0,0.1);
    }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1rem;
        border-radius: 10px;
        color: white;
        text-align: center;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    .stMetric {
        background-color: #f8f9fa;
        padding: 1rem;
        border-radius: 8px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
    div[data-testid="stExpander"] {
        border: 1px solid #e0e0e0;
        border-radius: 8px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
</style>
""", unsafe_allow_html=True)

st.markdown("<h1 class='main-title'>🗺️ Dashboard ACH/GROWTH YTD</h1>", unsafe_allow_html=True)

# Initialize session state
if 'merged_gdf' not in st.session_state:
    st.session_state['merged_gdf'] = None
if 'metric_type' not in st.session_state:
    st.session_state['metric_type'] = 'Achievement'
if 'data_loaded' not in st.session_state:
    st.session_state['data_loaded'] = False
if 'avg_achievement' not in st.session_state:
    st.session_state['avg_achievement'] = None
if 'avg_growth' not in st.session_state:
    st.session_state['avg_growth'] = None

with st.sidebar:
    st.header("⚙️ Achievement / Growth")
    metric_type = st.radio(
        "Pilih :", 
        ["Achievement", "Growth"], 
        key="metric_radio",
        help="Pilih metrik yang ingin ditampilkan di peta"
    )
    
    if metric_type != st.session_state['metric_type']:
        st.session_state['metric_type'] = metric_type
    
    st.divider()
    st.info("📁 **File yang digunakan:**\n- regional.shp")

@st.cache_data
def load_shapefile_local(filename="regional.shp"):
    try:
        if os.path.exists(filename):
            gdf = gpd.read_file(filename)
        else:
            raise FileNotFoundError(f"File {filename} tidak ditemukan di folder")
        
        if 'geometry' not in gdf.columns:
            raise ValueError(f"Shapefile tidak mengandung kolom 'geometry'")

        if gdf.geometry.isna().all():
            raise ValueError("Shapefile memiliki kolom geometry tetapi semua nilainya NULL/NaN")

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
            encodings = ['utf-8', 'latin-1', 'iso-8859-1', 'cp1252', 'windows-1252']
            for encoding in encodings:
                try:
                    df = pd.read_csv(
                        filename, 
                        encoding=encoding,
                        on_bad_lines='skip',
                        sep=',',
                        engine='python'
                    )
                    return df
                except (UnicodeDecodeError, pd.errors.ParserError):
                    continue
            raise ValueError(f"Tidak bisa membaca CSV dengan encoding yang tersedia")
        else:
            raise FileNotFoundError(f"File {filename} tidak ditemukan di folder")
    except Exception as e:
        st.error(f"Error loading CSV: {str(e)}")
        return None

def join_data(gdf, df, id_field_shp, id_field_csv):
    gdf = gdf.copy()
    df = df.copy()
    
    try:
        gdf[id_field_shp] = pd.to_numeric(gdf[id_field_shp], errors='coerce').astype('Int64')
        df[id_field_csv] = pd.to_numeric(df[id_field_csv], errors='coerce').astype('Int64')
    except Exception as e:
        st.warning(f"⚠️ Konversi ke integer gagal, mencoba string: {str(e)}")
        gdf[id_field_shp] = gdf[id_field_shp].astype(str)
        df[id_field_csv] = df[id_field_csv].astype(str)
    
    merged = gdf.merge(df, left_on=id_field_shp, right_on=id_field_csv, how='left', validate="m:1")
    
    return merged

def create_speedometer(value, title, metric_type="Achievement", animate=True):
    """Enhanced speedometer with beautiful animations and gradients"""
    if metric_type == "Achievement":
        color_ranges = [
            (0, 85, "#D32F2F"),
            (85, 95, "#FF6B6B"),
            (95, 100, "#FFA726"),
            (100, 110, "#90EE90"),
            (110, 150, "#2E7D32")
        ]
        range_max = 150
        range_min = 0
    else:
        color_ranges = [
            (-30, -10, "#D32F2F"),
            (-10, 0, "#FF5252"),
            (0, 20, "#FFA726"),
            (20, 30, "#FFD93D"),
            (30, 60, "#2E7D32")
        ]
        range_max = 60
        range_min = -30
    
    # Create gauge chart with enhanced styling
    fig = go.Figure(go.Indicator(
        mode = "gauge+number+delta",
        value = value if value is not None else 0,
        domain = {'x': [0, 1], 'y': [0, 1]},
        title = {
            'text': title, 
            'font': {
                'size': 24, 
                'color': '#1f77b4', 
                'family': 'Arial Black'
            }
        },
        number = {
            'suffix': "%", 
            'font': {'size': 48, 'color': '#2c3e50'},
            'valueformat': '.2f'
        },
        delta = {
            'reference': 100 if metric_type == "Achievement" else 0,
            'increasing': {'color': "#2E7D32"},
            'decreasing': {'color': "#D32F2F"},
            'font': {'size': 18}
        },
        gauge = {
            'axis': {
                'range': [range_min, range_max], 
                'tickwidth': 2, 
                'tickcolor': "#34495e",
                'tickmode': 'linear',
                'tick0': range_min,
                'dtick': (range_max - range_min) / 10,
                'tickfont': {'size': 12, 'color': '#2c3e50'}
            },
            'bar': {
                'color': "#1f77b4", 
                'thickness': 0.3,
                'line': {'color': '#ffffff', 'width': 2}
            },
            'bgcolor': "#ecf0f1",
            'borderwidth': 3,
            'bordercolor': "#34495e",
            'steps': [
                {'range': [r[0], r[1]], 'color': r[2], 'line': {'width': 0}} 
                for r in color_ranges
            ],
            'threshold': {
                'line': {'color': "#2c3e50", 'width': 5},
                'thickness': 0.8,
                'value': value if value is not None else 0
            }
        }
    ))
    
    # Enhanced layout with animation
    fig.update_layout(
        height=350,
        margin=dict(l=30, r=30, t=80, b=30),
        paper_bgcolor="rgba(255,255,255,0.95)",
        plot_bgcolor="rgba(255,255,255,0)",
        font={'color': "#2c3e50", 'family': "Arial"},
        transition={
            'duration': 1000,
            'easing': 'cubic-in-out'
        }
    )
    
    # Add animation on first load
    if animate:
        fig.update_traces(
            selector=dict(type='indicator'),
            mode="gauge+number+delta"
        )
        fig.layout.transition.duration = 1500
    
    return fig

def save_map_as_png(folium_map, output_path="map.png"):
    tmp_html = "temp_map.html"
    folium_map.save(tmp_html)
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--window-size=2000,1200")
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    driver.get(f"file://{os.getcwd()}/{tmp_html}")
    time.sleep(2)
    driver.save_screenshot(output_path)
    driver.quit()
    if os.path.exists(tmp_html):
        os.remove(tmp_html)
    return output_path

def create_map(_gdf, value_column=None, metric_type="Achievement"):
    minx, miny, maxx, maxy = _gdf.total_bounds
    center_lat = (miny + maxy) / 2
    center_lon = (minx + maxx) / 2
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=5,
        tiles='CartoDB positron'
    )
    m.fit_bounds([[miny, minx], [maxy, maxx]])
    
    def style_function(feature):
        value = feature['properties'].get(value_column)

        if value_column and value is not None:
            try:
                v = float(value)
            except:
                v = None

            if v is None:
                color = '#CCCCCC'
            else:
                if metric_type == "Achievement":
                    if v < 85:
                        color = '#D32F2F'
                    elif v < 90:
                        color = '#FF5252'
                    elif v < 95:
                        color = '#FF6B6B'
                    elif v < 100:
                        color = '#FFA726'
                    elif v < 105:
                        color = '#90EE90'
                    elif v < 110:
                        color = '#66BB6A'
                    else:
                        color = '#2E7D32'
                else:
                    if v < -20:
                        color = '#B71C1C'
                    elif v < -10:
                        color = '#D32F2F'
                    elif v < 0:
                        color = '#FF5252'
                    elif v < 10:
                        color = '#FFA726'
                    elif v < 20:
                        color = '#FFD93D'
                    elif v < 30:
                        color = '#90EE90'
                    elif v < 40:
                        color = '#66BB6A'
                    else:
                        color = '#2E7D32'
        else:
            color = '#CCCCCC'

        return {
            'fillColor': color,
            'color': '#000000',
            'weight': 0.6,
            'fillOpacity': 0.7
        }

    tooltip_fields = [c for c in _gdf.columns if c != 'geometry'][:8]

    folium.GeoJson(
        data=_gdf.__geo_interface__,
        name="Layer",
        style_function=style_function,
        tooltip=folium.GeoJsonTooltip(
            fields=tooltip_fields,
            aliases=[f"{f}: " for f in tooltip_fields]
        )
    ).add_to(m)
    
    regional_offices = {
        'Regional 1': {'city': 'Medan', 'lat': 3.5952, 'lon': 98.6722},
        'Regional 2': {'city': 'Jakarta', 'lat': -6.2088, 'lon': 106.8456},
        'Regional 3': {'city': 'Solo', 'lat': -7.5755, 'lon': 110.8243},
        'Regional 4': {'city': 'Surabaya', 'lat': -7.2575, 'lon': 112.7521},
        'Regional 5': {'city': 'Banjarmasin', 'lat': -3.3194, 'lon': 114.5906},
        'R1': {'city': 'Medan', 'lat': 3.5952, 'lon': 98.6722},
        'R2': {'city': 'Jakarta', 'lat': -6.2088, 'lon': 106.8456},
        'R3': {'city': 'Solo', 'lat': -7.5755, 'lon': 110.8243},
        'R4': {'city': 'Surabaya', 'lat': -7.2575, 'lon': 112.7521},
        'R5': {'city': 'Banjarmasin', 'lat': -3.3194, 'lon': 114.5906}
    }

    for idx, row in _gdf.iterrows():
        try:
            regional_name = row.get('Regional', row.get('RegionalDesc', f"Regional {idx+1}"))

            if 'Regional' in str(regional_name):
                short_name = regional_name.replace('Regional ', 'R')
            else:
                short_name = regional_name

            office_info = regional_offices.get(regional_name, regional_offices.get(short_name))

            if office_info:
                pin_lat = office_info['lat']
                pin_lon = office_info['lon']
                office_city = office_info['city']
            else:
                centroid = row.geometry.centroid
                pin_lat = centroid.y
                pin_lon = centroid.x
                office_city = 'Unknown'

            if metric_type == "Achievement":
                val = row.get('Achievement', None)
            else:
                val = row.get('Growth', None)

            if val is not None:
                label_text = f"{short_name}: {float(val):.1f}%"
            else:
                label_text = f"{short_name}"

            folium.Marker(
                location=[pin_lat, pin_lon],
                icon=folium.DivIcon(html=f'''
                    <div style="
                        font-size: 13px; 
                        font-weight: bold;
                        color: #000;
                        white-space: nowrap;
                        text-shadow:-1px -1px 0 #fff,1px -1px 0 #fff,-1px 1px 0 #fff,1px 1px 0 #fff;
                    ">
                    📍 {label_text}
                    </div>
                '''),
                tooltip=f"{short_name} - Kantor: {office_city}"
            ).add_to(m)

        except Exception:
            pass
    
    if metric_type == "Achievement":
        legend_html = '''
        <div style="position: fixed; bottom: 50px; right: 50px; width: 240px;
                    background: #fff; z-index:9999; font-size:13px;
                    border:2px solid #666; padding: 15px; border-radius:10px;">
        <b style="font-size: 15px;">📊 Legend - Achievement</b><br><br>
        <i style="background:#D32F2F;width:24px;height:14px;display:inline-block;"></i>&nbsp; < 85%<br>
        <i style="background:#FF5252;width:24px;height:14px;display:inline-block;"></i>&nbsp; 85% - 89%<br>
        <i style="background:#FF6B6B;width:24px;height:14px;display:inline-block;"></i>&nbsp; 90% - 94%<br>
        <i style="background:#FFA726;width:24px;height:14px;display:inline-block;"></i>&nbsp; 95% - 99%<br>
        <i style="background:#90EE90;width:24px;height:14px;display:inline-block;"></i>&nbsp; 100% - 104%<br>
        <i style="background:#66BB6A;width:24px;height:14px;display:inline-block;"></i>&nbsp; 105% - 110%<br>
        <i style="background:#2E7D32;width:24px;height:14px;display:inline-block;"></i>&nbsp; > 110%<br>
        </div>
        '''
    else:
        legend_html = '''
        <div style="position: fixed; bottom: 50px; right: 50px; width: 240px;
                    background: #fff; z-index:9999; font-size:13px;
                    border:2px solid #666; padding: 15px; border-radius:10px;">
        <b style="font-size: 15px;">📈 Legend - Growth</b><br><br>
        <i style="background:#B71C1C;width:24px;height:14px;display:inline-block;"></i>&nbsp; < -20%<br>
        <i style="background:#D32F2F;width:24px;height:14px;display:inline-block;"></i>&nbsp; -20 to -10%<br>
        <i style="background:#FF5252;width:24px;height:14px;display:inline-block;"></i>&nbsp; -10 to 0%<br>
        <i style="background:#FFA726;width:24px;height:14px;display:inline-block;"></i>&nbsp; 0 - 9%<br>
        <i style="background:#FFD93D;width:24px;height:14px;display:inline-block;"></i>&nbsp; 10 - 19%<br>
        <i style="background:#90EE90;width:24px;height:14px;display:inline-block;"></i>&nbsp; 20 - 29%<br>
        <i style="background:#66BB6A;width:24px;height:14px;display:inline-block;"></i>&nbsp; 30 - 39%<br>
        <i style="background:#2E7D32;width:24px;height:14px;display:inline-block;"></i>&nbsp; ≥ 40%<br>
        </div>
        '''

    m.get_root().html.add_child(folium.Element(legend_html))

    return m

# File checking in sidebar
st.sidebar.divider()
current_dir = os.getcwd()
files_to_check = {
    'regional.shp': os.path.exists('regional.shp'),
    'regional.shx': os.path.exists('regional.shx'),
    'regional.dbf': os.path.exists('regional.dbf'),
    'regional.prj': os.path.exists('regional.prj'),
}

st.sidebar.write("**Status File:**")
all_files_exist = True
for filename, exists in files_to_check.items():
    status = "✅" if exists else "❌"
    st.sidebar.write(f"{status} {filename}")
    if filename in ['regional.shp', 'regional.shx', 'regional.dbf']:
        if not exists:
            all_files_exist = False

if not all_files_exist:
    st.warning("⚠️ File tidak lengkap! Pastikan semua file ada di folder.")
    st.info("""
    **File yang WAJIB ada:**
    - ✅ regional.shp
    - ✅ regional.shx
    - ✅ regional.dbf (PENTING!)
    
    **File optional:**
    - regional.prj (untuk CRS/koordinat)
    """)

try:
    # Load data only once
    if not st.session_state['data_loaded'] and all_files_exist:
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
                st.session_state['avg_achievement'] = merged_gdf['Achievement'].mean()
                st.session_state['avg_growth'] = merged_gdf['Growth'].mean()
                st.session_state['data_loaded'] = True
    
    # Display speedometers (no rerun needed)
    if st.session_state['data_loaded'] and st.session_state['merged_gdf'] is not None:
        merged_gdf = st.session_state['merged_gdf']
        avg_achievement = st.session_state['avg_achievement']
        avg_growth = st.session_state['avg_growth']
        
        st.divider()
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("<h4 style='text-align: center; color: #2c3e50;'>📈 GROWTH YTD</h4>", unsafe_allow_html=True)
            speedometer_growth = create_speedometer(
                avg_growth, 
                f"Growth Rate",
                "Growth",
                animate=True
            )
            st.plotly_chart(speedometer_growth, use_container_width=True, key="growth_speedometer")
        
        with col2:
            st.markdown("<h4 style='text-align: center; color: #2c3e50;'>📊 ACH YTD</h4>", unsafe_allow_html=True)
            speedometer_ach = create_speedometer(
                avg_achievement, 
                f"Achievement Rate",
                "Achievement",
                animate=True
            )
            st.plotly_chart(speedometer_ach, use_container_width=True, key="ach_speedometer")
        
        st.divider()
        
        # Map section (updates based on radio button selection)
        current_field = "Achievement" if metric_type == "Achievement" else "Growth"
        st.markdown(f"### 🗺️ Map - {metric_type}")
        
        if metric_type == "Achievement":
            st.info("📊 **Warna berdasarkan Achievement:** Merah = rendah (<85%) → Hijau = tinggi (>110%)")
        else:
            st.info("📈 **Warna berdasarkan Growth:** Merah = negatif (<-20%) → Hijau = tinggi (>40%)")
        
        map_obj = create_map(merged_gdf, value_column=current_field, metric_type=metric_type)
        st_folium(map_obj, width=1400, height=700, key=f"main_map_{metric_type}")
        
        png_path = save_map_as_png(map_obj, "regional_map.png")
        with open(png_path, "rb") as f:
            st.download_button(
                "📥 Download Map (PNG)",
                data=f,
                file_name="regional_map.png",
                mime="image/png",
                use_container_width=True
            )
        
        st.divider()
        st.markdown("### 📋 Data Table")
        try:
            display_df = merged_gdf.drop(columns=['geometry'])
            st.dataframe(display_df, use_container_width=True, height=350)
        except Exception:
            st.dataframe(merged_gdf, use_container_width=True, height=350)
    
    elif all_files_exist:
        st.error("❌ Gagal memuat file. Pastikan file 'regional.shp' dan 'regional_dummy.csv' ada di folder yang sama")

except Exception as e:
    st.error(f"❌ Error: {str(e)}")
    st.exception(e)
    st.divider()
    st.divider()
    st.subheader("📋 Contoh Format CSV (regional_dummy.csv)")
    example_df = pd.DataFrame({
        'RegKey': [1, 2, 3, 4, 5],
        'Regional': ['Regional 1', 'Regional 2', 'Regional 3', 'Regional 4', 'Regional 5'],
        'Achievement': [92.45, 104.56, 82.45, 101.23, 86.45],
        'Growth': [15.32, 28.34, 5.67, 22.45, 10.23]
    })
    st.dataframe(example_df, use_container_width=True)