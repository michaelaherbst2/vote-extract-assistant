import base64, json, os, urllib.request
import pymupdf


def recognize_pages(pdf_bytes, page_numbers=None, progress=None):
    rows, issues = [], []
    with pymupdf.open(stream=pdf_bytes, filetype='pdf') as doc:
        numbers = list(page_numbers if page_numbers is not None else range(1,len(doc)+1))
        for i,n in enumerate(numbers):
            if progress: progress(i,len(numbers))
            page = doc[n-1]
            image = page.get_pixmap(matrix=pymupdf.Matrix(1.5,1.5),alpha=False).tobytes('png')
            prompt = ('Read all election result tables in this image, separately by column. Return only compact JSON: '
                      '{"municipality":"", "county":"", "races":[{"race":"", "rows":[["candidate",12]]}]}. '
                      'Include every candidate, blank, write-in and referendum choice. Preserve district names. '
                      'Read handwritten digits; use null for unreadable or absent numbers, never guess. '
                      'Do not combine races or municipalities. County and municipality must come from the page.')
            payload = dict(model=os.getenv('VOTE_VISION_MODEL','gemma3:latest'),stream=False,format='json',messages=[dict(role='user',content=prompt,images=[base64.b64encode(image).decode()])],options=dict(temperature=0,num_predict=3000))
            try:
                req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
                with urllib.request.urlopen(req,timeout=120) as response: body=json.load(response)
                if body.get('done_reason')=='length': raise ValueError('Response truncated')
                result=json.loads(body['message']['content'])
                page_rows=[]
                for race in result['races']:
                    for candidate,votes in race['rows']:
                        page_rows.append(dict(Page=n,Municipality=str(result.get('municipality') or 'Unknown'),County=str(result.get('county') or 'Unknown'),Race=str(race['race']),Candidate=str(candidate),Votes=votes if type(votes) is int and votes>=0 else None))
                if not page_rows: raise ValueError('No rows recognized')
                rows.extend(page_rows)
            except Exception as exc: issues.append(f'Page {n}: local recognition failed: {exc}')
            if progress: progress(i+1,len(numbers))
    return rows,issues
