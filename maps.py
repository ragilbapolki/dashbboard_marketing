import streamlit as st
import geopandas as gpd
import pandas as pd
import folium
from streamlit_folium import st_folium
from pathlib import Path
import random

# Konfigurasi halaman
st.set_page_config(
    page_title="Dashboard Maps Indonesia",
    page_icon="🗺️",
    layout="wide"
)

# CSS Custom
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
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #1f77b4;
    }
    </style>
""", unsafe_allow_html=True)

# Header
st.markdown('<div class="main-header">🗺️ Dashboard Mapping Indonesia</div>', unsafe_allow_html=True)

# Generate Data Dummy
@st.cache_data
def generate_dummy_data():
    """Generate dummy data berdasarkan kode area"""
    area_codes = [
        3001, 3002, 3003, 3004, 3005, 3006, 3200, 3210, 3220, 3230,
        3240, 3241, 3260, 3270, 3280, 3300, 3301, 3310, 3320, 3330,
        3340, 3341, 3350, 3360, 3370, 3400, 3410, 3420, 3421
    ]
    
    data = []
    for code in area_codes:
        # Generate random achievement antara 0-120%
        achievement = round(random.uniform(0, 120), 2)
        
        data.append({
            'KodeArea': code,
            'Achievement': achievement,
            'Target': 100,
            'Realisasi': round(achievement, 2),
            'Gap': round(achievement - 100, 2)
        })
    
    df = pd.DataFrame(data)
    return df

# Fungsi untuk membaca shapefile dari folder
@st.cache_data
def load_shapefile_from_folder(shapefile_path):
    """Load shapefile dari folder"""
    try:
        gdf = gpd.read_file(shapefile_path)
        
        # Set CRS jika tidak ada
        if gdf.crs is None:
            st.warning("⚠️ Shapefile tidak memiliki CRS. Menggunakan WGS84 (EPSG:4326)")
            gdf.set_crs("EPSG:4326", inplace=True)
        
        # Convert ke WGS84 untuk folium
        if gdf.crs.to_string() != "EPSG:4326":
            gdf = gdf.to_crs("EPSG:4326")
        
        return gdf
    except Exception as e:
        st.error(f"Error loading shapefile: {str(e)}")
        return None

# Fungsi untuk join data
def join_data(gdf, df, id_field_shp, id_field_csv):
    """Join shapefile dengan data CSV"""
    # Pastikan tipe data sama
    gdf[id_field_shp] = gdf[id_field_shp].astype(str)
    df[id_field_csv] = df[id_field_csv].astype(str)
    
    merged = gdf.merge(df, left_on=id_field_shp, right_on=id_field_csv, how='left')
    return merged

# Fungsi untuk menentukan warna berdasarkan persentase
def get_color(value):
    """Gradient color dari merah (0%) ke hijau (100%)"""
    if pd.isna(value):
        return '#CCCCCC'  # Abu-abu untuk NULL
    elif value < 25:
        return '#FF0000'  # Merah
    elif value < 50:
        return '#FF6B00'  # Orange Gelap
    elif value < 75:
        return '#FFA500'  # Orange
    elif value < 90:
        return '#FFD700'  # Kuning
    elif value < 100:
        return '#90EE90'  # Hijau Muda
    else:
        return '#00FF00'  # Hijau

# Fungsi untuk membuat peta
def create_map(gdf, value_column, name_column='AreaWismlk'):
    """Create map without caching to avoid pickle errors"""
    # Hitung center dari geometri
    center_lat = gdf.geometry.centroid.y.mean()
    center_lon = gdf.geometry.centroid.x.mean()
    
    # Buat peta
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=5,
        tiles='CartoDB positron'
    )
    
    # Style function
    def style_function(feature):
        value = feature['properties'].get(value_column)
        return {
            'fillColor': get_color(value),
            'color': '#000000',
            'weight': 1,
            'fillOpacity': 0.7
        }
    
    # Convert GeoDataFrame to GeoJSON
    geojson_data = gdf.__geo_interface__
    
    # Tentukan fields untuk tooltip berdasarkan kolom yang tersedia
    tooltip_fields = ['KodeArea', name_column, 'Achievement', 'Realisasi', 'Gap']
    tooltip_aliases = ['Kode Area:', 'Nama Area:', 'Achievement (%):', 'Realisasi:', 'Gap:']
    
    # Filter hanya field yang ada
    available_fields = []
    available_aliases = []
    for field, alias in zip(tooltip_fields, tooltip_aliases):
        if field in gdf.columns:
            available_fields.append(field)
            available_aliases.append(alias)
    
    # Tambahkan GeoJson layer
    folium.GeoJson(
        geojson_data,
        style_function=style_function,
        tooltip=folium.GeoJsonTooltip(
            fields=available_fields,
            aliases=available_aliases,
            sticky=True
        )
    ).add_to(m)
    
    # Tambahkan legend
    legend_html = '''
    <div style="position: fixed; 
                bottom: 50px; right: 50px; width: 200px; height: 220px; 
                background-color: white; z-index:9999; font-size:14px;
                border:2px solid grey; border-radius: 5px; padding: 10px">
    <p style="margin:0; font-weight:bold; margin-bottom:5px;">Achievement Legend</p>
    <p style="margin:0;"><i style="background:#FF0000; width:25px; height:12px; display:inline-block;"></i> 0% - 25%</p>
    <p style="margin:0;"><i style="background:#FF6B00; width:25px; height:12px; display:inline-block;"></i> 25% - 50%</p>
    <p style="margin:0;"><i style="background:#FFA500; width:25px; height:12px; display:inline-block;"></i> 50% - 75%</p>
    <p style="margin:0;"><i style="background:#FFD700; width:25px; height:12px; display:inline-block;"></i> 75% - 90%</p>
    <p style="margin:0;"><i style="background:#90EE90; width:25px; height:12px; display:inline-block;"></i> 90% - 100%</p>
    <p style="margin:0;"><i style="background:#00FF00; width:25px; height:12px; display:inline-block;"></i> > 100%</p>
    <p style="margin:0;"><i style="background:#CCCCCC; width:25px; height:12px; display:inline-block;"></i> No Data</p>
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))
    
    return m

# Sidebar untuk konfigurasi
with st.sidebar:
    st.header("⚙️ Konfigurasi")
    
    # Path shapefile
    st.subheader("📁 Shapefile Path")
    shapefile_path = st.text_input(
        "Path ke file .shp:",
        value="data.shp",
        help="Masukkan path relatif atau absolut ke file .shp"
    )
    
    st.divider()
    
    # Opsi data
    st.subheader("📊 Data Options")
    use_custom_data = st.checkbox("Upload CSV Custom", value=False)
    
    if use_custom_data:
        csv_file = st.file_uploader("Upload CSV file", type=['csv'])
    else:
        st.info("Menggunakan data dummy otomatis")
    
    st.divider()
    
    # Konfigurasi field
    st.subheader("🔗 Field Mapping")
    id_field_shp = st.text_input("ID Field di Shapefile:", value="KodeArea")
    name_field_shp = st.text_input("Nama Field di Shapefile:", value="AreaWismlk")
    
    st.divider()
    
    # Button generate data
    if st.button("🔄 Generate Ulang Data Dummy", help="Generate data dummy dengan nilai random baru"):
        st.cache_data.clear()
        st.rerun()

# Main content
st.subheader("📊 Data Achievement")

# Load atau generate data
if use_custom_data and 'csv_file' in locals() and csv_file is not None:
    df_data = pd.read_csv(csv_file)
    st.success("✅ CSV custom loaded!")
else:
    df_data = generate_dummy_data()
    st.info("ℹ️ Menggunakan data dummy otomatis")

# Tampilkan data
col1, col2 = st.columns([2, 1])

with col1:
    st.dataframe(
        df_data.style.background_gradient(subset=['Achievement'], cmap='RdYlGn', vmin=0, vmax=120),
        use_container_width=True,
        height=400
    )

with col2:
    st.subheader("📈 Statistik")
    
    avg_achievement = df_data['Achievement'].mean()
    max_achievement = df_data['Achievement'].max()
    min_achievement = df_data['Achievement'].min()
    above_100 = len(df_data[df_data['Achievement'] >= 100])
    
    st.metric("Average Achievement", f"{avg_achievement:.2f}%")
    st.metric("Highest Achievement", f"{max_achievement:.2f}%")
    st.metric("Lowest Achievement", f"{min_achievement:.2f}%")
    st.metric("Area ≥ 100%", f"{above_100} / {len(df_data)}")

# Load shapefile
st.divider()
st.subheader("🗺️ Map Visualization")

# Check if shapefile exists
if Path(shapefile_path).exists():
    gdf = load_shapefile_from_folder(shapefile_path)
    
    if gdf is not None:
        st.success(f"✅ Shapefile loaded! {len(gdf)} features found")
        
        # Tampilkan kolom shapefile
        with st.expander("🔍 Shapefile Info"):
            st.write(f"**Columns:** {', '.join(gdf.columns.tolist())}")
            st.dataframe(gdf.drop(columns=['geometry']).head(), use_container_width=True)
        
        # Join data
        try:
            merged_gdf = join_data(gdf, df_data, id_field_shp, 'KodeArea')
            
            # Check hasil join
            merged_count = merged_gdf['Achievement'].notna().sum()
            st.info(f"✅ Data joined: {merged_count} / {len(merged_gdf)} area memiliki data")
            
            # Buat peta - FIXED: Tambahkan returned_objects=[] untuk mencegah reload
            map_obj = create_map(merged_gdf, 'Achievement', name_field_shp)
            st_folium(
                map_obj, 
                width=1400, 
                height=600, 
                returned_objects=[],  # PENTING: Mencegah reload saat interaksi map
                key="achievement_map"
            )
            
            # Detail area
            st.divider()
            st.subheader("📋 Detail per Area")
            
            # Filter options
            filter_col1, filter_col2 = st.columns(2)
            
            with filter_col1:
                achievement_filter = st.selectbox(
                    "Filter by Achievement:",
                    ["Semua", "< 50%", "50% - 75%", "75% - 100%", "> 100%"]
                )
            
            with filter_col2:
                sort_by = st.selectbox(
                    "Sort by:",
                    ["Achievement (Tertinggi)", "Achievement (Terendah)", "Kode Area"]
                )
            
            # Apply filter
            filtered_df = merged_gdf.drop(columns=['geometry']).copy()
            
            if achievement_filter == "< 50%":
                filtered_df = filtered_df[filtered_df['Achievement'] < 50]
            elif achievement_filter == "50% - 75%":
                filtered_df = filtered_df[(filtered_df['Achievement'] >= 50) & (filtered_df['Achievement'] < 75)]
            elif achievement_filter == "75% - 100%":
                filtered_df = filtered_df[(filtered_df['Achievement'] >= 75) & (filtered_df['Achievement'] < 100)]
            elif achievement_filter == "> 100%":
                filtered_df = filtered_df[filtered_df['Achievement'] >= 100]
            
            # Apply sort
            if sort_by == "Achievement (Tertinggi)":
                filtered_df = filtered_df.sort_values('Achievement', ascending=False)
            elif sort_by == "Achievement (Terendah)":
                filtered_df = filtered_df.sort_values('Achievement', ascending=True)
            else:
                filtered_df = filtered_df.sort_values('KodeArea')
            
            # Tentukan kolom untuk ditampilkan berdasarkan ketersediaan
            display_columns = ['KodeArea']
            if name_field_shp in filtered_df.columns:
                display_columns.append(name_field_shp)
            display_columns.extend(['Achievement', 'Target', 'Realisasi', 'Gap'])
            
            # Filter hanya kolom yang ada
            display_columns = [col for col in display_columns if col in filtered_df.columns]
            
            # Display
            st.dataframe(
                filtered_df[display_columns].style.background_gradient(
                    subset=['Achievement'], 
                    cmap='RdYlGn', 
                    vmin=0, 
                    vmax=120
                ),
                use_container_width=True,
                height=400
            )
            
            # Download button
            csv_download = filtered_df[display_columns].to_csv(index=False)
            st.download_button(
                label="📥 Download Data (CSV)",
                data=csv_download,
                file_name="achievement_data.csv",
                mime="text/csv"
            )
            
        except Exception as e:
            st.error(f"❌ Error saat join data: {str(e)}")
            st.info(f"Pastikan kolom '{id_field_shp}' ada di shapefile Anda")
            
else:
    st.error(f"❌ Shapefile tidak ditemukan di: {shapefile_path}")
    st.info("""
    ### 📝 Cara Setup:
    
    1. Letakkan file shapefile (.shp, .shx, .dbf, .prj) di folder yang sama dengan script ini
    2. Atau masukkan path lengkap ke shapefile di sidebar
    3. Pastikan shapefile memiliki kolom 'KodeArea' yang sesuai dengan data
    
    ### 📋 Struktur File:
    ```
    project/
    ├── maps.py (script ini)
    ├── data.shp
    ├── data.shx
    ├── data.dbf
    └── data.prj
    ```
    """)

# Footer
st.divider()
st.markdown("""
<div style="text-align: center; color: #666; padding: 20px;">
    <p>🗺️ Dashboard Maps Indonesia | Data Achievement Monitoring</p>
</div>
""", unsafe_allow_html=True)