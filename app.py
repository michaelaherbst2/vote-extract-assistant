import io
import re
from pathlib import Path
from html import escape

import pandas as pd
import streamlit as st
from PIL import Image, ImageOps
from database import initialize_database, save_report, get_reports, get_report, claim_report, verify_report, find_duplicate, reopen_report, archive_report
from extraction import render_pdf, get_page_count, extract_document
from handwriting import recognize_pages

def structure_results(pdf_bytes):
    import fitz
    rows = []
    headings = re.compile(r'^(UNITED STATES SENATOR|U\.S\. SENATE|REPRESENTATIVE TO CONGRESS|U\.S\. HOUSE|GOVERNOR|STATE SENATOR|STATE SENATE|STATE REPRESENTATIVE|STATE HOUSE|REPRESENTATIVE TO THE LEGISLATURE|COUNTY TREASURER|COUNTY COMMISSIONER|REGISTER OF DEEDS|REGISTER OF PROBATE|JUDGE OF PROBATE|DISTRICT ATTORNEY|COUNTY SHERIFF|SHERIFF|REFERENDUM)\b', re.I)
    with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
        for page_no, page in enumerate(doc, 1):
            words = page.get_text('words')
            municipality = 'Unknown'
            # This Maine template uses two columns separated at page center.
            midpoint = page.rect.x0 + page.rect.width / 2
            for column in (0, 1):
                selected = [w for w in words if (0 if (w[0]+w[2])/2 < midpoint else 1) == column]
                lines = []
                for w in sorted(selected, key=lambda w: ((w[1]+w[3])/2, w[0])):
                    y = (w[1]+w[3])/2
                    if lines and abs(y-lines[-1][0]) <= 3:
                        lines[-1][1].append(w)
                    else:
                        lines.append((y, [w]))
                race = None
                for y, line_words in lines:
                    line = ' '.join(w[4] for w in sorted(line_words, key=lambda w:w[0])).strip()
                    if line.upper().startswith('MUNICIPALITY:'):
                        municipality = line.split(':',1)[1].strip()
                        race = None
                    elif headings.match(line):
                        race = line
                    elif race:
                        m = re.fullmatch(r'(\d+|\d{1,3}(?:,\d{3})+)\s+(.+)', line)
                        if m and re.search(r'[A-Za-z]', m[2]):
                            rows.append(dict(Page=page_no, Municipality=municipality, Race=race, Candidate=m[2], Votes=int(m[1].replace(',', ''))))
                            if m[2].strip().upper() == 'BLANK':
                                race = None
                        elif line:
                            # Unmatched fragments must not terminate a race.
                            # A recognized heading or blank row ends it.
                            continue
    return rows

def hybrid_results(report, progress=None, retry=False):
    import json, hashlib, os, tempfile
    import pymupdf
    pdf = Path(report['filepath']).read_bytes()
    cache = Path(report['filepath']).with_suffix('.hybrid-v3.json')
    digest = hashlib.sha256(pdf).hexdigest()
    if cache.exists() and not retry:
        try:
            saved = json.loads(cache.read_text())
            if saved['digest'] == digest and not saved['issues']:
                return saved['rows'], saved['issues'], saved['vision_used']
        except (ValueError, KeyError, OSError):
            pass
    native = structure_results(pdf)
    with pymupdf.open(stream=pdf,filetype='pdf') as doc:
        # Preserve native rows even when a page contains embedded images.
        scan = [i for i,page in enumerate(doc,1) if not any(r['Page']==i for r in native)]
    rows = [r for r in native if r['Page'] not in scan]
    issues = []
    if scan and not retry:
        issues.append(f"Pages {scan} have no native rows. Use Retry handwriting extraction only if needed.")
        return rows, issues, False
    if scan:
        import urllib.request
        try:
            with urllib.request.urlopen('http://127.0.0.1:11434/api/tags', timeout=3) as response:
                response.read()
        except Exception:
            issues.append(f'Local handwriting service unavailable. Pages {scan} require review; native results retained.')
        else:
            recognized, issues = recognize_pages(pdf, page_numbers=scan, progress=progress)
            rows.extend(recognized)
    rows.sort(key=lambda r:r['Page'])
    result = dict(digest=digest,rows=rows,issues=issues,vision_used=bool(scan))
    with tempfile.NamedTemporaryFile(mode='w',dir=cache.parent,delete=False) as f:
        json.dump(result,f)
        temp = f.name
    os.replace(temp,cache)
    return rows,issues,bool(scan)


st.set_page_config(page_title='AP Vote Extract Assistant', layout='wide', initial_sidebar_state='collapsed')
initialize_database()
BASE = Path(__file__).resolve().parent
st.session_state.setdefault('page', 'Upload')
st.session_state.setdefault('selected_report', None)
st.session_state.setdefault('upload_version', 0)

st.markdown('''<style>
.stApp {background:#f1f3f6;color:#172536;}
.block-container {max-width:1800px;padding:0.8rem 1.4rem 2rem;}
[data-testid="stHeader"], [data-testid="stSidebar"] {display:none;}
header, footer, #MainMenu {visibility:hidden;}
.ap-header {background:#192838;color:white;display:flex;align-items:center;gap:16px;padding:12px 20px;border-radius:5px;}
.ap-logo {background:white;color:#111;font-size:30px;font-weight:900;padding:3px 9px;border-bottom:5px solid #ed1c24;}
.app-name {font-size:23px;font-weight:750;flex:1;}
.pilot {background:#6550b9;border-radius:20px;padding:4px 12px;font-size:12px;}
.workflow {display:flex;align-items:center;justify-content:center;gap:12px;background:white;border:1px solid #dce2ea;border-radius:6px;padding:16px 12px;}
.step {display:flex;align-items:center;gap:7px;font-size:14px;font-weight:650;white-space:nowrap;}
.circle {display:flex;align-items:center;justify-content:center;border-radius:50%;width:30px;height:30px;background:#b9c2cf;color:white;}
.active {color:#0755c9;}.active .circle,.complete .circle {background:#0755c9;}
.pending {color:#758194;}.line {height:2px;background:#cbd3df;flex:1;max-width:140px;}.line.complete {background:#0755c9;}
[data-testid="stFileUploader"] {background:white;border:1px dashed #aab5c5;border-radius:8px;padding:16px;}
[data-testid="stVerticalBlockBorderWrapper"] {background:white;border-radius:8px;}
.stButton button {min-height:40px;border-radius:6px;font-weight:600;}
.stButton button[kind="primary"] {background:#0755c9;color:white;border:0;}
.stRadio [role="radiogroup"] {gap:12px;}
@media(max-width:768px){.block-container{padding:.6rem!important;}.app-name{font-size:17px;}.ap-header{gap:8px;padding:10px;}.workflow{gap:5px;padding:12px 5px;}.step{font-size:11px;gap:3px;}.circle{width:22px;height:22px;}.line{min-width:4px;}.stButton button{min-height:46px;}}
.st-key-masthead {background:#192838;border-radius:6px;padding:8px 16px;}
.st-key-masthead .ap-header {padding:4px 0;background:transparent;}
.st-key-masthead [data-testid="stPopoverButton"] {background:transparent!important;color:white!important;border:1px solid #64748b!important;min-height:36px;}
.st-key-masthead [data-testid="stPopoverButton"] * {color:white!important;}
.stRadio [role="radiogroup"] {gap:20px;}
@media(max-width:768px){.st-key-masthead{padding:8px;}.st-key-masthead .ap-header{gap:8px;}.st-key-masthead .pilot{display:none;}}
</style>''', unsafe_allow_html=True)

def workflow(active):
    parts = ['<div class="workflow">']
    for i, label in enumerate(['Upload','Extract (OCR)','Verify','Done'], 1):
        state = 'complete' if i < active else 'active' if i == active else 'pending'
        number = '✓' if i < active else str(i)
        parts.append(f'<div class="step {state}"><span class="circle">{number}</span>{label}</div>')
        if i < 4:
            parts.append(f'<div class="line {"complete" if i < active else ""}"></div>')
    st.markdown(''.join(parts) + '</div>', unsafe_allow_html=True)

def navigate(page, report_id=None):
    st.session_state.page = page
    if report_id is not None:
        st.session_state.selected_report = report_id

def roster():
    path = BASE / 'reporting_units.csv'
    if path.exists():
        df = pd.read_csv(path, dtype=str).fillna('')
        if {'state','reporting_unit'}.issubset(df.columns):
            # Older town-level CSVs have a county column.
            if 'county' in df.columns:
                df['reporting_unit'] = df['county']
            df = df[['state','reporting_unit']].apply(lambda c:c.str.strip())
            df = df[(df.state != '') & (df.reporting_unit != '')].drop_duplicates()
            if not df.empty:
                return df
    counties = 'Androscoggin,Aroostook,Cumberland,Franklin,Hancock,Kennebec,Knox,Lincoln,Oxford,Penobscot,Piscataquis,Sagadahoc,Somerset,Waldo,Washington,York'.split(',')
    return pd.DataFrame({'state':'ME','reporting_unit':counties})

def to_pdf(file):
    raw = file.getvalue()
    if file.name.lower().endswith('.pdf'):
        return raw
    with Image.open(io.BytesIO(raw)) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        out = io.BytesIO()
        image.save(out, format='PDF', resolution=200)
        return out.getvalue()

def table(reports):
    if not reports:
        st.info('No reports received yet.')
        return
    cols = {'state':'State','reporting_unit':'Reporting unit','filename':'Document','uploaded_by':'Uploaded by','status':'Status','assigned_to':'Operator','uploaded_at':'Received (UTC)'}
    st.dataframe(pd.DataFrame(reports)[list(cols)].rename(columns=cols), hide_index=True, use_container_width=True)

# One continuous header with native profile control.
with st.container(key="masthead"):
    head, account = st.columns([5, 1], vertical_alignment="center")
    with head:
        st.markdown('<div class="ap-header"><span class="ap-logo">AP</span><span class="app-name">Vote Extract Assistant</span><span class="pilot">Pilot</span></div>', unsafe_allow_html=True)
    with account:
        with st.popover("Profile", use_container_width=True):
            username = st.text_input("Demo name", value="Michaela").strip()
            role = st.selectbox("Demo role", ["Stringer", "Operator", "Supervisor"])
            st.caption("Test profile only; not authentication.")

allowed = ['Upload','My Uploads'] if role == 'Stringer' else ['Upload','Results Queue','My Reviews','Report History','Review']
if st.session_state.page not in allowed:
    navigate('Upload')
nav = [p for p in allowed if p != 'Review']
# Only render a compact text-style navigation control. Review has its own back button.
if st.session_state.page != 'Review':
    current = st.session_state.page
    choice = st.radio('Navigation', nav, index=nav.index(current), horizontal=True, label_visibility='collapsed', key=f'nav_{role}_{current}')
    if choice != current:
        navigate(choice)
        st.rerun()

if st.session_state.page == 'Upload':
    workflow(1)
    if 'upload_success' in st.session_state:
        st.success(st.session_state.pop('upload_success'))
    if 'duplicate_notice' in st.session_state:
        st.warning(st.session_state.pop('duplicate_notice'))
    df = roster()
    with st.container(border=True):
        a,b = st.columns(2)
        with a:
            state = st.selectbox('State', sorted(df.state.unique()))
        with b:
            ru = st.selectbox('Reporting unit (county)', sorted(df[df.state == state].reporting_unit.unique()), index=None, placeholder='Search or select county', key=f'ru_{state}')
        st.caption('Demonstration roster. County selection does not establish the geographic scope of the source votes.')
    with st.container(border=True):
        st.subheader('Upload unofficial results')
        key = f'{state}_{ru}_{st.session_state.upload_version}'
        method = st.radio('Upload method',['Upload PDF or photo','Take a photo'], horizontal=True, label_visibility='collapsed', key=f'method_{key}')
        if method == 'Take a photo':
            source = st.camera_input('Photograph the clerk report', key=f'camera_{key}')
        else:
            source = st.file_uploader('Choose or drop your clerk report', type=['pdf','jpg','jpeg','png'], key=f'file_{key}')
        form_type = st.selectbox('Report format',['Unknown / not specified','AP clerk report','Non-AP clerk report','Official results report'])
        if source is not None:
            try:
                pdf = to_pdf(source)
                count = get_page_count(pdf)
                st.caption(f'{source.name} · {count} page(s)')
                with st.expander('Preview source document', expanded=True):
                    p = st.number_input('Page',1,count,1,key=f'preview_{key}')
                    st.image(render_pdf(pdf,page_number=p-1),use_container_width=True)
                import hashlib
                digest = hashlib.sha256(source.getvalue()).hexdigest()
                confirmed = st.checkbox('I confirm this is the correct source document for the selected county.',key=f'confirm_{key}_{digest}')
                if st.button('Send for extraction',type='primary',disabled=not (ru and username and confirmed),key=f'send_{key}'):
                    rid = find_duplicate(state, ru, digest)
                    created = False
                    if rid is None:
                        with st.spinner('Extracting and saving report…'):
                            text = extract_document(pdf,use_ocr=False)
                            rid, created = save_report(state=state,reporting_unit=ru,uploaded_by=username,filename=source.name,file_bytes=pdf,form_type=form_type,extracted_text=text,source_hash=digest)
                    st.session_state.selected_report = rid
                    st.session_state.upload_version += 1
                    if created:
                        st.session_state.upload_success = 'Report received. It is available in the operator queue.'
                    else:
                        st.session_state.duplicate_notice = 'Report already received for this county. No duplicate was saved.'
                    st.rerun()
            except Exception as exc:
                st.error(f'Unable to process document: {exc}')
    if ru:
        with st.expander('Report history'):
            table([r for r in get_reports() if r['state']==state and r['reporting_unit']==ru and (role!='Stringer' or r['uploaded_by']==username)])

elif st.session_state.page == 'Review':
    report = get_report(st.session_state.selected_report)
    st.button('← Results queue',on_click=navigate,args=('Results Queue',))
    if not report:
        st.error('Report not found.')
    else:
        workflow(4 if report["status"] == "Verified" else 3)
        st.subheader(f"{report['reporting_unit']}, {report['state']}")
        if report['status'] == 'Verified':
            st.success('Report marked verified by operator.')
            if role in ('Operator', 'Supervisor') and username and (role == 'Supervisor' or report['assigned_to'] == username):
                if st.button('Reopen report'):
                    if reopen_report(report['id'], username):
                        st.session_state.pop(f"confirm_all_{report['id']}", None)
                        st.rerun()
                    else:
                        st.error('Report could not be reopened.')
        else:
            st.info('Human review required.')
        if report['status']=='Needs verification' and username:
            if st.button('Claim report',type='primary'):
                if claim_report(report['id'],username):
                    st.rerun()
                else:
                    st.warning('Report already claimed. Refresh the queue.')
        st.caption(f"Uploaded by {report['uploaded_by']} · Assigned to {report['assigned_to'] or 'Unassigned'} · {report['status']}")
        text = report['extracted_text'] or ''
        retry = st.button('Retry handwriting extraction', key=f"retry_{report['id']}", disabled=report['status'] in ('Verified','Archived'))
        progress_bar = st.empty()
        def update_progress(done,total):
            progress_bar.progress(done/total, text=f'Local recognition: {done} of {total} scanned pages complete')
        try:
            rows, issues, vision_used = hybrid_results(report, update_progress, retry)
        except Exception as exc:
            rows, issues, vision_used = [], [str(exc)], True
        progress_bar.empty()
        details = list(issues)
        counties = {str(r.get('County') or '').lower().removesuffix(' county').strip() for r in rows}
        counties -= {'', 'unknown', 'none', 'nan', 'unreadable'}
        expected = report['reporting_unit'].lower().removesuffix(' county').strip()
        mismatch = any(c != expected for c in counties)
        if vision_used:
            details.append('Experimental handwriting output; final verification is disabled.')
        if mismatch:
            st.error('County mismatch detected. Do not combine results.')
        elif not rows:
            st.error('No results extracted. Retry extraction or review the source.')
        elif issues or vision_used:
            st.warning('Partial or experimental extraction — review required.')
        if details:
            with st.expander('Extraction details'):
                for detail in details:
                    st.write(detail)
        groups = list(pd.DataFrame(rows).groupby(['Municipality','Page','Race'], sort=False)) if rows else []
        left,right = st.columns([1,1.2])
        # Render the selector first so the left preview uses the current race.
        with right:
            st.subheader('Verify Extracted Results')
            selected_race = None
            if groups:
                selected_race = st.selectbox('Select race', list(range(len(groups))),
                    format_func=lambda i: f'{groups[i][0][2]} — {groups[i][0][0]} · Page {groups[i][0][1]}',
                    key=f"race_select_{report['id']}")
        source_page = int(groups[selected_race][0][1]) if selected_race is not None else 1
        with left:
            with st.container(border=True):
                st.subheader('Original source document')
                st.caption(report['filename'])
                try:
                    pdf = Path(report['filepath']).read_bytes()
                    count = get_page_count(pdf)
                    a,b = st.columns(2)
                    with a:
                        p = st.number_input('Page',1,count,min(source_page,count),key=f"page_{report['id']}_{selected_race}_{source_page}")
                    with b:
                        zoom = st.selectbox('Resolution',[1.5,2.0,3.0,4.0],index=1)
                    st.image(render_pdf(pdf,page_number=p-1,zoom=zoom),use_container_width=True)
                except Exception as exc:
                    st.error(f'Source unavailable: {exc}')
        with right:
            with st.container(border=True):
                st.caption('Compare each extracted row with the original source.')
                st.caption('Review every source page for missing or misaligned rows.')
                if rows:
                    df = pd.DataFrame(rows)
                    totals = df.groupby(['Municipality','Page','Race'], sort=False)['Votes'].sum()
                    differences = [f'{municipality}, page {page}: race totals differ; check scope and missing rows.' for (municipality, page), group_totals in totals.groupby(level=[0,1]) if len(group_totals) > 1 and group_totals.nunique() > 1]
                    if differences:
                        with st.expander('Race total checks'):
                            for detail in differences:
                                st.write(detail)
                    st.caption(f"{len(df)} extracted rows (not a completeness check)")
                    for i, ((municipality, page, race), group) in enumerate(groups):
                        if i != selected_race:
                            continue
                        with st.container(border=True):
                            st.caption(f'{municipality} · Source page {page}' + (f" · {group.iloc[0]['County']}" if 'County' in group else ''))
                            display = group[['Candidate','Votes']].reset_index(drop=True)
                            st.dataframe(display, hide_index=True, use_container_width=True)
                            blank = group['Candidate'].str.upper().eq('BLANK')
                            blank_label = f"{group.loc[blank,'Votes'].sum():,}" if blank.any() else "Not extracted"
                            if group['Votes'].isna().any():
                                st.warning('Unreadable vote values present; totals withheld.')
                            else:
                                st.caption(f"Extracted candidate votes: {group.loc[~blank,'Votes'].sum():,} · Blank: {blank_label}")
                            if not blank.any():
                                st.caption('Blank row not extracted; check whether present in source.')
                            if blank.sum() > 1:
                                st.warning('Multiple blank rows detected. Check race boundaries.')
                else:
                    st.info('No structured rows found. Scanned or handwritten forms need a separate recognition method.')
                with st.expander('View raw extraction'):
                    st.code(text, language=None)
                if report['status'] == 'Verified':
                    st.success('Verification complete')
                    st.caption(f"Verified by {report.get('verified_by') or 'Unknown'} · {report.get('verified_at') or ''}")
                elif report['status'] == 'In review' and report['assigned_to'] == username and username and role in ('Operator', 'Supervisor'):
                    st.caption('Review every race and source page, not just the selected race. Do not approve missing, incorrect or misassigned results.')
                    confirmed = st.checkbox('I compared all extracted races, candidates and vote totals against every source page and confirmed the extraction is complete and accurate.', key=f"confirm_all_{report['id']}")
                    if st.button('Mark as verified', type='primary', disabled=not (confirmed and rows and not vision_used and not issues and not mismatch and all(r["Votes"] is not None for r in rows)), key=f"verify_{report['id']}"):
                        if verify_report(report['id'], username, 'Operator confirmed all source pages and extracted results.'):
                            st.rerun()
                        else:
                            st.error('Unable to update report. Refresh and check the assignment.')
                else:
                    st.info('Claim this report as an operator before verifying.')
                st.caption('No votes are entered or submitted here.')
else:
    page = st.session_state.page
    st.subheader(page)
    reports = get_reports()
    if page == 'My Uploads':
        reports = [r for r in reports if r['uploaded_by']==username]
    elif page == 'My Reviews':
        reports = [r for r in reports if r['assigned_to']==username]
    elif page == 'Results Queue':
        reports = [r for r in reports if r['status'] not in ('Verified','Archived')]
    a,b = st.columns([3,1])
    with a:
        search = st.text_input('Search reporting units',placeholder='County name…')
    with b:
        status = st.selectbox('Status',['All','Needs verification','In review','Verified','Archived'])
    reports = [r for r in reports if search.lower() in r['reporting_unit'].lower() and (status=='All' or r['status']==status)]
    table(reports)
    if role != 'Stringer' and reports:
        options = {r['id']:f"{r['reporting_unit']}, {r['state']} — {r['filename']} · {r['uploaded_at']}" for r in reports}
        selected = st.selectbox('Select report',list(options),format_func=options.get)
        st.button('Open report',type='primary',on_click=navigate,args=('Review',selected))
        if role == 'Supervisor' and username and next(r for r in reports if r['id']==selected)['status']=='Needs verification':
            if st.checkbox('Confirm archive selected report', key=f'archive_confirm_{selected}'):
                if st.button('Archive report'):
                    if archive_report(selected, username):
                        st.rerun()
                    else:
                        st.error('Report could not be archived.')
    if st.button('Refresh reports'):
        st.rerun()

st.divider()
st.caption('Development prototype · Upload, extract and review only. All vote entry and submission remain in 1848.')

