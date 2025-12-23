import streamlit as st
import pandas as pd
import requests
from requests.auth import HTTPBasicAuth
from datetime import datetime
import json

AUTH = HTTPBasicAuth('wim-rfc', 'Initial@999@')

st.set_page_config(page_title="Sales Pareto Dashboard", layout="wide")

def parse_sap_date(date_str):
    """Parse SAP date format /Date(timestamp)/"""
    if date_str and date_str.startswith('/Date('):
        timestamp = int(date_str[6:-2])
        return datetime.fromtimestamp(timestamp / 1000)
    return None

@st.cache_data(ttl=3600)
def get_week_year_params():
    """Ambil week1 dan year dari ZCDSV_ZPSDT003 berdasarkan tanggal hari ini"""
    url = "https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDSV_ZPSDT003_CDS/ZCDSV_ZPSDT003?$format=json"
    
    try:
        response = requests.get(url, auth=AUTH, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        today = datetime.now()
        
        for result in data.get('d', {}).get('results', []):
            fromdat = parse_sap_date(result.get('fromdat'))
            todat = parse_sap_date(result.get('todat'))
            
            if fromdat and todat:
                if fromdat <= today <= todat:
                    return {
                        'week1': int(result.get('week1', 0)),
                        'year': result.get('cycle_year', ''),
                        'fromdat': fromdat,
                        'todat': todat
                    }
        
        return None
    except Exception as e:
        st.error(f"Error mengambil data ZCDSV_ZPSDT003: {str(e)}")
        return None

@st.cache_data(ttl=3600)
def get_pareto_data(year, week1):
    """Ambil data pareto berdasarkan year dan week1"""
    url = f"https://gajahmada.wismilak.com/sap/opu/odata/sap/ZCDS_SD_PARETO_CDS/ZCDS_SD_PARETO(p_year='{year}',p_week={week1},p_unit='BOX')/Set?$format=json"
    
    try:
        response = requests.get(url, auth=AUTH, timeout=30)
        response.raise_for_status()
        data = response.json()
        return data.get('d', {}).get('results', [])
    except Exception as e:
        st.error(f"Error mengambil data ZCDS_SD_PARETO: {str(e)}")
        return []

def get_filter_options(results):
    """Ekstrak opsi filter dari data"""
    if not results:
        return {}, {}, {}
    
    df = pd.DataFrame(results)
    
    # Brand options (material_group + matgroup_desc)
    brand_options = {}
    if 'material_group' in df.columns and 'matgroup_desc' in df.columns:
        brand_df = df[['material_group', 'matgroup_desc']].drop_duplicates()
        brand_options = {f"{row['material_group']} - {row['matgroup_desc']}": row['material_group'] 
                        for _, row in brand_df.iterrows()}
    
    # Tobacco group options
    tobacco_options = {}
    if 'tobacco_group' in df.columns:
        tobacco_options = {val: val for val in df['tobacco_group'].dropna().unique()}
    
    # Family options
    family_options = {}
    if 'family' in df.columns:
        family_options = {val: val for val in df['family'].dropna().unique()}
    
    return brand_options, tobacco_options, family_options

def filter_data(results, selected_brands, selected_tobacco, selected_family):
    """Filter data berdasarkan pilihan user"""
    if not results:
        return []
    
    df = pd.DataFrame(results)
    
    # Apply filters
    if selected_family:
        df = df[df['family'].isin(selected_family)]
    
    if selected_tobacco:
        df = df[df['tobacco_group'].isin(selected_tobacco)]
    
    if selected_brands:
        df = df[df['material_group'].isin(selected_brands)]
    
    return df.to_dict('records')

def process_data(results, week1, year, view_mode='Area'):
    """Proses data API menjadi DataFrame untuk tabel"""
    if not results:
        return pd.DataFrame()
    
    df = pd.DataFrame(results)
    
    # Tentukan kolom groupby berdasarkan view_mode
    if view_mode == 'Area':
        group_column = 'sales_office_desc'
        label_name = 'Area'
    elif view_mode == 'Rayon':
        group_column = 'sales_group_desc'
        label_name = 'Rayon'
    else:  # Zona
        group_column = 'zona_desc'
        label_name = 'Zona'
    
    numeric_fields = ['qty_current_week', 'qty_lastweek_1', 'qty_lastweek_2', 
                     'qty_lastweek_3', 'avg_sales_this_year', 'avg_sales_last_year',
                     'sales_ytd_this_year', 'sales_ytd_last_year', 
                     'ytd_ae_this_year', 'ytd_ae_last_year']
    
    # Convert numeric fields first
    for field in numeric_fields:
        if field in df.columns:
            df[field] = pd.to_numeric(df[field], errors='coerce')
    
    # Filter out rows where the group_column is empty/null/whitespace
    # These will be handled separately in the non-pareto section
    df_valid = df[df[group_column].notna() & (df[group_column].astype(str).str.strip() != '')].copy()
    df_empty = df[df[group_column].isna() | (df[group_column].astype(str).str.strip() == '')].copy()
    
    # Group valid data
    grouped_df = df_valid.groupby(group_column, as_index=False).agg({
        'qty_current_week': 'sum',
        'qty_lastweek_1': 'sum',
        'qty_lastweek_2': 'sum',
        'qty_lastweek_3': 'sum',
        'avg_sales_this_year': 'sum',
        'avg_sales_last_year': 'sum',
        'sales_ytd_this_year': 'sum',
        'sales_ytd_last_year': 'sum',
        'ytd_ae_this_year': 'sum',
        'ytd_ae_last_year': 'sum'
    })
    
    # Calculate totals including empty group data for CTBR calculation
    if len(df_empty) > 0:
        for field in numeric_fields:
            if field in df_empty.columns:
                df_empty[field] = pd.to_numeric(df_empty[field], errors='coerce')
        total_qty_current = df_valid['qty_current_week'].sum() + df_empty['qty_current_week'].sum()
    else:
        total_qty_current = df_valid['qty_current_week'].sum()
    
    output_df = pd.DataFrame()
    output_df['No'] = range(1, len(grouped_df) + 1)
    output_df[label_name] = grouped_df[group_column]
    output_df[f'Avg. Volume {int(year)-1}'] = grouped_df['avg_sales_last_year'].round(2)
    output_df[f'Avg. Volume {year}'] = grouped_df['avg_sales_this_year'].round(2)
    output_df[f'W{week1-3}'] = grouped_df['qty_lastweek_3'].round(2)
    output_df[f'W{week1-2}'] = grouped_df['qty_lastweek_2'].round(2)
    output_df[f'W{week1-1}'] = grouped_df['qty_lastweek_1'].round(2)
    output_df[f'W{week1}'] = grouped_df['qty_current_week'].round(2)
    
    output_df['Growth LW (%)'] = (((grouped_df['qty_current_week'] - grouped_df['qty_lastweek_1']) / 
                                   grouped_df['qty_lastweek_1']) * 100).round(2)
    
    output_df['CTBR (%)'] = ((grouped_df['qty_current_week'] / total_qty_current) * 100).round(2)
    
    output_df['ACH YTD (%)'] = (grouped_df.apply(
        lambda row: ((row['sales_ytd_this_year'] / row['ytd_ae_this_year']) * 100) 
        if row['ytd_ae_this_year'] != 0 else 0, axis=1
    )).round(2)
    
    output_df['Growth YTD (%)'] = (((grouped_df['sales_ytd_this_year'] - grouped_df['sales_ytd_last_year']) / 
                                   grouped_df['sales_ytd_last_year']) * 100).round(2)
    
    output_df = output_df.replace([float('inf'), float('-inf')], 0)
    output_df = output_df.fillna(0)
    
    output_df = output_df.sort_values('CTBR (%)', ascending=False).reset_index(drop=True)
    
    top_10 = output_df.head(10).copy()
    top_10['No'] = range(1, len(top_10) + 1)
    
    top_10_total = {
        'No': '',
        label_name: 'Total Top 10 Pareto',
        f'Avg. Volume {int(year)-1}': top_10[f'Avg. Volume {int(year)-1}'].sum(),
        f'Avg. Volume {year}': top_10[f'Avg. Volume {year}'].sum(),
        f'W{week1-3}': top_10[f'W{week1-3}'].sum(),
        f'W{week1-2}': top_10[f'W{week1-2}'].sum(),
        f'W{week1-1}': top_10[f'W{week1-1}'].sum(),
        f'W{week1}': top_10[f'W{week1}'].sum(),
        'Growth LW (%)': top_10['Growth LW (%)'].mean(),
        'CTBR (%)': top_10['CTBR (%)'].sum(),
        'ACH YTD (%)': top_10['ACH YTD (%)'].mean(),
        'Growth YTD (%)': top_10['Growth YTD (%)'].mean()
    }
    
    for key in top_10_total:
        if key not in ['No', label_name]:
            top_10_total[key] = round(top_10_total[key], 2)
    
    result_df = top_10.copy()
    
    # Prepare data for non-pareto (including empty groups)
    if len(output_df) > 10:
        others = output_df.iloc[10:].copy()
        
        # Calculate base non-pareto from ranked data
        non_pareto_data = {
            f'Avg. Volume {int(year)-1}': others[f'Avg. Volume {int(year)-1}'].sum(),
            f'Avg. Volume {year}': others[f'Avg. Volume {year}'].sum(),
            f'W{week1-3}': others[f'W{week1-3}'].sum(),
            f'W{week1-2}': others[f'W{week1-2}'].sum(),
            f'W{week1-1}': others[f'W{week1-1}'].sum(),
            f'W{week1}': others[f'W{week1}'].sum(),
            'Growth LW (%)': others['Growth LW (%)'].mean(),
            'CTBR (%)': others['CTBR (%)'].sum(),
            'ACH YTD (%)': others['ACH YTD (%)'].mean(),
            'Growth YTD (%)': others['Growth YTD (%)'].mean()
        }
    else:
        # Initialize with zeros if no data beyond top 10
        non_pareto_data = {
            f'Avg. Volume {int(year)-1}': 0,
            f'Avg. Volume {year}': 0,
            f'W{week1-3}': 0,
            f'W{week1-2}': 0,
            f'W{week1-1}': 0,
            f'W{week1}': 0,
            'Growth LW (%)': 0,
            'CTBR (%)': 0,
            'ACH YTD (%)': 0,
            'Growth YTD (%)': 0
        }
    
    # Add empty group data to non-pareto
    if len(df_empty) > 0:
        empty_sum = df_empty[numeric_fields].sum()
        
        non_pareto_data[f'Avg. Volume {int(year)-1}'] += empty_sum['avg_sales_last_year']
        non_pareto_data[f'Avg. Volume {year}'] += empty_sum['avg_sales_this_year']
        non_pareto_data[f'W{week1-3}'] += empty_sum['qty_lastweek_3']
        non_pareto_data[f'W{week1-2}'] += empty_sum['qty_lastweek_2']
        non_pareto_data[f'W{week1-1}'] += empty_sum['qty_lastweek_1']
        non_pareto_data[f'W{week1}'] += empty_sum['qty_current_week']
        
        # Recalculate percentages with empty data included
        if non_pareto_data[f'W{week1-1}'] != 0:
            non_pareto_data['Growth LW (%)'] = ((non_pareto_data[f'W{week1}'] - non_pareto_data[f'W{week1-1}']) / 
                                               non_pareto_data[f'W{week1-1}']) * 100
        
        non_pareto_data['CTBR (%)'] = (non_pareto_data[f'W{week1}'] / total_qty_current) * 100 if total_qty_current != 0 else 0
        
        # Calculate ACH YTD with proper weighted average
        if len(output_df) > 10:
            others = output_df.iloc[10:]
            others_ytd_sum = (others['ACH YTD (%)'] * (grouped_df.iloc[10:]['ytd_ae_this_year'] if len(grouped_df) > 10 else 0)).sum()
            others_ae_sum = (grouped_df.iloc[10:]['ytd_ae_this_year'] if len(grouped_df) > 10 else pd.Series([0])).sum()
            
            empty_ytd_value = (empty_sum['sales_ytd_this_year'] / empty_sum['ytd_ae_this_year'] * 100) if empty_sum['ytd_ae_this_year'] != 0 else 0
            total_ae = others_ae_sum + empty_sum['ytd_ae_this_year']
            
            if total_ae != 0:
                non_pareto_data['ACH YTD (%)'] = (others_ytd_sum + (empty_ytd_value * empty_sum['ytd_ae_this_year'])) / total_ae
        else:
            non_pareto_data['ACH YTD (%)'] = (empty_sum['sales_ytd_this_year'] / empty_sum['ytd_ae_this_year'] * 100) if empty_sum['ytd_ae_this_year'] != 0 else 0
        
        # Calculate Growth YTD
        if len(output_df) > 10:
            others = output_df.iloc[10:]
            others_ytd_this = (grouped_df.iloc[10:]['sales_ytd_this_year'] if len(grouped_df) > 10 else pd.Series([0])).sum()
            others_ytd_last = (grouped_df.iloc[10:]['sales_ytd_last_year'] if len(grouped_df) > 10 else pd.Series([0])).sum()
            
            total_ytd_this = others_ytd_this + empty_sum['sales_ytd_this_year']
            total_ytd_last = others_ytd_last + empty_sum['sales_ytd_last_year']
            
            if total_ytd_last != 0:
                non_pareto_data['Growth YTD (%)'] = ((total_ytd_this - total_ytd_last) / total_ytd_last) * 100
        else:
            if empty_sum['sales_ytd_last_year'] != 0:
                non_pareto_data['Growth YTD (%)'] = ((empty_sum['sales_ytd_this_year'] - empty_sum['sales_ytd_last_year']) / 
                                                     empty_sum['sales_ytd_last_year']) * 100
    
    # Create non-pareto row
    non_pareto_row = {
        'No': '',
        label_name: 'Total Non Pareto',
        **non_pareto_data
    }
    
    for key in non_pareto_row:
        if key not in ['No', label_name]:
            non_pareto_row[key] = round(non_pareto_row[key], 2)
    
    result_df = pd.concat([result_df, pd.DataFrame([non_pareto_row])], ignore_index=True)
    
    result_df = pd.concat([result_df, pd.DataFrame([top_10_total])], ignore_index=True)
    
    total_nasional = {
        'No': '',
        label_name: 'Total Nasional',
        f'Avg. Volume {int(year)-1}': output_df[f'Avg. Volume {int(year)-1}'].sum(),
        f'Avg. Volume {year}': output_df[f'Avg. Volume {year}'].sum(),
        f'W{week1-3}': output_df[f'W{week1-3}'].sum(),
        f'W{week1-2}': output_df[f'W{week1-2}'].sum(),
        f'W{week1-1}': output_df[f'W{week1-1}'].sum(),
        f'W{week1}': output_df[f'W{week1}'].sum(),
        'Growth LW (%)': output_df['Growth LW (%)'].mean(),
        'CTBR (%)': output_df['CTBR (%)'].sum(),
        'ACH YTD (%)': output_df['ACH YTD (%)'].mean(),
        'Growth YTD (%)': output_df['Growth YTD (%)'].mean()
    }
    
    for key in total_nasional:
        if key not in ['No', label_name]:
            total_nasional[key] = round(total_nasional[key], 2)
    
    result_df = pd.concat([result_df, pd.DataFrame([total_nasional])], ignore_index=True)
    
    result_df = result_df.dropna(subset=[label_name])
    
    return result_df

def format_number(val, is_percentage=False):
    if pd.isna(val) or val == '':
        return val
    try:
        num = float(val)
        if is_percentage:
            return f"{num:.2f}%"
        else:
            return f"{num:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')
    except:
        return val

def style_dataframe(df, label_column):
    def apply_style(row):
        styles = []
        for idx, col in enumerate(df.columns):
            style = ''
            
            if row[label_column] in ['Total Top 10 Pareto', 'Total Non Pareto', 'Total Nasional']:
                style = 'background-color: #E0E0E0; font-weight: bold'
            else:
                if col == 'Growth LW (%)':
                    try:
                        val = float(row[col])
                        if val > 0:
                            style = 'background-color: #24B30E; color: black; font-weight: bold'
                        elif val == 0:
                            style = 'background-color: #fae902; color: black; font-weight: bold'
                        else:
                            style = 'background-color: #bd1717; color: white; font-weight: bold'
                    except:
                        pass
                elif col == 'ACH YTD (%)':
                    try:
                        val = float(row[col])
                        if val >= 100:
                            style = 'background-color: #24B30E; color: black; font-weight: bold'
                        elif val >= 95:
                            style = 'background-color: #fae902; color: black; font-weight: bold'
                        else:
                            style = 'background-color: #bd1717; color: white; font-weight: bold'
                    except:
                        pass
                elif col == 'Growth YTD (%)':
                    try:
                        val = float(row[col])
                        if val > 0:
                            style = 'background-color: #24B30E; color: black; font-weight: bold'
                        elif val == 0:
                            style = 'background-color: #fae902; color: black; font-weight: bold'
                        else:
                            style = 'background-color: #bd1717; color: white; font-weight: bold'
                    except:
                        pass
            
            styles.append(style)
        return styles
    
    return df.style.apply(apply_style, axis=1)

def main():
    st.title("📊 Dashboard Sales Pareto")
    
    # Get query parameters
    query_params = st.query_params
    
    # Get view_mode from URL parameter, default to 'Area'
    view_mode = query_params.get('mode', 'Area')
    
    # Validate view_mode
    if view_mode not in ['Area', 'Rayon', 'Zona']:
        st.warning(f"⚠️ Mode '{view_mode}' tidak valid. Menggunakan mode 'Area' sebagai default.")
        view_mode = 'Area'
    
    with st.spinner("Mengambil parameter minggu dan tahun..."):
        params = get_week_year_params()
    
    if not params:
        st.error("❌ Tidak dapat menemukan parameter untuk tanggal hari ini")
        st.info("Pastikan koneksi ke server SAP tersedia dan tanggal hari ini berada dalam range data yang tersedia")
        return
    
    week1 = params['week1']
    year = params['year']
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Tahun", year)
    with col2:
        st.metric("Minggu", week1)
    with col3:
        st.metric("Dari Tanggal", params['fromdat'].strftime('%d-%m-%Y'))
    with col4:
        st.metric("Sampai Tanggal", params['todat'].strftime('%d-%m-%Y'))
    
    st.markdown("---")
    
    with st.spinner("Mengambil data sales pareto..."):
        all_results = get_pareto_data(year, week1)
    
    if not all_results:
        st.warning("⚠️ Tidak ada data yang ditemukan")
        return
    
    # Get filter options
    brand_options, tobacco_options, family_options = get_filter_options(all_results)
    
    # Filter Section
    st.subheader("🔍 Filter Data")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        selected_family = st.multiselect(
            "Family",
            options=sorted(family_options.keys()),
            default=None,
            help="Pilih satu atau lebih family"
        )
    
    with col2:
        selected_tobacco = st.multiselect(
            "Tobacco Group",
            options=sorted(tobacco_options.keys()),
            default=None,
            help="Pilih satu atau lebih tobacco group"
        )
    
    with col3:
        selected_brands = st.multiselect(
            "Brand ",
            options=sorted(brand_options.keys()),
            default=None,
            help="Pilih satu atau lebih brand"
        )
    
    # Convert display names to actual values
    selected_family_values = [family_options[f] for f in selected_family] if selected_family else []
    selected_tobacco_values = [tobacco_options[t] for t in selected_tobacco] if selected_tobacco else []
    selected_brand_values = [brand_options[b] for b in selected_brands] if selected_brands else []
    
    # Apply filters
    filtered_results = filter_data(
        all_results, 
        selected_brand_values, 
        selected_tobacco_values, 
        selected_family_values
    )
    
    # Show filter info
    filter_info_parts = []
    if selected_family:
        filter_info_parts.append(f"Family: {', '.join(selected_family)}")
    if selected_tobacco:
        filter_info_parts.append(f"Tobacco Group: {', '.join(selected_tobacco)}")
    if selected_brands:
        filter_info_parts.append(f"Brand: {', '.join(selected_brands)}")
    
    if len(filter_info_parts) > 0:
        st.info(f"📌 {' | '.join(filter_info_parts)}")
    
    if not filtered_results:
        st.warning("⚠️ Tidak ada data yang sesuai dengan filter yang dipilih")
        return
    
    df = process_data(filtered_results, week1, year, view_mode)
    
    if df.empty:
        st.warning("⚠️ Data tidak dapat diproses")
        return
    
    st.subheader(f"📈 Data Sales {view_mode} Pareto - Tahun {year} Minggu {week1}")
    
    display_df = df.copy()
    
    # Tentukan label column berdasarkan view_mode
    if view_mode == 'Area':
        label_column = 'Area'
    elif view_mode == 'Rayon':
        label_column = 'Rayon'
    else:  # Zona
        label_column = 'Zona'
    
    for col in display_df.columns:
        if col not in ['No', label_column]:
            if '(%)' in col:
                display_df[col] = display_df[col].apply(lambda x: f"{x:.2f}%" if pd.notna(x) and x != '' else x)
            else:
                display_df[col] = display_df[col].apply(lambda x: format_number(x, is_percentage=False))
    
    styled = style_dataframe(df, label_column)
    
    format_dict = {}
    for col in display_df.columns:
        if col not in ['No', label_column]:
            format_dict[col] = lambda x: x
    
    st.dataframe(
        styled.format(format_dict),
        use_container_width=True,
        height=600,
        hide_index=True
    )
    
    # Download button
    st.markdown("---")
    csv = df.to_csv(index=False).encode('utf-8')
    
    filter_suffix = f"_{view_mode.lower()}"
    if selected_family or selected_tobacco or selected_brands:
        filter_parts = []
        if selected_family:
            filter_parts.append("family")
        if selected_tobacco:
            filter_parts.append("tobacco")
        if selected_brands:
            filter_parts.append("brand")
        filter_suffix += f"_filtered_by_{'_'.join(filter_parts)}"
    
    st.download_button(
        label="📥 Download Data CSV",
        data=csv,
        file_name=f"sales_pareto_{year}_W{week1}{filter_suffix}.csv",
        mime="text/csv"
    )

if __name__ == "__main__":
    main()