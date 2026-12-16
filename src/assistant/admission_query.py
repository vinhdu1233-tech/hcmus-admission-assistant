"""Structured admission queries. Facts come only from the curated SQLite rows."""
import re
import unicodedata

def fold(s):
    s=''.join(c for c in unicodedata.normalize('NFD',s.lower()) if unicodedata.category(c)!='Mn').replace('đ','d')
    return re.sub(r'[^a-z0-9_]+',' ',s).strip()

def combinations(message):
    return list(dict.fromkeys(re.findall(r'(?<![A-Za-z0-9_])([A-Za-z]\d{2})(?![A-Za-z0-9_])',message.upper())))

def has(s,phrase):
    return (' '+phrase+' ') in (' '+s+' ')

# Aliases map to actual published groups; no new admissions codes.
ALIASES={
    'cntt':'cong nghe thong tin','khmt':'khoa hoc may tinh',
    'computer science':'khoa hoc may tinh','information technology':'cong nghe thong tin',
    'data science':'khoa hoc du lieu','software engineering':'ky thuat phan mem',
    'artificial intelligence':'tri tue nhan tao','httt':'he thong thong tin',
    'ktpm':'ky thuat phan mem','kh du lieu':'khoa hoc du lieu',
}
def normalize_aliases(s):
    s=fold(s)
    for a,b in ALIASES.items():
        s=re.sub(r'\b'+re.escape(a)+r'\b',b,s)
    return s

def resolve_programs(message,rows):
    """Longest non-overlapping name spans, exact codes, and explicit variants.
    A name can resolve to a published group and a separate program; never pick
    an arbitrary first result when the user asks a singular question.
    """
    s=normalize_aliases(message)
    # Published Ministry codes use KD/NN/TT; preserve internal database identifiers.
    aliases={r['code'].lower().replace('_dkd','kd').replace('_nn','nn').replace('_tt','tt'):r['code'].lower() for r in rows}
    s=re.sub(r'\b\d{5}[a-z0-9]\d(?:kd|nn|tt)\b',lambda m:aliases.get(m[0],m[0]),s)
    codes=re.findall(r'\b\d{5}[a-z0-9]\d(?:_[a-z0-9]+|kd|nn|tt)?\b',s)
    if codes:
        selected=[r for r in rows if r['code'].lower() in codes]
        # Any unknown code must not disappear from a multi-code request.
        if {r['code'].lower() for r in selected}!=set(codes):return [],True
        without_codes=re.sub(r'\b\d{5}[a-z0-9]\d(?:_[a-z0-9]+|kd|nn|tt)?\b',' ',s)
        named,_=resolve_programs(without_codes,rows)
        if named and not set(codes)<={r['code'].lower() for r in named}:return [],True
        return selected,True
    explicit_advanced=has(s,'tien tien')
    explicit_english=has(s,'tang cuong tieng anh')
    unsupported_variant=has(s,'chat luong cao') or has(s,'lien ket quoc te')
    matches=[]
    for row in rows:
        name=fold(row['name'])
        # Remove CT labels from published group names.
        clean=re.sub(r'\bct \d+\b','',name)
        clean=' '.join(clean.split())
        terms={clean}
        if '(' in row['name']:
            terms.add(fold(row['name'].split('(')[0]))
        if row['code'].endswith('_NN'):
            # The verified group name itself lists its component disciplines.
            raw=re.sub(r'\(CT:\s*\d+\)','',row['name'],flags=re.I)
            for piece in re.split(r'[,()]',raw):
                part=fold(piece)
                if part.startswith('nhom nganh '):part=part[11:]
                if len(part)>3:terms.add(part)
            if row['code']=='7480201_NN':terms.update(('cong nghe thong tin','may tinh','khoa hoc may tinh','ky thuat phan mem','he thong thong tin'))
        for term in terms:
            if not term or len(term)<4:continue
            for m in re.finditer(r'(?<![a-z0-9_])'+re.escape(term)+r'(?![a-z0-9_])',s):
                matches.append((m.start(),m.end(),row))
    # Discard shorter names contained in a longer match (Sinh hoc inside Cong nghe Sinh hoc).
    kept=[m for m in matches if not any(a<=m[0] and b>=m[1] and b-a>m[1]-m[0] for a,b,_ in matches)]
    selected={x[2]['code']:x[2] for x in kept}
    if not matches and any(has(s,t) for t in ('chuong trinh nao','nhung chuong trinh','nhung nganh nao','co nhung nganh','danh sach','cac chuong trinh')):
        if explicit_advanced:selected={r['code']:r for r in rows if r['code'].endswith('_TT')}
        elif explicit_english:selected={r['code']:r for r in rows if r['code'].endswith('_DKD')}
    if explicit_advanced: selected={k:v for k,v in selected.items() if k.endswith('_TT')}
    if explicit_english: selected={k:v for k,v in selected.items() if k.endswith('_DKD')}
    if unsupported_variant:return [],True
    return list(selected.values()),bool(matches or explicit_advanced or explicit_english)

def count_request(s):
    return any(has(s,t) for t in ('bao nhieu nganh','so luong nganh','may nganh','dem so nganh','how many programs','how many majors'))

def query_operation(message,rows,known_combinations):
    s=normalize_aliases(message)
    combos=combinations(message)
    names,explicit=resolve_programs(message,rows)
    def out(answer,status='answered',selected=()):
        sources=[]
        for row in selected:
            if not any(x['url']==row['source_url'] for x in sources):
                sources.append(dict(title=row['source_title'],url=row['source_url'],admission_year=2026))
        return answer,status,sources,list(r['code'] for r in selected)
    if len(combos)>1:
        # Only intersect on an explicit "cả X và Y" list/count request.
        # Keep ambiguity handling for alternatives, comparisons and named programs.
        if (len(combos)==2 and not names and not explicit
                and (has(s,'nganh nao') or count_request(s))
                and not re.search(r'\b(khong|hoac|hay|tru|ngoai|chi|so sanh)\b',s)
                and re.search(r'\bca (?:hai )?(?:to hop )?[a-z]\d{2} va (?:to hop )?[a-z]\d{2}\b',s)):
            unknown=[code for code in combos if code not in known_combinations]
            if unknown:
                return out(f'Chưa có dữ liệu xác minh về tổ hợp {unknown[0]} năm 2026.',
                           'insufficient_evidence')
            selected=[r for r in rows if set(combos).issubset(
                part.strip() for part in (r.get('combinations') or '').split(','))]
            both=' và '.join(combos)
            if not selected:
                return out(f'Chưa tìm thấy ngành xét cả {both} trong dữ liệu năm 2026.',
                           'insufficient_evidence')
            prefix=f'Có {len(selected)} ngành/nhóm ngành xét cả {both} năm 2026.'
            if count_request(s):
                return out(prefix,selected=selected)
            lines='\n'.join(f"• {r['name']} ({r['code']})" for r in selected)
            return out(prefix+'\n'+lines,selected=selected)
        return out('Bạn muốn tìm theo tổ hợp nào? Vui lòng nhập một mã tổ hợp (ví dụ A01).','clarification_needed')
    if combos and combos[0] not in known_combinations:
        return out(f'Chưa có dữ liệu xác minh về tổ hợp {combos[0]} trong bộ tuyển sinh 2026. Bạn kiểm tra lại mã tổ hợp nhé.','insufficient_evidence')
    if explicit and not names:
        return out('Chưa tìm thấy mã ngành/chương trình phù hợp hoặc tên và mã bạn nhập không khớp. Hãy kiểm tra tên/mã xét tuyển hoặc chọn chương trình cụ thể nhé.','insufficient_evidence')
    if not names and has(s,'to hop') and not combos:
        return out('Bạn muốn tra tổ hợp nào hoặc tổ hợp của ngành nào? Ví dụ A01, hoặc nhập tên/mã ngành bạn muốn hỏi.','clarification_needed')
    if not names:
        # A named but unsupported major must not turn into a generic list.
        if re.search(r'\b(?:nganh|ma nganh)\s+(?:an toan thong tin|ke toan|marketing|luat|y khoa|quan tri kinh doanh)\b',s) or any(has(s,t) for t in ('ma nganh cua','ma xet tuyen cua','nganh nay','nganh do')):
            return out('Chưa tìm thấy ngành này trong dữ liệu tuyển sinh HCMUS đã xác minh.','insufficient_evidence')
        return None
    if count_request(s) and combos:
        # Count/list requests with a subject are constrained to the named records.
        chosen=[x for x in names if combos[0] in (x.get('combinations') or '').split(', ')]
        return out(f'Có {len(chosen)} ngành/nhóm ngành phù hợp trong dữ liệu năm 2026.',selected=names)
    if combos:
        combo=combos[0]
        lines=[]
        for row in names:
            yes=combo in (row.get('combinations') or '').split(', ')
            lines.append(f"• {'Có' if yes else 'Không'} — {row['name']} ({row['code']}) {'có' if yes else 'không có'} tổ hợp {combo} trong dữ liệu 2026.")
        return out('\n'.join(lines),selected=names)
    if has(s,'to hop') or has(s,'xet khoi'):
        return out('Tổ hợp xét tuyển năm 2026:\n'+'\n'.join(f"• {row['name']} ({row['code']}): {row['combinations'] or 'Chưa có dữ liệu'}" for row in names),selected=names)
    if any(has(s,t) for t in ('hoc gi','hoc nhung gi','dao tao gi','so sanh','khac nhau','la gi','noi dung hoc')):
        answer,status,sources,codes=out('Thông tin ngành để tham khảo:\n'+'\n'.join(f"• {row['name']} ({row['code']}): {row.get('official_profile') or 'Chưa có mô tả chương trình đã xác minh.'}" for row in names),selected=names)
        for row in names:
            url=row.get('profile_source_url')
            if url and not any(x['url']==url for x in sources):sources.append(dict(title='Giới thiệu ngành '+row['name'],url=url,admission_year=2026))
        return answer,status,sources,codes
    if has(s,'chi tieu'):
        return out('Chỉ tiêu công bố năm 2026:\n'+'\n'.join(f"• {row['name']} ({row['code']}): {row['quota'] if row['quota'] is not None else 'Chưa có dữ liệu'}" for row in names),selected=names)
    return out('Thông tin mã xét tuyển năm 2026:\n'+'\n'.join(f"• {row['name']} ({row['code']})" for row in names)+'\nMã nhóm ngành không đồng nghĩa mỗi chuyên ngành trong nhóm có mã tuyển riêng.',selected=names)
