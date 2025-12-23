import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests
from requests.auth import HTTPBasicAuth
import numpy as np
from sklearn.linear_model import LinearRegression
from streamlit_echarts import st_echarts
import time

st.set_page_config(page_title="Trend Volume EVO Total", layout="wide")
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 2rem;
    }
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1.5rem;
        border-radius: 10px;
        color: white;
        text-align: center;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
    }
    .info-box {
        background: #f0f7ff;
        padding: 1rem;
        border-radius: 8px;
        border-left: 4px solid #1f77b4;
        margin: 1rem 0;
    }
    .stButton>button {
        width: 100%;
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        color: white;
        font-weight: bold;
        border: none;
        padding: 0.75rem;
        border-radius: 8px;
    }
</style>
""", unsafe_allow_html=True)

@st.cache_data(ttl=3600)
def fetch_area_list():
    """
    Fetch daftar area dari CDS ZCDS_VKBUR_CDS
    """
    url = "https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDS_VKBUR_CDS/ZCDS_VKBUR?$format=json"
    try:
        response = requests.get(
            url,
            auth=HTTPBasicAuth('wim-rfc', 'Initial@999@'),
            timeout=30
        )
        response.raise_for_status()
        data = response.json()
        
        if 'd' in data and 'results' in data['d']:
            results = data['d']['results']
            df = pd.DataFrame(results)
            return df
        return pd.DataFrame()
    except Exception as e:
        st.error(f"Error fetching area list: {str(e)}")
        return pd.DataFrame()

@st.cache_data(ttl=3600)
def fetch_rayon_zona_list():
    """
    Fetch daftar rayon dan zona dari CDS ZCDSV_ZTA_T171
    """
    url = "https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDSV_ZTA_T171_CDS/ZCDSV_ZTA_T171?$format=json"
    try:
        response = requests.get(
            url,
            auth=HTTPBasicAuth('wim-rfc', 'Initial@999@'),
            timeout=30
        )
        response.raise_for_status()
        data = response.json()
        
        if 'd' in data and 'results' in data['d']:
            results = data['d']['results']
            df = pd.DataFrame(results)
            return df
        return pd.DataFrame()
    except Exception as e:
        st.error(f"Error fetching rayon/zona list: {str(e)}")
        return pd.DataFrame()

@st.cache_data(ttl=3600)
def fetch_sap_data(year, target_unit, level='NASIONAL', **kwargs):
    base_urls = {
        'NASIONAL': f"https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDS_SD_TREND_LINE_NAS_CDS/ZCDS_SD_TREND_LINE_NAS(p_year='{year}',p_unit='{target_unit}')/Set?$format=json",
        'REGIONAL': f"https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDS_SD_TREND_LINE_REG_CDS/ZCDS_SD_TREND_LINE_REG(p_year='{year}',p_unit='{target_unit}')/Set?$format=json",
        'AREA': f"https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDS_SD_TREND_LINE_AREA_CDS/ZCDS_SD_TREND_LINE_AREA(p_year='{year}',p_unit='{target_unit}',p_vkbur='{kwargs.get('p_vkbur', '3420')}')/Set?$format=json",
        'RAYON': f"https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDS_SD_TREND_LINE_RAYON_CDS/ZCDS_SD_TREND_LINE_RAYON(p_year='{year}',p_unit='{target_unit}',p_vkgrp='{kwargs.get('p_vkgrp', '128')}')/Set?$format=json",
        'ZONA': f"https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDS_SD_TREND_LINE_ZONA_CDS/ZCDS_SD_TREND_LINE_ZONA(p_year='{year}',p_unit='{target_unit}',p_bzirk='{kwargs.get('p_bzirk', '320040')}')/Set?$format=json"
    }
    
    url = base_urls.get(level)
    if not url:
        st.error(f"Level {level} tidak dikenali")
        return pd.DataFrame()
    
    try:
        response = requests.get(
            url,
            auth=HTTPBasicAuth('wim-rfc', 'Initial@999@'),
            timeout=30
        )
        response.raise_for_status()
        data = response.json()
        
        if 'd' in data and 'results' in data['d']:
            results = data['d']['results']
            df = pd.DataFrame(results)
            
            # Convert numeric columns
            numeric_columns = ['week', 'volume', 'pred', 'target']
            for col in numeric_columns:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
            
            # Convert cycle_year to string
            if 'cycle_year' in df.columns:
                df['cycle_year'] = df['cycle_year'].astype(str)
            
            return df
        return pd.DataFrame()
    except Exception as e:
        st.error(f"Error fetching data: {str(e)}")
        return pd.DataFrame()

def create_speedometer(value, title, metric_type="Achievement"):
    """Create ECharts gauge chart matching the reference design from document 4"""
    if metric_type == "Achievement":
        # Achievement: range 0-150
        axis_line_colors = [
            [0.6, '#FF0000'],      # 0-90: Merah
            [0.633, '#FF4500'],    # 90-95: Orange Merah  
            [0.667, '#FFA500'],    # 95-100: Orange
            [0.733, '#00FF00'],    # 100-110: Hijau Terang
            [1, '#00AA00']         # >110: Hijau Tua
        ]
        range_max = 150
        range_min = 0
    else:  # Growth
        # Growth: range -30 to 60
        axis_line_colors = [
            [0.333, '#FF0000'],    # -30 to -3: Merah
            [0.444, '#FF4500'],    # -3 to 6: Orange Merah
            [0.667, '#FFA500'],    # 6 to 15: Orange
            [0.778, '#FFD700'],    # 15 to 33: Kuning Emas
            [1, '#00AA00']         # >33: Hijau
        ]
        range_max = 60
        range_min = -30
    
    animation_key = int(time.time() * 1000)
    
    option = {
        "title": {
            "text": title,
            "left": "center",
            "top": "5%",
            "textStyle": {
                "fontSize": 14,
                "fontWeight": "bold",
                "color": "#1f77b4"
            }
        },
        "animation": True,
        "animationDuration": 2000,
        "animationEasing": "elasticOut",
        "animationDelay": 0,
        "series": [{
            "type": "gauge",
            "startAngle": 180,
            "endAngle": 0,
            "center": ["50%", "75%"],
            "radius": "90%",
            "min": range_min,
            "max": range_max,
            "splitNumber": 10,
            "axisLine": {
                "lineStyle": {
                    "width": 20,
                    "color": axis_line_colors
                }
            },
            "pointer": {
                "icon": "path://M12.8,0.7l12,40.1H0.7L12.8,0.7z",
                "length": "70%",
                "width": 8,
                "offsetCenter": [0, "-40%"],
                "itemStyle": {
                    "color": "#000000"
                }
            },
            "axisTick": {
                "length": 8,
                "lineStyle": {
                    "color": "auto",
                    "width": 2
                }
            },
            "splitLine": {
                "length": 12,
                "lineStyle": {
                    "color": "auto",
                    "width": 3
                }
            },
            "axisLabel": {
                "color": "#000000",
                "fontSize": 9,
                "distance": -35,
                "rotate": "tangential"
            },
            "title": {
                "show": False
            },
            "detail": {
                "fontSize": 17,
                "fontWeight": "bold",
                "offsetCenter": [0, "-5%"],
                "valueAnimation": True,
                "formatter": "{value}%",
                "color": "#000000"
            },
            "data": [{
                "value": round(value, 1) if value is not None else 0,
                "name": ""
            }]
        }],
        "animationKey": animation_key
    }
    
    return option

# Initialize session state
if 'load_data' not in st.session_state:
    st.session_state.load_data = False
if 'brand_options' not in st.session_state:
    st.session_state.brand_options = []
if 'df_data' not in st.session_state:
    st.session_state.df_data = None
if 'selected_level' not in st.session_state:
    st.session_state.selected_level = 'NASIONAL'
if 'level_params' not in st.session_state:
    st.session_state.level_params = {}
if 'rayon_zona_df' not in st.session_state:
    st.session_state.rayon_zona_df = None
if 'area_df' not in st.session_state:
    st.session_state.area_df = None
if 'regional_options' not in st.session_state:
    st.session_state.regional_options = []
if 'selected_regional_filter' not in st.session_state:
    st.session_state.selected_regional_filter = []

# Main UI
st.markdown('<div class="main-header">📊 TREND MOVING AVERAGE</div>', unsafe_allow_html=True)

with st.sidebar:
    st.header("⚙️ Filter")
    st.markdown("---")
    
    # Level Hierarchy Selection
    st.subheader("📊 Level")
    level = st.selectbox(
        "Pilih Level Organisasi",
        options=["NASIONAL", "REGIONAL", "AREA", "RAYON", "ZONA"],
        index=0,
        key="level_filter"
    )
    
    # Load area list if needed
    if level == "AREA" and st.session_state.area_df is None:
        with st.spinner("Loading area list..."):
            st.session_state.area_df = fetch_area_list()
    
    # Load rayon/zona list if needed
    if level in ["RAYON", "ZONA"] and st.session_state.rayon_zona_df is None:
        with st.spinner("Loading rayon/zona list..."):
            st.session_state.rayon_zona_df = fetch_rayon_zona_list()
    
    # Dynamic parameters based on level
    level_params = {}
    
    if level == "REGIONAL":
        # Regional filter - tampilkan dropdown setelah data dimuat
        if st.session_state.regional_options and st.session_state.selected_level == "REGIONAL":
            selected_regional_list = st.multiselect(
                "Pilih Regional",
                options=st.session_state.regional_options,
                default=st.session_state.regional_options,
                key="regional_select",
                help="Pilih satu atau lebih regional untuk filter data"
            )
            # Store in session state for later use
            if 'selected_regional_filter' not in st.session_state:
                st.session_state.selected_regional_filter = selected_regional_list
            else:
                st.session_state.selected_regional_filter = selected_regional_list
    elif level == "AREA":
        df_area = st.session_state.area_df
        if df_area is not None and not df_area.empty:
            # Get unique area
            area_list = df_area[['sales_office', 'sales_office_desc']].drop_duplicates().sort_values('sales_office_desc')
            area_options = {f"{row['sales_office_desc']} ({row['sales_office']})": row['sales_office'] 
                           for _, row in area_list.iterrows()}
            
            selected_area_display = st.selectbox(
                "Pilih Area",
                options=list(area_options.keys()),
                key="area_select"
            )
            selected_area = area_options[selected_area_display]
            level_params['p_vkbur'] = selected_area
        else:
            st.warning("⚠️ Gagal memuat daftar area")
            vkbur = st.text_input("Sales Office (VKBUR)", value="3420", key="vkbur_input")
            level_params['p_vkbur'] = vkbur
    elif level == "RAYON":
        df_rayon_zona = st.session_state.rayon_zona_df
        if df_rayon_zona is not None and not df_rayon_zona.empty:
            # Get unique rayon
            rayon_list = df_rayon_zona[['rayon', 'rayon_desc']].drop_duplicates().sort_values('rayon_desc')
            rayon_options = {f"{row['rayon_desc']} ({row['rayon']})": row['rayon'] 
                           for _, row in rayon_list.iterrows()}
            
            selected_rayon_display = st.selectbox(
                "Pilih Rayon",
                options=list(rayon_options.keys()),
                key="rayon_select"
            )
            selected_rayon = rayon_options[selected_rayon_display]
            level_params['p_vkgrp'] = selected_rayon
        else:
            st.warning("⚠️ Gagal memuat daftar rayon")
            vkgrp = st.text_input("Sales Group (VKGRP)", value="128", key="vkgrp_input")
            level_params['p_vkgrp'] = vkgrp
    elif level == "ZONA":
        df_rayon_zona = st.session_state.rayon_zona_df
        if df_rayon_zona is not None and not df_rayon_zona.empty:
            # Get unique zona
            zona_list = df_rayon_zona[['zona', 'zona_desc']].drop_duplicates().sort_values('zona_desc')
            zona_options = {f"{row['zona_desc']} ({row['zona']})": row['zona'] 
                          for _, row in zona_list.iterrows()}
            
            selected_zona_display = st.selectbox(
                "Pilih Zona",
                options=list(zona_options.keys()),
                key="zona_select"
            )
            selected_zona = zona_options[selected_zona_display]
            level_params['p_bzirk'] = selected_zona
        else:
            st.warning("⚠️ Gagal memuat daftar zona")
            bzirk = st.text_input("Sales District (BZIRK)", value="320040", key="bzirk_input")
            level_params['p_bzirk'] = bzirk
    
    st.markdown("---")
    
    current_year = pd.Timestamp.now().year
    year_input = st.selectbox(
        "📅 Tahun", 
        options=list(range(current_year, current_year - 10, -1)),
        index=0
    )
    
    target_unit = st.selectbox(
        "📦 Target Unit",
        options=["BOX", "STICK", "KG"],
        index=0
    )
    
    st.markdown("---")
    
    if st.button("🔄 Load Data"):
        # Reset regional options when changing level
        if level != "REGIONAL":
            st.session_state.regional_options = []
            st.session_state.selected_regional_filter = []
        
        st.session_state.load_data = True
        st.session_state.df_data = None
        st.session_state.brand_options = []
        st.session_state.selected_level = level
        st.session_state.level_params = level_params

# Load data first
if st.session_state.load_data and st.session_state.df_data is None:
    with st.spinner("🔄 Mengambil data dari SAP..."):
        df = fetch_sap_data(
            str(year_input), 
            target_unit, 
            st.session_state.selected_level,
            **st.session_state.level_params
        )
        if not df.empty:
            st.session_state.df_data = df
            # Extract brand options
            if 'brand_categ' in df.columns:
                brand_options = sorted(df['brand_categ'].dropna().unique().tolist())
                st.session_state.brand_options = brand_options
            # Extract regional options if level is REGIONAL
            if st.session_state.selected_level == "REGIONAL" and 'regional' in df.columns:
                regional_options = sorted(df['regional'].dropna().unique().tolist())
                st.session_state.regional_options = regional_options
                st.session_state.selected_regional_filter = regional_options  # Default: all selected
            st.success(f"✅ Data berhasil dimuat: {len(df)} records | Level: {st.session_state.selected_level}")
            # Force rerun to show regional filter
            if st.session_state.selected_level == "REGIONAL":
                st.rerun()
        else:
            st.warning("⚠️ Tidak ada data yang ditemukan.")

# Show brand filter only after data is loaded
with st.sidebar:
    st.markdown("---")
    
    # Brand filter
    if st.session_state.brand_options:
        selected_brands = st.multiselect(
            "🏷️ Brand Category",
            options=st.session_state.brand_options,
            default=st.session_state.brand_options,
            help="Pilih satu atau lebih brand. Kosongkan untuk semua brand."
        )
    else:
        st.info("Load data terlebih dahulu untuk melihat filter brand")
        selected_brands = []

# Process and display data
if st.session_state.df_data is not None:
    df = st.session_state.df_data.copy()
    
    # Filter berdasarkan regional yang dipilih (jika level REGIONAL)
    if st.session_state.selected_level == "REGIONAL" and st.session_state.selected_regional_filter:
        if 'regional' in df.columns:
            df = df[df['regional'].isin(st.session_state.selected_regional_filter)].copy()
    
    # Filter berdasarkan brand yang dipilih
    if selected_brands and len(selected_brands) > 0:
        df_filtered = df[df['brand_categ'].isin(selected_brands)].copy()
        st.info(f"📊 Brand filter aktif: {', '.join(selected_brands)} ({len(df_filtered)} records)")
    else:
        df_filtered = df.copy()
    
    if df_filtered.empty:
        st.warning("⚠️ Tidak ada data setelah filtering brand.")
    else:
        # Summary data terlebih dahulu berdasarkan dimensi yang relevan
        # Sesuai requirement: cycle_year, cycle, week, material_group, matgroup_desc, brand_categ, tobacco_group, family
        group_cols = ['cycle_year', 'week']
        
        # Tambahkan kolom optional jika ada
        optional_cols = ['cycle', 'material_group', 'matgroup_desc', 'brand_categ', 'tobacco_group', 'family']
        for col in optional_cols:
            if col in df_filtered.columns and col not in group_cols:
                group_cols.append(col)
        
        # Summary: SUM volume, target, pred per group
        agg_dict = {}
        if 'volume' in df_filtered.columns:
            agg_dict['volume'] = 'sum'
        if 'target' in df_filtered.columns:
            agg_dict['target'] = 'sum'
        if 'pred' in df_filtered.columns:
            agg_dict['pred'] = 'sum'
        
        df_summary = df_filtered.groupby(group_cols, as_index=False).agg(agg_dict)
        
        # Setelah summary, group lagi per cycle_year dan week untuk chart
        agg_dict_grouped = {'volume': 'sum'}
        if 'target' in df_summary.columns:
            agg_dict_grouped['target'] = 'sum'
        if 'pred' in df_summary.columns:
            agg_dict_grouped['pred'] = 'sum'
        
        df_grouped = df_summary.groupby(['cycle_year', 'week'], as_index=False).agg(agg_dict_grouped)
        df_grouped['cycle_year'] = df_grouped['cycle_year'].astype(str)
        
        # Get target value - SUM target untuk tahun yang dipilih
        df_current_year_all = df_grouped[df_grouped['cycle_year'] == str(year_input)]
        ytd_target_total = df_current_year_all['target'].sum() if 'target' in df_current_year_all.columns and len(df_current_year_all) > 0 else 0
        ytd_target_weekly = ytd_target_total / 52 if ytd_target_total > 0 else 0
        
        # Calculate metrics
        last_year = year_input - 1
        df_current = df_grouped[df_grouped['cycle_year'] == str(year_input)].copy()
        
        if not df_current.empty:
            # Filter out weeks with zero volume
            df_current = df_current[df_current['volume'] > 0].copy()
            df_current = df_current.sort_values('week')
            
            ytd_actual = df_current['volume'].sum()
            current_week = df_current['week'].max()
            
            # Hitung Moving Average (rata-rata bergerak 4 minggu) menggunakan Linear Regression
            # untuk membuat smooth line seperti trendline
            from sklearn.linear_model import LinearRegression
            
            if len(df_current) >= 2:
                X = df_current['week'].values.reshape(-1, 1)
                y = df_current['volume'].values
                
                model = LinearRegression()
                model.fit(X, y)
                
                # Prediksi untuk semua minggu 1-52
                all_weeks = np.arange(1, 53).reshape(-1, 1)
                all_predictions = model.predict(all_weeks)
                
                df_current['moving_avg'] = model.predict(X)
                
                # Simpan prediksi lengkap untuk grafik
                forecast_df = pd.DataFrame({
                    'week': all_weeks.flatten(),
                    'moving_avg': all_predictions
                })
            else:
                df_current['moving_avg'] = df_current['volume']
                forecast_df = pd.DataFrame()
            
            # Achievement calculation: actual vs target sampai minggu saat ini
            ytd_target_to_date = ytd_target_weekly * current_week
            ach_percentage = (ytd_actual / ytd_target_to_date * 100) if ytd_target_to_date > 0 else 0
            
            # Growth calculation
            df_last_year = df_grouped[df_grouped['cycle_year'] == str(last_year)].copy()
            
            if not df_last_year.empty:
                last_year_ytd = df_last_year[df_last_year['week'] <= current_week]['volume'].sum()
                growth_percentage = ((ytd_actual - last_year_ytd) / last_year_ytd * 100) if last_year_ytd > 0 else 0
            else:
                growth_percentage = 0
                last_year_ytd = 0
        else:
            ach_percentage = 0
            growth_percentage = 0
            ytd_actual = 0
            current_week = 0
            last_year_ytd = 0
            ytd_target_to_date = 0
            forecast_df = pd.DataFrame()
        
        col1, col2 = st.columns([2.5, 1])
        
        with col1:
            st.markdown("### 📈 Trend Volume Total")
            
            fig = go.Figure()
            
            # VOL Tahun Lalu
            df_last_year_data = df_grouped[df_grouped['cycle_year'] == str(last_year)].copy()
            
            if not df_last_year_data.empty:
                # Filter out weeks with zero volume
                df_last_year_data = df_last_year_data[df_last_year_data['volume'] > 0].copy()
                df_last_year_sorted = df_last_year_data.sort_values('week')
                fig.add_trace(go.Scatter(
                    x=df_last_year_sorted['week'],
                    y=df_last_year_sorted['volume'],
                    mode='lines',
                    name=f'VOL {last_year}',
                    line=dict(color='#FF69B4', width=2.5),
                    hovertemplate='<b>Week %{x}</b><br>Volume: %{y:.0f} ' + target_unit + '<extra></extra>'
                ))
            
            # VOL Tahun Ini
            if not df_current.empty:
                fig.add_trace(go.Scatter(
                    x=df_current['week'],
                    y=df_current['volume'],
                    mode='lines+markers',
                    name=f'VOL {year_input}',
                    line=dict(color='#00D000', width=3),
                    marker=dict(size=8, symbol='circle'),
                    hovertemplate='<b>Week %{x}</b><br>Volume: %{y:.0f} ' + target_unit + '<extra></extra>'
                ))
                
                # Trend Line (Linear Regression) - line biru putus-putus
                if 'moving_avg' in df_current.columns and not forecast_df.empty:
                    fig.add_trace(go.Scatter(
                        x=forecast_df['week'],
                        y=forecast_df['moving_avg'],
                        mode='lines',
                        name='Trend Line',
                        line=dict(color='#1E90FF', width=2.5, dash='dash'),
                        hovertemplate='<b>Week %{x}</b><br>Trend: %{y:.0f} ' + target_unit + '<extra></extra>'
                    ))
                
                # TMA (dari field pred) - garis putus-putus biru muda
                if 'pred' in df_current.columns:
                    df_pred = df_current[df_current['pred'].notna()].copy()
                    if not df_pred.empty:
                        fig.add_trace(go.Scatter(
                            x=df_pred['week'],
                            y=df_pred['pred'],
                            mode='lines',
                            name='TMA (Pred)',
                            line=dict(color='#87CEEB', width=2, dash='dot'),
                            marker=dict(size=6, symbol='diamond'),
                            hovertemplate='<b>Week %{x}</b><br>TMA: %{y:.0f} ' + target_unit + '<extra></extra>'
                        ))
            
            # AE Target (from target field) - garis horizontal merah putus-putus
            if ytd_target_weekly > 0:
                fig.add_trace(go.Scatter(
                    x=list(range(1, 53)),
                    y=[ytd_target_weekly] * 52,
                    mode='lines',
                    name=f'AE {year_input} (Target)',
                    line=dict(color='#FF0000', width=2, dash='dot'),
                    hovertemplate='<b>Week %{x}</b><br>Target: %{y:.0f} ' + target_unit + '<extra></extra>'
                ))
            
            fig.update_layout(
                xaxis_title="Week",
                yaxis_title=f"Volume ({target_unit})",
                hovermode='x unified',
                height=500,
                legend=dict(
                    orientation="h",
                    yanchor="top",
                    y=-0.15,
                    xanchor="center",
                    x=0.5,
                    font=dict(size=12),
                    bgcolor="rgba(255,255,255,0.9)",
                    bordercolor="#cccccc",
                    borderwidth=1
                ),
                plot_bgcolor='#f8f9fa',
                paper_bgcolor='white',
                xaxis=dict(
                    gridcolor='#e0e0e0',
                    range=[0, 53],
                    dtick=1,
                    showgrid=True,
                    tickangle=0,
                    tickfont=dict(size=10)
                ),
                yaxis=dict(
                    gridcolor='#e0e0e0',
                    showgrid=True
                ),
                font=dict(family="Arial, sans-serif", size=12),
                margin=dict(l=60, r=40, t=40, b=120)
            )
            
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            st.markdown("### 🎯 ACH/GROWTH")
            gauge_ach = create_speedometer(ach_percentage, "Achievement", "Achievement")
            st_echarts(options=gauge_ach, height="180px", key="ach_gauge")
            
            gauge_growth = create_speedometer(growth_percentage, "Growth", "Growth")
            st_echarts(options=gauge_growth, height="180px", key="growth_gauge")
        
else:
    st.info("👈 Silakan klik tombol **'Load Data'** di sidebar untuk memulai.")
    st.markdown("""
    ### 📋 Petunjuk Penggunaan:
    
    1. **Pilih Level Organisasi** (Nasional/Regional/Area/Rayon/Zona)
    2. **Pilih Parameter** sesuai level yang dipilih:
       - **Regional**: Setelah load data, pilih Regional 1-6 dari dropdown filter
       - **Area**: Pilih dari dropdown Area yang tersedia (dari CDS ZCDS_VKBUR_CDS)
       - **Rayon**: Pilih dari dropdown Rayon yang tersedia
       - **Zona**: Pilih dari dropdown Zona yang tersedia
    3. **Pilih Tahun** dan **Unit** di sidebar
    4. **Klik 'Load Data'** untuk mengambil data dari SAP
    5. **Pilih Regional** (hanya untuk level Regional) untuk filter data spesifik
    6. **Pilih Brand** untuk filter data spesifik (opsional)
    7. **Lihat Grafik** trendline dengan:
       - VOL tahun lalu (pink)
       - VOL tahun berjalan (hijau)
       - Trend Line - Smooth trendline menggunakan Linear Regression (biru putus-putus)
       - TMA - Trend Moving Average dari field pred (biru muda putus-putus)
       - AE Target - dari field target (merah putus-putus)
    8. **Monitor Achievement** dan Growth melalui speedometer
    
    """)