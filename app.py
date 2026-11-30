import streamlit as st
import pandas as pd
from pathlib import Path
import plotly.express as px
import os
st.set_page_config(page_title='San Francisco Crust Pizza',layout='wide')
st.title('San Francisco Crust Pizza | Inteligencia comercial')
@st.cache_data
def load(kind, uploaded):
    source=uploaded or Path(__file__).parent / f'San_Francisco_Crust_Pizza_{kind}.xlsx'
    df=pd.read_excel(source,sheet_name='Productos' if kind=='Productos' else 'Sheet',dtype={'ProductoID':str,'ClienteID':str,'VentaID':str})
    for col in ['ProductoID','ClienteID','VentaID']:
        if col in df: df[col]=df[col].str.strip().str.upper()
    return df
try:
    v,c,p=[load(k,st.sidebar.file_uploader(k,type=['xlsx'],key=k)) for k in ['Ventas','Clientes','Productos']]
    for frame,key in [(v,'VentaID'),(c,'ClienteID'),(p,'ProductoID')]:
        if frame[key].isna().any() or frame[key].duplicated().any(): raise ValueError(f'IDs vacíos o duplicados: {key}')
    d=v.merge(c[['ClienteID','Segmento']],on='ClienteID',how='left',validate='many_to_one',indicator=True)
    if (d['_merge']!='both').any(): raise ValueError('ClienteID sin correspondencia')
    d=d.drop(columns='_merge').merge(p[['ProductoID','Producto','Tamaño','Categoria']],on='ProductoID',how='left',validate='many_to_one',indicator=True)
    if (d['_merge']!='both').any(): raise ValueError('ProductoID sin correspondencia')
    d=d.drop(columns='_merge'); d['Fecha']=pd.to_datetime(d.Fecha,errors='raise'); d['Referencia']=d.ProductoID+' | '+d.Producto+' '+d['Tamaño'].fillna('')
    for k in ['VentaNeta','CostoTotal','UtilidadBruta','Cantidad']: d[k]=pd.to_numeric(d[k],errors='raise')
    if d[['VentaNeta','CostoTotal','UtilidadBruta','Cantidad','Fecha']].isna().any().any(): raise ValueError('Datos obligatorios vacíos')
except Exception as e:
    st.error(f'Error de importación: {e}'); st.stop()
st.success(f'Importación validada: {len(d):,} registros; {len(c):,} clientes maestros; {len(p)} productos; sin IDs huérfanos.')
period=st.sidebar.date_input('Fecha',(d.Fecha.min().date(),d.Fecha.max().date()))
f=d.copy()
if len(period)==2: f=f[f.Fecha.dt.date.between(*period)]
for k in ['Ciudad','Sucursal','Segmento','Categoria','Referencia']:
    chosen=st.sidebar.multiselect(k,sorted(d[k].dropna().unique()),key='filter_'+k)
    if chosen: f=f[f[k].isin(chosen)]
if f.empty: st.warning('Sin datos para estos filtros'); st.stop()
s=f.VentaNeta.sum(); u=f.UtilidadBruta.sum(); n=f.VentaID.nunique()
for col,(label,value) in zip(st.columns(3), [('Ventas',f'${s:,.2f}'),('Utilidad bruta',f'${u:,.2f}'),('Margen bruto',f'{100*u/s if s else 0:.2f}%')]): col.metric(label,value)
for col,(label,value) in zip(st.columns(3), [('Ticket promedio',f'${s/n:,.2f}'),('Clientes únicos',f.ClienteID.nunique()),('Transacciones',n)]): col.metric(label,value)
def summary(key):
    a=f.groupby(key).agg(Ventas=('VentaNeta','sum'),Utilidad=('UtilidadBruta','sum'),Unidades=('Cantidad','sum'),Transacciones=('VentaID','nunique'),Clientes=('ClienteID','nunique')).reset_index(); a['Margen %']=100*a.Utilidad/a.Ventas.replace(0,float('nan')); a['Ticket']=a.Ventas/a.Transacciones; return a.sort_values('Ventas',ascending=False)
a,b=st.tabs(['Dashboard','Asistente IA'])
with a:
    for k in ['Ciudad','Sucursal','Segmento','Categoria','Referencia']:
        t=summary(k); st.subheader(k); st.plotly_chart(px.bar(t.head(15),x=k,y=['Ventas','Utilidad'],barmode='group'),use_container_width=True); st.dataframe(t,hide_index=True)
        if k=='Referencia': st.plotly_chart(px.bar(t.nlargest(10,'Unidades'),x=k,y='Unidades',title='Productos más vendidos'),use_container_width=True)
    trend=f.groupby(f.Fecha.dt.to_period('M').astype(str)).VentaNeta.sum().reset_index(); st.plotly_chart(px.line(trend,x='Fecha',y='VentaNeta',title='Evolución mensual'))
with b:
    st.caption('Asistente generativo opcional. Sin clave se muestran reglas descriptivas, no IA generativa.')
    branch=summary('Sucursal'); prod=summary('Referencia'); seg=summary('Segmento')
    st.write(f"Líder en ventas: {branch.iloc[0].Sucursal}. Revisar {branch.iloc[-1].Sucursal}. Mayor utilidad de producto: {prod.loc[prod.Utilidad.idxmax(),'Referencia']}. Segmento líder: {seg.iloc[0].Segmento}.")
    key=st.secrets.get("GEMINI_API_KEY", "")
    st.caption("Asistente IA integrado mediante Gemini 3.5 Flash Lite.")
    question=st.text_area('Pregunta','Propón cinco decisiones comerciales justificadas, con riesgos y KPI de seguimiento.', max_chars=1500)
    if st.button('Generar recomendaciones'):
        if not key: st.warning('Introduce una clave Gemini para activar la IA generativa.')
        else:
            try:
                from google import genai
                client=genai.Client(api_key=key)
                context='\n'.join(summary(k).to_string(index=False) for k in ['Sucursal','Segmento','Categoria','Referencia'])
                result=client.models.generate_content(model='gemini-3.5-flash-lite',contents=f'Usa exclusivamente estos agregados filtrados. No inventes cifras. Distingue hipótesis de hechos. Ventas {s}; utilidad {u}; transacciones {n}.\n{context}\nPregunta: {question}')
                st.write(result.text)
            except Exception as e: st.error(f'No se pudo consultar Gemini: {e}')
