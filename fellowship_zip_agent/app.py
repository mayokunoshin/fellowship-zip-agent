import csv
import io
import streamlit as st
from agent import Agent, Location, normalize_zip

st.set_page_config(page_title="Fellowship ZIP Agent",page_icon="📍",layout="wide")
agent=Agent()
st.title("Fellowship ZIP Agent")
st.caption("Assign ZIP codes to your existing 22 fellowship clusters.")
a,b,c=st.columns(3)
a.metric("Clusters",len(agent.clusters)); b.metric("Historical ZIP codes",len(agent.history)); c.metric("Recorded assignments",len(agent.export_rows()))
with st.form("assignment"):
    z=st.text_input("ZIP code",placeholder="19036",max_chars=10)
    manual=st.checkbox("Use verified ZIP centroid coordinates instead of automatic lookup")
    city=st.text_input("City (manual lookup only)")
    state=st.selectbox("State (manual lookup only)",["PA","NJ","DE","Other"])
    lat=st.text_input("Latitude (manual lookup only)")
    lon=st.text_input("Longitude (manual lookup only)")
    submit=st.form_submit_button("Assign ZIP code",type="primary")
if submit:
    st.session_state.pop("result",None)
    try:
        loc=Location(city,state,float(lat),float(lon)) if manual else None
        st.session_state.result=agent.assign(z,loc)
    except ValueError as e: st.error(str(e))
r=st.session_state.get("result")
if r:
    if r["saved"]: st.success(f"ZIP {r['zip']} → Cluster {r['cluster']} (recorded)")
    else: st.warning(f"ZIP {r['zip']} requires review before saving.")
    if r["cluster"]:
        st.subheader(f"Cluster {r['cluster']} · {r['main_areas']}")
    st.write(r["reason"])
    if r["location"]: st.caption(f"{r['location']['city']}, {r['location']['state']} · ZIP centroid")
    if r["alternatives"]: st.dataframe(r["alternatives"],hide_index=True,use_container_width=True)
    if r["review_required"]:
        if r["method"]=="outside_region": st.info("Only override this result after verifying that the member belongs to the fellowship area.")
        options=list(agent.clusters)
        selected=st.selectbox("Confirm a cluster",options,index=options.index(r["cluster"]) if r["cluster"] in options else None,format_func=lambda c:f"{c} — {agent.clusters[c]['Main_Areas']}",key=f"review_{r['zip']}")
        if st.button("Confirm and record",disabled=selected is None):
            try:
                agent.record(r["zip"],selected)
                st.session_state.result={**r,"cluster":selected,"saved":True,"review_required":False,"main_areas":agent.clusters[selected]["Main_Areas"],"reason":"Manually confirmed."}
                st.rerun()
            except ValueError as e: st.error(str(e))
st.divider()
st.subheader("Recorded ZIP assignments")
rows=agent.export_rows()
records=[dict(zip=z,cluster=c,method=m,created_utc=t) for z,c,m,t in rows]
if records:
    st.dataframe(records,hide_index=True,use_container_width=True)
else: st.info("No new assignments recorded yet.")
buf=io.StringIO(); w=csv.writer(buf);w.writerow(["Zip","Cluster","Method","Created_UTC"]);w.writerows(rows)
st.download_button("Download assignment CSV",buf.getvalue(),file_name="zip_assignments.csv",mime="text/csv")
with st.expander("Existing clusters"):
    st.dataframe(list(agent.clusters.values()),hide_index=True,use_container_width=True)
