import streamlit as st
import geopandas as gpd
import pandas as pd
import folium
from streamlit_folium import st_folium
import os
import requests
from requests.auth import HTTPBasicAuth
import urllib3
from datetime import datetime
from streamlit_echarts import st_echarts
import time

urllib3.disable_warnings()

st.set_page_config(page_title="Dashboard ACH/GROWTH YTD", page_icon="🗺️", layout="wide")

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
        margin-bottom: 0.3em;
        margin-top: 0.3em;
        padding: 0.3rem;
    }
    .contribution-text {
        font-size: 1em;
        padding: 0.3rem;
        border-left: 4px solid #1f77b4;
        background-color: #f8f9fa;
        margin-top: -0.5em;
        margin-bottom: 0.5em;
    }
    div[data-testid="stHorizontalBlock"] {
        gap: 0.2rem;
        margin-top: -0.5em;
    }
    .stDataFrame {
        border: 1px solid #ddd;
    }
    h2 {
        margin-top: 0;
        margin-bottom: 0.5em;
    }
    hr {
        margin-top: 0.3rem;
        margin-bottom: 0.3rem;
    }
</style>
""", unsafe_allow_html=True)

if 'merged_gdf' not in st.session_state:
    st.session_state['merged_gdf'] = None
if 'data_loaded' not in st.session_state:
    st.session_state['data_loaded'] = False
if 'category5_list' not in st.session_state:
    st.session_state['category5_list'] = []
if 'tobacco_group_list' not in st.session_state:
    st.session_state['tobacco_group_list'] = []
if 'family_list' not in st.session_state:
    st.session_state['family_list'] = []
if 'current_cycle_info' not in st.session_state:
    st.session_state['current_cycle_info'] = None
if 'loaded_data' not in st.session_state:
    st.session_state['loaded_data'] = None
if 'loaded_filters' not in st.session_state:
    st.session_state['loaded_filters'] = {}

API_URL_MAPBRAND = "https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDSV_MAPBRAND_CDS/ZCDSV_MAPBRAND"
API_URL_CYCLE = "https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDSV_ZPSDT003_CDS/ZCDSV_ZPSDT003"
USERNAME = "wim-rfc"
PASSWORD = "Initial@999@"

@st.cache_data
def fetch_category5_from_api():
    try:
        response = requests.get(API_URL_MAPBRAND, auth=HTTPBasicAuth(USERNAME, PASSWORD),
                                headers={'Accept': 'application/json'}, timeout=30, verify=False)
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
def get_current_cycle():
    try:
        response = requests.get(API_URL_CYCLE, auth=HTTPBasicAuth(USERNAME, PASSWORD),
                                headers={'Accept': 'application/json'}, timeout=30, verify=False)
        if response.status_code == 200:
            data = response.json()
            results = data.get('d', {}).get('results', [])
            current_date = datetime.now()
            for result in results:
                fromdat_str = result.get('fromdat', '')
                todat_str = result.get('todat', '')
                if fromdat_str and todat_str:
                    fromdat_timestamp = int(fromdat_str.replace('/Date(', '').replace(')/', '')) / 1000
                    todat_timestamp = int(todat_str.replace('/Date(', '').replace(')/', '')) / 1000
                    fromdat = datetime.fromtimestamp(fromdat_timestamp)
                    todat = datetime.fromtimestamp(todat_timestamp)
                    if fromdat <= current_date <= todat:
                        return {'cycle': result.get('cycle'), 'cycle_year': result.get('cycle_year')}
            if results:
                latest = results[-1]
                return {'cycle': latest.get('cycle'), 'cycle_year': latest.get('cycle_year')}
        return None
    except Exception as e:
        st.error(f"Error fetching cycle info: {str(e)}")
        return None

@st.cache_data
def fetch_ach_growth_data(cycle_year, cycle, selected_brands=None, selected_tobacco=None, selected_family=None):
    try:
        url = f"https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDS_SD_ACH_GROWTH_YTD_CDS/ZCDS_SD_ACH_GROWTH_YTD(p_year='{cycle_year}',p_cycle={cycle},p_unit='BOX')/Set?$format=json"
        response = requests.get(url, auth=HTTPBasicAuth(USERNAME, PASSWORD),
                                headers={'Accept': 'application/json'}, timeout=30, verify=False)
        if response.status_code == 200:
            data = response.json()
            results = data.get('d', {}).get('results', [])
            df = pd.DataFrame(results)
            if len(df) == 0:
                return df
            numeric_cols = ['sales_ytd', 'sales_ytd_ly', 'ytd_ae', 'current_cycle_ae', 'ytd_ae_ly']
            for i in range(1, 14):
                numeric_cols.append(f'sales_cy{i}')
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
            
            # Filter untuk multiple brands
            if selected_brands and len(selected_brands) > 0 and 'All' not in selected_brands:
                map_response = requests.get(API_URL_MAPBRAND, auth=HTTPBasicAuth(USERNAME, PASSWORD),
                                            headers={'Accept': 'application/json'}, timeout=30, verify=False)
                if map_response.status_code == 200:
                    map_data = map_response.json()
                    map_results = map_data.get('d', {}).get('results', [])
                    matkl_list = [r.get('matkl') for r in map_results if r.get('category5') in selected_brands]
                    df = df[df['material_group'].isin(matkl_list)]
            
            if selected_tobacco and selected_tobacco != 'All':
                if 'tobacco_group' in df.columns:
                    df = df[df['tobacco_group'] == selected_tobacco]
            if selected_family and selected_family != 'All':
                if 'family' in df.columns:
                    df = df[df['family'] == selected_family]
            df['ach_ytd'] = 0.0
            mask_ach = df['ytd_ae'] > 0
            df.loc[mask_ach, 'ach_ytd'] = (df.loc[mask_ach, 'sales_ytd'] / df.loc[mask_ach, 'ytd_ae']) * 100
            df['growth_ytd'] = 0.0
            mask_growth = df['sales_ytd_ly'] > 0
            df.loc[mask_growth, 'growth_ytd'] = ((df.loc[mask_growth, 'sales_ytd'] - df.loc[mask_growth, 'sales_ytd_ly']) / df.loc[mask_growth, 'sales_ytd_ly']) * 100
            last_cycle = 10 
            for i in range(13, 0, -1):
                col = f'sales_cy{i}'
                if col in df.columns and df[col].sum() > 0:
                    last_cycle = i
                    break
            df['ach_ae_cy'] = 0.0
            mask_ach_ae = df['current_cycle_ae'] > 0
            df.loc[mask_ach_ae, 'ach_ae_cy'] = (df.loc[mask_ach_ae, f'sales_cy{last_cycle}'] / df.loc[mask_ach_ae, 'current_cycle_ae']) * 100
            return df
        else:
            st.error(f"API Error: {response.status_code}")
            return pd.DataFrame()
    except Exception as e:
        st.error(f"Error fetching ACH/GROWTH data: {str(e)}")
        return pd.DataFrame()

@st.cache_data
def get_distinct_values(df, column):
    if column in df.columns:
        values = df[column].dropna().astype(str).str.strip()
        values = values[values != '']
        return sorted(values.unique().tolist())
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

def join_data_with_regional(gdf, df_ach):
    if 'regional' in df_ach.columns:
        regional_data = df_ach.groupby('regional').agg({'sales_ytd': 'sum', 'sales_ytd_ly': 'sum', 'ytd_ae': 'sum'}).reset_index()
        regional_data['ach_ytd'] = 0.0
        mask_ach = regional_data['ytd_ae'] > 0
        regional_data.loc[mask_ach, 'ach_ytd'] = (regional_data.loc[mask_ach, 'sales_ytd'] / regional_data.loc[mask_ach, 'ytd_ae']) * 100
        regional_data['growth_ytd'] = 0.0
        mask_growth = regional_data['sales_ytd_ly'] > 0
        regional_data.loc[mask_growth, 'growth_ytd'] = ((regional_data.loc[mask_growth, 'sales_ytd'] - regional_data.loc[mask_growth, 'sales_ytd_ly']) / regional_data.loc[mask_growth, 'sales_ytd_ly']) * 100
        def extract_regional_number(regional_str):
            import re
            if pd.isna(regional_str):
                return None
            match = re.search(r'(\d+)', str(regional_str))
            if match:
                return int(match.group(1))
            return None
        regional_data['RegKey'] = regional_data['regional'].apply(extract_regional_number)
        regional_data = regional_data.dropna(subset=['RegKey'])
        regional_data['RegKey'] = regional_data['RegKey'].astype(int)
        gdf = gdf.copy()
        if 'RegKey' in gdf.columns:
            gdf['RegKey'] = pd.to_numeric(gdf['RegKey'], errors='coerce').astype('Int64')
        merged = gdf.merge(regional_data, on='RegKey', how='left')
        merged = merged.rename(columns={'ach_ytd': 'Achievement', 'growth_ytd': 'Growth'})
        if 'RegDesc' in merged.columns:
            merged['Regional'] = merged['RegDesc']
        elif 'regional' in merged.columns:
            merged['Regional'] = merged['regional']
        else:
            merged['Regional'] = 'R' + merged['RegKey'].astype(str)
        return merged
    return gdf

def create_echarts_gauge(value, title, metric_type="Achievement"):
    if metric_type == "Achievement":
        axis_line_colors = [[0.6, '#FF0000'], [0.633, '#FF4500'], [0.667, '#FFA500'], [0.733, '#00FF00'], [1, '#00AA00']]
        range_max = 150
        range_min = 0
    else:
        axis_line_colors = [[0.333, '#FF0000'], [0.444, '#FF4500'], [0.667, '#FFA500'], [0.778, '#FFD700'], [1, '#00AA00']]
        range_max = 60
        range_min = -30
    animation_key = int(time.time() * 1000)
    option = {
        "title": {"text": title, "left": "center", "top": "5%", "textStyle": {"fontSize": 12, "fontWeight": "bold", "color": "#1f77b4"}},
        "animation": True, "animationDuration": 2000, "animationEasing": "elasticOut", "animationDelay": 0,
        "series": [{
            "type": "gauge", "startAngle": 180, "endAngle": 0, "center": ["50%", "75%"], "radius": "90%",
            "min": range_min, "max": range_max, "splitNumber": 10,
            "axisLine": {"lineStyle": {"width": 20, "color": axis_line_colors}},
            "pointer": {"icon": "path://M12.8,0.7l12,40.1H0.7L12.8,0.7z", "length": "70%", "width": 8, "offsetCenter": [0, "-40%"], "itemStyle": {"color": "#000000"}},
            "axisTick": {"length": 8, "lineStyle": {"color": "auto", "width": 2}},
            "splitLine": {"length": 12, "lineStyle": {"color": "auto", "width": 3}},
            "axisLabel": {"color": "#000000", "fontSize": 9, "distance": -35, "rotate": "tangential"},
            "title": {"show": False},
            "detail": {"fontSize": 17, "fontWeight": "bold", "offsetCenter": [0, "-5%"], "valueAnimation": True, "formatter": "{value}%", "color": "#000000"},
            "data": [{"value": round(value, 1) if value is not None else 0, "name": ""}]
        }],
        "animationKey": animation_key
    }
    return option

def create_map_with_fixed_pins(gdf, total_achievement):
    fixed_positions = {'R1': {'lat': 4.0, 'lon': 98.5}, 'R2': {'lat': -6.2, 'lon': 106.8}, 'R3': {'lat': -7.5, 'lon': 110.3}, 
                       'R4': {'lat': -6.8, 'lon': 113.5}, 'R5': {'lat': -3.3, 'lon': 114.8}, 'R6': {'lat': 0.5, 'lon': 101.5}}
    indonesia_bounds = [[-11.5, 94], [6.5, 145]]
    center_lat = -2.0
    center_lon = 119.0
    m = folium.Map(location=[center_lat, center_lon], zoom_start=4.7, tiles='CartoDB positron', dragging=False,
                   zoom_control=False, scrollWheelZoom=False, doubleClickZoom=False, touchZoom=False,
                   max_bounds=True, min_zoom=4.7, max_zoom=4.7)
    m.fit_bounds(indonesia_bounds)
    def get_color_by_achievement(v):
        if v is None:
            return '#CCCCCC'
        if v < 90:
            return '#ff0505'
        elif v < 95:
            return '#ff8400'
        elif v < 100:
            return '#fae902'
        elif v < 105:
            return '#05f505'
        elif v < 110:
            return '#05f505'
        else:
            return '#018a01'
    def style_function(feature):
        ach_value = feature['properties'].get('Achievement')
        try:
            v = float(ach_value) if ach_value is not None else None
        except:
            v = None
        color = get_color_by_achievement(v)
        return {'fillColor': color, 'color': '#000000', 'weight': 0.6, 'fillOpacity': 0.7}
    folium.GeoJson(data=gdf.__geo_interface__, name="Layer", style_function=style_function).add_to(m)
    for idx, row in gdf.iterrows():
        try:
            if 'Regional' in row and pd.notna(row['Regional']):
                regional_name = str(row['Regional'])
            elif 'RegDesc' in row and pd.notna(row['RegDesc']):
                regional_name = str(row['RegDesc'])
            elif 'RegKey' in row and pd.notna(row['RegKey']):
                regional_name = f"R{int(row['RegKey'])}"
            else:
                regional_name = f"R{idx+1}"
            if 'Regional' in regional_name or 'regional' in regional_name.lower():
                short_name = regional_name.replace('Regional ', 'R').replace('regional ', 'R').strip()
            else:
                import re
                match = re.search(r'(\d+)', regional_name)
                if match:
                    short_name = f"R{match.group(1)}"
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
            if ach_val is not None and total_achievement > 0:
                contribution = (float(ach_val) / total_achievement) * 100
            else:
                contribution = 0
            ach_str = f"{float(ach_val):.0f}%" if ach_val is not None else "N/A"
            growth_str = f"{float(growth_val):.0f}%" if growth_val is not None else "N/A"
            label_text = f"📍 {short_name}({contribution:.0f}%): \n {ach_str} | {growth_str}"
            folium.Marker(location=[pin_lat, pin_lon], icon=folium.DivIcon(html=f'''
                <div style="font-size: 11px; font-weight: bold; color: #000000; white-space: nowrap;
                    text-shadow: -1px -1px 0 #fff, 1px -1px 0 #fff, -1px 1px 0 #fff, 1px 1px 0 #fff,
                    -2px 0 0 #fff, 2px 0 0 #fff, 0 -2px 0 #fff, 0 2px 0 #fff;">{label_text}</div>''')).add_to(m)
        except Exception as e:
            pass
    legend_html = '''
    <div style="position: fixed; bottom: 40px; right: 40px; width: 180px; background: #fff; z-index:9999; font-size:10px;
                border:2px solid #000; padding: 10px; border-radius:8px; box-shadow: 0 4px 6px rgba(0,0,0,0.3);">
    <b style="font-size: 12px;">📊 Achievement</b><br><br>
    <i style="background:#FF0000;width:18px;height:10px;display:inline-block;border:1px solid #000;"></i>&nbsp; < 90%<br>
    <i style="background:#FF4500;width:18px;height:10px;display:inline-block;border:1px solid #000;"></i>&nbsp; 90-94%<br>
    <i style="background:#FFA500;width:18px;height:10px;display:inline-block;border:1px solid #000;"></i>&nbsp; 95-99%<br>
    <i style="background:#00FF00;width:18px;height:10px;display:inline-block;border:1px solid #000;"></i>&nbsp; 100-104%<br>
    <i style="background:#00DD00;width:18px;height:10px;display:inline-block;border:1px solid #000;"></i>&nbsp; 105-110%<br>
    <i style="background:#00AA00;width:18px;height:10px;display:inline-block;border:1px solid #000;"></i>&nbsp; > 110%<br></div>'''
    m.get_root().html.add_child(folium.Element(legend_html))
    return m

st.markdown("<div class='main-title'>NASIONAL ACH | GROWTH YTD</div>", unsafe_allow_html=True)

with st.sidebar:
    st.header("⚙️ Filter")
    if not st.session_state['current_cycle_info']:
        with st.spinner("Loading cycle info..."):
            st.session_state['current_cycle_info'] = get_current_cycle()
    if not st.session_state['category5_list']:
        with st.spinner("Loading Brand list..."):
            category5_list = fetch_category5_from_api()
            st.session_state['category5_list'] = category5_list
    if st.session_state['current_cycle_info'] and (not st.session_state['tobacco_group_list'] or not st.session_state['family_list']):
        cycle_info = st.session_state['current_cycle_info']
        df_full = fetch_ach_growth_data(cycle_info['cycle_year'], cycle_info['cycle'], None, None, None)
        if len(df_full) > 0:
            st.session_state['tobacco_group_list'] = get_distinct_values(df_full, 'tobacco_group')
            st.session_state['family_list'] = get_distinct_values(df_full, 'family')
    
    # Multiple selection untuk Brand
    category5_options = ['All'] + st.session_state['category5_list']
    selected_category5 = st.multiselect(
        "Brand (Multiple Selection)", 
        options=category5_options, 
        default=['All'],
        key="category5_filter"
    )
    
    tobacco_options = ['All'] + st.session_state['tobacco_group_list']
    selected_tobacco = st.selectbox("Tobacco Group", options=tobacco_options, index=0, key="tobacco_filter")
    family_options = ['All'] + st.session_state['family_list']
    selected_family = st.selectbox("Family", options=family_options, index=0, key="family_filter")
    
    st.divider()
    
    # Tombol Load Data
    load_button = st.button("🔄 Load Data", type="primary", use_container_width=True)
    
    st.divider()
    
    # Info filter yang sedang aktif
    if st.session_state['loaded_filters']:
        st.success("✅ Data loaded with filters:")
        loaded_brands = st.session_state['loaded_filters'].get('brands', ['All'])
        brands_display = ', '.join(loaded_brands) if len(loaded_brands) <= 3 else f"{', '.join(loaded_brands[:3])}... (+{len(loaded_brands)-3} more)"
        st.info(f"📊 **Brand:** {brands_display}\n\n"
                f"🚬 **Tobacco:** {st.session_state['loaded_filters'].get('tobacco', 'All')}\n\n"
                f"👨‍👩‍👧‍👦 **Family:** {st.session_state['loaded_filters'].get('family', 'All')}")
    
    if st.session_state['current_cycle_info']:
        st.divider()
        st.info(f"📅 **Cycle:** {st.session_state['current_cycle_info']['cycle']}\n\n"
                f"📆 **Year:** {st.session_state['current_cycle_info']['cycle_year']}")

# Logic untuk load data ketika button diklik
if load_button:
    if 'All' in selected_category5 and selected_tobacco == 'All' and selected_family == 'All':
        st.warning("⚠️ Silakan pilih minimal satu filter (Brand, Tobacco Group, atau Family) untuk menampilkan dashboard")
    else:
        with st.spinner("Loading data..."):
            try:
                if st.session_state['current_cycle_info']:
                    cycle_info = st.session_state['current_cycle_info']
                    
                    # Filter brands: jika 'All' dipilih, gunakan None
                    brands_to_filter = None if 'All' in selected_category5 else selected_category5
                    
                    df_ach = fetch_ach_growth_data(
                        cycle_info['cycle_year'],
                        cycle_info['cycle'],
                        brands_to_filter,
                        selected_tobacco,
                        selected_family
                    )
                    
                    if len(df_ach) > 0:
                        # Simpan data yang berhasil di-load
                        st.session_state['loaded_data'] = df_ach
                        st.session_state['loaded_filters'] = {
                            'brands': selected_category5,
                            'tobacco': selected_tobacco,
                            'family': selected_family
                        }
                        st.success("✅ Data berhasil dimuat!")
                    else:
                        st.error("❌ Tidak ada data untuk filter yang dipilih")
                else:
                    st.error("Could not determine current cycle")
            except Exception as e:
                st.error(f"❌ Error: {str(e)}")

# Tampilkan data jika sudah di-load
if st.session_state['loaded_data'] is not None:
    try:
        df_ach = st.session_state['loaded_data']
        loaded_filters = st.session_state['loaded_filters']
        
        selected_category5 = loaded_filters['brands']
        selected_tobacco = loaded_filters['tobacco']
        selected_family = loaded_filters['family']
        
        gdf = load_shapefile_local("regional.shp")
        
        if gdf is not None:
            merged_gdf = join_data_with_regional(gdf, df_ach)
            total_achievement = merged_gdf['Achievement'].sum()
            avg_achievement = merged_gdf['Achievement'].mean()
            avg_growth = merged_gdf['Growth'].mean()
            contributions = []
            for idx, row in merged_gdf.iterrows():
                if 'Regional' in row and pd.notna(row['Regional']):
                    regional_name = str(row['Regional'])
                elif 'RegDesc' in row and pd.notna(row['RegDesc']):
                    regional_name = str(row['RegDesc'])
                elif 'RegKey' in row and pd.notna(row['RegKey']):
                    regional_name = f"R{int(row['RegKey'])}"
                else:
                    regional_name = f"R{idx+1}"
                if 'Regional' in regional_name or 'regional' in regional_name.lower():
                    short_name = regional_name.replace('Regional ', 'R').replace('regional ', 'R').strip()
                else:
                    import re
                    match = re.search(r'(\d+)', regional_name)
                    if match:
                        short_name = f"R{match.group(1)}"
                    else:
                        short_name = regional_name if regional_name.startswith('R') else f"R{idx+1}"
                
                ach_val = row.get('Achievement', 0)
                contrib = (float(ach_val) / total_achievement * 100) if total_achievement > 0 else 0
                contributions.append((short_name, contrib))
            
            contributions.sort(key=lambda x: x[1], reverse=True)
            contribution_text = "Contribution: " + " | ".join([f"{name} {value:.0f}%" for name, value in contributions])
            col_map, col_speedometer = st.columns([4.5, 1])
            with col_map:
                st.markdown("<div class='section-title'>🗺️ MAP ACH | GROWTH YTD</div>", unsafe_allow_html=True)
                map_obj = create_map_with_fixed_pins(merged_gdf, total_achievement)
                st_folium(map_obj, width=1050, height=300, key="main_map")
                st.markdown("""
                                        <style>
                                        .block-container div[data-testid="stVerticalBlock"] {
                                            gap: 0.2rem !important;
                                        }
                                        </style>
                                        """, unsafe_allow_html=True)
            with col_speedometer:
                gauge_ach = create_echarts_gauge(avg_achievement, "Achievement", "Achievement")
                st_echarts(options=gauge_ach, height="180px", key="ach_gauge")
                
                gauge_growth = create_echarts_gauge(avg_growth, "Growth", "Growth")
                st_echarts(options=gauge_growth, height="180px", key="growth_gauge")
            st.markdown(f"<div class='contribution-text'>{contribution_text}</div>", unsafe_allow_html=True)
            
            st.markdown("<div class='section-title'>📋 VOLUME BY CYCLE</div>", unsafe_allow_html=True)
            
            last_cycle = 10
            for i in range(13, 0, -1):
                col = f'sales_cy{i}'
                if col in df_ach.columns and df_ach[col].astype(float).sum() > 0:
                    last_cycle = i
                    break
            
            # Tentukan apakah perlu grouping berdasarkan matgroup_desc
            # Jika memilih multiple brands (lebih dari 1 dan bukan All), tampilkan detail per brand
            if 'All' not in selected_category5 and len(selected_category5) > 1:
                if 'matgroup_desc' in df_ach.columns:
                    grouped = df_ach.groupby('matgroup_desc').agg({
                        'sales_ytd': 'sum',
                        'sales_ytd_ly': 'sum',
                        'ytd_ae': 'sum',
                        'current_cycle_ae': 'sum',
                        **{f'sales_cy{i}': 'sum' for i in range(1, 14) if f'sales_cy{i}' in df_ach.columns}
                    }).reset_index()
                    
                    tobacco_family_map = df_ach.groupby('matgroup_desc').agg({
                        'tobacco_group': 'first',
                        'family': 'first'
                    }).reset_index()
                    
                    table_df = grouped.merge(tobacco_family_map, on='matgroup_desc', how='left')
                    table_df = table_df.rename(columns={'matgroup_desc': 'Brand'})
                    
                    cols_order = ['Brand', 'tobacco_group', 'family']
                    for i in range(1, last_cycle + 1):
                        col = f'sales_cy{i}'
                        if col in table_df.columns:
                            cols_order.append(col)
                    cols_order.extend(['current_cycle_ae', 'ytd_ae', 'sales_ytd', 'sales_ytd_ly'])
                    
                    available_cols = [col for col in cols_order if col in table_df.columns]
                    table_df = table_df[available_cols]
                else:
                    brands_display = ', '.join(selected_category5)
                    summary_data = {
                        'Brand': [brands_display],
                        'tobacco_group': [selected_tobacco if selected_tobacco != 'All' else 'All Tobacco'],
                        'family': [selected_family if selected_family != 'All' else 'All Family'],
                        'sales_ytd': [df_ach['sales_ytd'].sum()],
                        'sales_ytd_ly': [df_ach['sales_ytd_ly'].sum()],
                        'ytd_ae': [df_ach['ytd_ae'].sum()],
                        'current_cycle_ae': [df_ach['current_cycle_ae'].sum()]
                    }
                    
                    for i in range(1, last_cycle + 1):
                        col = f'sales_cy{i}'
                        if col in df_ach.columns:
                            summary_data[col] = [df_ach[col].sum()]
                    
                    table_df = pd.DataFrame(summary_data)
            elif selected_tobacco != 'All' or selected_family != 'All':
                if 'matgroup_desc' in df_ach.columns:
                    grouped = df_ach.groupby('matgroup_desc').agg({
                        'sales_ytd': 'sum',
                        'sales_ytd_ly': 'sum',
                        'ytd_ae': 'sum',
                        'current_cycle_ae': 'sum',
                        **{f'sales_cy{i}': 'sum' for i in range(1, 14) if f'sales_cy{i}' in df_ach.columns}
                    }).reset_index()
                    
                    tobacco_family_map = df_ach.groupby('matgroup_desc').agg({
                        'tobacco_group': 'first',
                        'family': 'first'
                    }).reset_index()
                    
                    table_df = grouped.merge(tobacco_family_map, on='matgroup_desc', how='left')
                    table_df = table_df.rename(columns={'matgroup_desc': 'Brand'})
                    
                    cols_order = ['Brand', 'tobacco_group', 'family']
                    for i in range(1, last_cycle + 1):
                        col = f'sales_cy{i}'
                        if col in table_df.columns:
                            cols_order.append(col)
                    cols_order.extend(['current_cycle_ae', 'ytd_ae', 'sales_ytd', 'sales_ytd_ly'])
                    
                    available_cols = [col for col in cols_order if col in table_df.columns]
                    table_df = table_df[available_cols]
                else:
                    brands_display = ', '.join(selected_category5) if 'All' not in selected_category5 else 'All'
                    summary_data = {
                        'Brand': [brands_display],
                        'tobacco_group': [selected_tobacco],
                        'family': [selected_family],
                        'sales_ytd': [df_ach['sales_ytd'].sum()],
                        'sales_ytd_ly': [df_ach['sales_ytd_ly'].sum()],
                        'ytd_ae': [df_ach['ytd_ae'].sum()],
                        'current_cycle_ae': [df_ach['current_cycle_ae'].sum()]
                    }
                    
                    for i in range(1, last_cycle + 1):
                        col = f'sales_cy{i}'
                        if col in df_ach.columns:
                            summary_data[col] = [df_ach[col].sum()]
                    
                    table_df = pd.DataFrame(summary_data)
            else:
                brands_display = ', '.join(selected_category5) if 'All' not in selected_category5 else 'All'
                summary_data = {
                    'Brand': [brands_display],
                    'tobacco_group': ['All Tobacco'],
                    'family': ['All Family'],
                    'sales_ytd': [df_ach['sales_ytd'].sum()],
                    'sales_ytd_ly': [df_ach['sales_ytd_ly'].sum()],
                    'ytd_ae': [df_ach['ytd_ae'].sum()],
                    'current_cycle_ae': [df_ach['current_cycle_ae'].sum()]
                }
                
                for i in range(1, last_cycle + 1):
                    col = f'sales_cy{i}'
                    if col in df_ach.columns:
                        summary_data[col] = [df_ach[col].sum()]
                
                table_df = pd.DataFrame(summary_data)
            
            table_df['ach_ytd'] = 0.0
            mask_ach = table_df['ytd_ae'] > 0
            table_df.loc[mask_ach, 'ach_ytd'] = (table_df.loc[mask_ach, 'sales_ytd'] / table_df.loc[mask_ach, 'ytd_ae']) * 100
            
            table_df['growth_ytd'] = 0.0
            mask_growth = table_df['sales_ytd_ly'] > 0
            table_df.loc[mask_growth, 'growth_ytd'] = ((table_df.loc[mask_growth, 'sales_ytd'] - table_df.loc[mask_growth, 'sales_ytd_ly']) / table_df.loc[mask_growth, 'sales_ytd_ly']) * 100
            
            table_df['ach_ae_cy'] = 0.0
            mask_ach_ae = table_df['current_cycle_ae'] > 0
            table_df.loc[mask_ach_ae, 'ach_ae_cy'] = (table_df.loc[mask_ach_ae, f'sales_cy{last_cycle}'] / table_df.loc[mask_ach_ae, 'current_cycle_ae']) * 100
            
            display_cols = ['Brand', 'tobacco_group', 'family']
            for i in range(1, last_cycle + 1):
                col = f'sales_cy{i}'
                if col in table_df.columns:
                    display_cols.append(col)
            display_cols.extend(['ach_ae_cy', 'ach_ytd', 'growth_ytd'])
            
            available_cols = [col for col in display_cols if col in table_df.columns]
            table_df = table_df[available_cols]
            
            rename_dict = {'tobacco_group': 'Tobacco', 'family': 'Family'}
            for i in range(1, 14):
                if f'sales_cy{i}' in table_df.columns:
                    rename_dict[f'sales_cy{i}'] = f'CY.{i}'
            rename_dict.update({
                'ach_ae_cy': f'ACH AE CY{last_cycle}',
                'ach_ytd': 'ACH YTD',
                'growth_ytd': 'GROWTH YTD'
            })
            table_df = table_df.rename(columns=rename_dict)
            
            for col in table_df.columns:
                if col.startswith('CY.'):
                    table_df[col] = table_df[col].apply(lambda x: f"{x:,.2f}" if pd.notna(x) else "0.00")
            
            for col in table_df.columns:
                if 'ACH' in col or 'GROWTH' in col:
                    table_df[col] = table_df[col].apply(lambda x: f"{x:.2f}%" if pd.notna(x) else "0.00%")
            
            if len(table_df) > 1:
                temp_df = df_ach.groupby('matgroup_desc').agg({
                    'sales_ytd': 'sum',
                    'sales_ytd_ly': 'sum',
                    'ytd_ae': 'sum',
                    'current_cycle_ae': 'sum',
                    **{f'sales_cy{i}': 'sum' for i in range(1, 14) if f'sales_cy{i}' in df_ach.columns}
                }).reset_index() if (selected_tobacco != 'All' or selected_family != 'All' or ('All' not in selected_category5 and len(selected_category5) > 1)) and 'matgroup_desc' in df_ach.columns else pd.DataFrame()
                
                if len(temp_df) > 0:
                    total_row = {'Brand': 'TOTAL', 'Tobacco': '', 'Family': ''}
                    
                    for i in range(1, last_cycle + 1):
                        cy_col = f'CY.{i}'
                        if cy_col in table_df.columns:
                            total_val = temp_df[f'sales_cy{i}'].sum()
                            total_row[cy_col] = f"{total_val:,.2f}"
                    
                    total_sales_ytd = temp_df['sales_ytd'].sum()
                    total_sales_ytd_ly = temp_df['sales_ytd_ly'].sum()
                    total_ytd_ae = temp_df['ytd_ae'].sum()
                    total_current_cycle_ae = temp_df['current_cycle_ae'].sum()
                    total_last_cycle = temp_df[f'sales_cy{last_cycle}'].sum()
                    
                    total_ach_ae_cy = (total_last_cycle / total_current_cycle_ae * 100) if total_current_cycle_ae > 0 else 0
                    total_row[f'ACH AE CY{last_cycle}'] = f"{total_ach_ae_cy:.2f}%"
                    
                    total_ach_ytd = (total_sales_ytd / total_ytd_ae * 100) if total_ytd_ae > 0 else 0
                    total_row['ACH YTD'] = f"{total_ach_ytd:.2f}%"
                    
                    total_growth_ytd = ((total_sales_ytd - total_sales_ytd_ly) / total_sales_ytd_ly * 100) if total_sales_ytd_ly > 0 else 0
                    total_row['GROWTH YTD'] = f"{total_growth_ytd:.2f}%"
                    
                    table_df = pd.concat([table_df, pd.DataFrame([total_row])], ignore_index=True)
            
            table_height = min(400, 100 + (len(table_df) * 35))
            
            if len(table_df) > 0 and table_df.iloc[-1]['Brand'] == 'TOTAL':
                def highlight_total_row(row):
                    if row['Brand'] == 'TOTAL':
                        return ['background-color: #1f77b4; color: white; font-weight: bold'] * len(row)
                    return [''] * len(row)
                
                styled_df = table_df.style.apply(highlight_total_row, axis=1)
                st.dataframe(styled_df, use_container_width=True, height=table_height, hide_index=True)
            else:
                st.dataframe(table_df, use_container_width=True, height=table_height, hide_index=True)

    except Exception as e:
        st.error(f"❌ Error: {str(e)}")
        st.exception(e)
elif load_button:
    st.info("ℹ️ Klik tombol 'Load Data' untuk menampilkan dashboard")
else:
    st.info("ℹ️ Silakan pilih filter dan klik tombol 'Load Data' untuk menampilkan dashboard")