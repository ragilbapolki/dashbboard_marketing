import streamlit as st
import geopandas as gpd
import pandas as pd
import folium
from streamlit_folium import st_folium
from pathlib import Path
import shutil
import tempfile
import os

# ===========================
# Konfigurasi halaman
# ===========================
st.set_page_config(page_title="Dashboard Maps Indonesia",
                   page_icon="🗺️",
                   layout="wide")

st.markdown("<h1 style='text-align:center'>🗺️ Dashboard Mapping Indonesia</h1>", unsafe_allow_html=True)

# ===========================
# Session state init
# ===========================
if 'merged_gdf' not in st.session_state:
    st.session_state['merged_gdf'] = None
if 'value_field' not in st.session_state:
    st.session_state['value_field'] = None

# ===========================
# Sidebar - Upload + Konfigurasi
# ===========================
with st.sidebar:
    st.header("📁 Upload Files")
    st.subheader("1. Upload Shapefile (harus .shp, .shx, .dbf; .prj optional)")
    shp_file = st.file_uploader("Upload .shp file", type=['shp'])
    shx_file = st.file_uploader("Upload .shx file", type=['shx'])
    dbf_file = st.file_uploader("Upload .dbf file", type=['dbf'])
    prj_file = st.file_uploader("Upload .prj file (optional)", type=['prj'])
    cpg_file = st.file_uploader("Upload .cpg file (optional)", type=['cpg'])

    st.subheader("2. Upload CSV (optional, untuk join)")
    csv_file = st.file_uploader("Upload CSV file", type=['csv'])

    st.divider()
    st.header("⚙️ Konfigurasi")
    data_type = st.radio("Tipe Data:", ["Achievement", "Growth"])
    map_type = st.radio("Peta:", ["Area", "Regional", "Rayon"])

# ===========================
# Utility: save uploaded shapefile parts to temp folder with same base name
# ===========================
@st.cache_data
def save_shapefile_to_temp(shp, shx, dbf, prj=None, cpg=None):
    """
    Save uploaded shapefile parts to a temporary directory ensuring identical base filename.
    Returns path to the .shp file.
    """
    temp_dir = Path(tempfile.mkdtemp(prefix="st_shp_"))
    base = "uploaded_shape"  # enforced same base name
    shp_path = temp_dir / f"{base}.shp"
    shx_path = temp_dir / f"{base}.shx"
    dbf_path = temp_dir / f"{base}.dbf"

    # Write required files
    with open(shp_path, "wb") as f:
        f.write(shp.getbuffer())
    with open(shx_path, "wb") as f:
        f.write(shx.getbuffer())
    with open(dbf_path, "wb") as f:
        f.write(dbf.getbuffer())

    # Optional files
    if prj:
        with open(temp_dir / f"{base}.prj", "wb") as f:
            f.write(prj.getbuffer())
    if cpg:
        with open(temp_dir / f"{base}.cpg", "wb") as f:
            f.write(cpg.getbuffer())

    return shp_path, temp_dir

# ===========================
# Load shapefile (with validation)
# ===========================
@st.cache_data
def load_shapefile_from_path(shp_path_str):
    gdf = gpd.read_file(shp_path_str)

    # Ensure geometry exists and is valid
    if 'geometry' not in gdf.columns:
        raise ValueError(f"Shapefile tidak mengandung kolom 'geometry'. Kolom tersedia: {list(gdf.columns)}")

    # Handle cases where geometry is empty or all NA
    if gdf.geometry.isna().all():
        raise ValueError("Shapefile memiliki kolom geometry tetapi semua nilainya NULL/NaN (mungkin ini file atribut, bukan polygon).")

    # Ensure CRS and convert to EPSG:4326
    if gdf.crs is None:
        try:
            gdf = gdf.set_crs("EPSG:4326")
        except Exception:
            # leave as-is if cannot set
            pass
    if gdf.crs is not None and gdf.crs.to_string() != "EPSG:4326":
        try:
            gdf = gdf.to_crs("EPSG:4326")
        except Exception:
            # if conversion fails, continue with original CRS
            pass

    return gdf

# ===========================
# Load CSV
# ===========================
@st.cache_data
def load_csv_file(file):
    return pd.read_csv(file)

# ===========================
# Join helper
# ===========================
def join_data(gdf, df, id_field_shp, id_field_csv):
    # Merge and keep geometry
    merged = gdf.merge(df, left_on=id_field_shp, right_on=id_field_csv, how='left', validate="m:1")
    return merged

# ===========================
# Coloring function
# ===========================
def get_color(value):
    if pd.isna(value):
        return '#CCCCCC'
    try:
        v = float(value)
    except Exception:
        return '#CCCCCC'
    if v < 91:
        return '#FF6B6B'
    elif v < 99:
        return '#FFA500'
    elif v < 102:
        return '#FFD93D'
    elif v < 110:
        return '#90EE90'
    else:
        return '#4CAF50'

# ===========================
# Create folium map
# ===========================
def create_map(_gdf, value_column=None):

    # Compute center safely (use bounds if centroid fails)
    try:
        center_lat = _gdf.geometry.centroid.y.mean()
        center_lon = _gdf.geometry.centroid.x.mean()
        if pd.isna(center_lat) or pd.isna(center_lon):
            raise Exception()
        center = [center_lat, center_lon]
    except Exception:
        bounds = _gdf.total_bounds  # minx, miny, maxx, maxy
        center = [(bounds[1] + bounds[3]) / 2, (bounds[0] + bounds[2]) / 2]

    m = folium.Map(location=center, zoom_start=5, tiles='CartoDB positron')

    # --- make style_function normal (NOT inner function) ---
    def style_function(feature):
        value = feature['properties'].get(value_column)

        if value_column and value is not None:
            try:
                v = float(value)
            except:
                v = None

            if v is None:
                color = '#CCCCCC'
            elif v < 91:
                color = '#FF6B6B'
            elif v < 99:
                color = '#FFA500'
            elif v < 102:
                color = '#FFD93D'
            elif v < 110:
                color = '#90EE90'
            else:
                color = '#4CAF50'
        else:
            color = '#CCCCCC'

        return {
            'fillColor': color,
            'color': '#000000',
            'weight': 0.6,
            'fillOpacity': 0.7
        }

    # Tooltip: limit fields
    tooltip_fields = [c for c in _gdf.columns if c != 'geometry'][:6]

    folium.GeoJson(
        data=_gdf.__geo_interface__,
        name="Layer",
        style_function=style_function,
        tooltip=folium.GeoJsonTooltip(fields=tooltip_fields)
    ).add_to(m)

    # Legend
    legend_html = '''
    <div style="position: fixed; 
                bottom: 50px; right: 50px; width: 200px; height: 160px; 
                background-color: white; z-index:9999; font-size:14px;
                border:1px solid grey; padding: 8px; border-radius:5px;">
    <b>Legend</b><br>
    <i style="background:#FF6B6B;width:18px;height:10px;display:inline-block"></i>&nbsp; < 91%<br>
    <i style="background:#FFA500;width:18px;height:10px;display:inline-block"></i>&nbsp; 91% - 98%<br>
    <i style="background:#FFD93D;width:18px;height:10px;display:inline-block"></i>&nbsp; 99% - 101%<br>
    <i style="background:#90EE90;width:18px;height:10px;display:inline-block"></i>&nbsp; 102% - 110%<br>
    <i style="background:#4CAF50;width:18px;height:10px;display:inline-block"></i>&nbsp; > 110%<br>
    <i style="background:#CCCCCC;width:18px;height:10px;display:inline-block"></i>&nbsp; No Data
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))

    return m

# ===========================
# Main Logic: jika shapefile diupload
# ===========================
if shp_file and shx_file and dbf_file:
    try:
        shp_path, tmpdir = save_shapefile_to_temp(shp_file, shx_file, dbf_file, prj=prj_file, cpg=cpg_file)
        gdf = load_shapefile_from_path(str(shp_path))

        st.success(f"✅ Shapefile loaded! {len(gdf)} features")
        st.write("Columns:", gdf.columns.tolist())
        st.write("Geometry types:", gdf.geom_type.unique())
        st.write("CRS:", gdf.crs)

        col1, col2 = st.columns(2)
        with col1:
            with st.expander("Preview Shapefile (first 5 rows)"):
                # Show without geometry to avoid rendering issues in st.dataframe
                try:
                    st.dataframe(gdf.drop(columns=['geometry']).head(), use_container_width=True)
                except Exception:
                    st.dataframe(gdf.head(), use_container_width=True)

        # Jika ada CSV diupload: proses join
        if csv_file:
            df_csv = load_csv_file(csv_file)
            with col2:
                st.subheader("📈 CSV Info")
                st.write(f"Rows: {len(df_csv)}")
                st.write("Columns:", df_csv.columns.tolist()[:10])
                with st.expander("Preview CSV"):
                    st.dataframe(df_csv.head())

            st.divider()
            st.subheader("🔗 Konfigurasi Join")
            c1, c2, c3 = st.columns(3)
            with c1:
                id_field_shp = st.selectbox("ID Field dari Shapefile:", options=[c for c in gdf.columns if c != 'geometry'])
            with c2:
                id_field_csv = st.selectbox("ID Field dari CSV:", options=df_csv.columns.tolist())
            with c3:
                numeric_cols = df_csv.select_dtypes(include=['int64', 'float64']).columns.tolist()
                if not numeric_cols:
                    st.warning("CSV tidak punya kolom numeric. Pilih kolom numeric untuk pewarnaan jika ingin.")
                value_field = st.selectbox("Value Field (numeric):", options=numeric_cols) if numeric_cols else None

            if st.button("🔀 Join Data"):
                with st.spinner("Joining..."):
                    merged = join_data(gdf, df_csv, id_field_shp, id_field_csv)
                    st.session_state['merged_gdf'] = merged
                    st.session_state['value_field'] = value_field
                st.success("✅ Join selesai!")

        # Jika ada data yang sudah di-join di session state, gunakan itu
        if st.session_state.get('merged_gdf') is not None:
            merged_gdf = st.session_state['merged_gdf']
            value_field = st.session_state.get('value_field')

            st.subheader("📊 Statistics (Joined)")
            stat_col1, stat_col2, stat_col3, stat_col4 = st.columns(4)
            with stat_col1:
                st.metric("Total Areas", len(merged_gdf))
            with stat_col2:
                try:
                    avg_value = merged_gdf[value_field].mean() if value_field else float('nan')
                    st.metric("Average", f"{avg_value:.2f}%" if value_field else "N/A")
                except Exception:
                    st.metric("Average", "N/A")
            with stat_col3:
                try:
                    max_value = merged_gdf[value_field].max() if value_field else float('nan')
                    st.metric("Maximum", f"{max_value:.2f}%" if value_field else "N/A")
                except Exception:
                    st.metric("Maximum", "N/A")
            with stat_col4:
                try:
                    min_value = merged_gdf[value_field].min() if value_field else float('nan')
                    st.metric("Minimum", f"{min_value:.2f}%" if value_field else "N/A")
                except Exception:
                    st.metric("Minimum", "N/A")

            st.divider()
            st.subheader("🗺️ Map Visualization (Joined)")
            map_obj = create_map(merged_gdf, value_column=value_field)
            st_folium(map_obj, width=1200, height=650, key="main_map_joined")

            st.divider()
            st.subheader("📋 Joined Data Table")
            try:
                st.dataframe(merged_gdf.drop(columns=['geometry']), use_container_width=True, height=350)
            except Exception:
                st.dataframe(merged_gdf, use_container_width=True, height=350)

            # Download
            csv_bytes = merged_gdf.drop(columns=['geometry']).to_csv(index=False).encode('utf-8')
            st.download_button("📥 Download Joined CSV", data=csv_bytes, file_name="joined_data.csv", mime="text/csv")

        else:
            # Tampilkan peta tanpa join (preview)
            st.divider()
            st.subheader("🗺️ Map Preview (No Data Joined)")

            # Pilih kolom numeric pada shapefile untuk visualisasi
            numeric_cols_shp = gdf.select_dtypes(include=['int64', 'float64']).columns.tolist()
            if numeric_cols_shp:
                viz_column = st.selectbox("Pilih kolom numeric untuk visualisasi:", numeric_cols_shp)
                map_obj = create_map(gdf, value_column=viz_column)
            else:
                map_obj = create_map(gdf, value_column=None)

            st_folium(map_obj, width=1200, height=650, key="preview_map")

            st.divider()
            st.subheader("📋 Shapefile Table")
            try:
                st.dataframe(gdf.drop(columns=['geometry']), use_container_width=True, height=350)
            except Exception:
                st.dataframe(gdf, use_container_width=True, height=350)

        # cleanup temp dir if created by save_shapefile_to_temp
        try:
            if 'tmpdir' in locals() and tmpdir and Path(tmpdir).exists():
                # keep it for debugging, but remove to avoid temp buildup
                shutil.rmtree(tmpdir)
        except Exception:
            pass

    except Exception as e:
        st.error(f"❌ Error: {str(e)}")
        # show details for debugging
        st.exception(e)

else:
    st.info("""
    ### 📝 Cara Penggunaan:
    1. Upload shapefile (.shp, .shx, .dbf wajib; .prj optional)
    2. (Opsional) Upload CSV yang akan di-join
    3. Pilih field untuk join dan value numeric untuk pewarnaan
    4. Klik Join Data, tunggu proses, lalu lihat peta dan download hasil
    """)
    st.divider()
    st.subheader("📋 Contoh Format CSV")
    example_df = pd.DataFrame({
        'ID': ['3200', '3220', '3005', '990', '3003'],
        'Kabupaten': ['Area Medan', 'Area Pematang', 'Ag. SumBagUt', 'SERAM BAGIAN', 'Ag. BaliNusra'],
        'Provinsi': ['Sumatera', 'Sumatera', 'Sumatera Barat', 'Maluku', 'Bali'],
        'Achievement': [95.5, 102.3, 98.7, 89.2, 105.8]
    })
    st.dataframe(example_df, use_container_width=True)

# End of script
