"""Intent router: verified SQLite lookup + optional retrieved-evidence AI for major exploration."""
from __future__ import annotations
import json
import re
import unicodedata
from src.database.db import search_majors, all_majors, get_methods, count_majors
from src.assistant.retrieval import retrieve_majors
from src.assistant.ai import explain_with_ai
from src.assistant.admission_query import combinations, count_request, query_operation, normalize_aliases, has
from src.assistant.local_nlu import semantic_intent
from src.assistant.knowledge import knowledge_answer, facet
from src.assistant.conversation_engine import natural_response, compound_answer, constrained_recommendation, recommendation_constraints

PORTAL = 'https://tuyensinh.hcmus.edu.vn/'
PUBLISHED_2026_PROGRAM_COUNT = 39
COMBINATIONS = ('A00','A01','A02','A03','A04','A07','B00','B03','B08','C01','C02','C04',
                'D01','D07','D10','X06','X10','X11','X12','X14','X15','X16','X26')
INTEREST_GROUPS = {
  'lap trinh': ('lập trình','phần mềm','máy tính','dữ liệu','trí tuệ nhân tạo'),
  'code': ('lập trình','phần mềm','máy tính'),
  'cong nghe thong tin': ('công nghệ thông tin','máy tính','phần mềm'),
  'toan': ('toán','phân tích','thống kê','dữ liệu'),
  'du lieu': ('dữ liệu','thống kê','phân tích'),
  'ai': ('trí tuệ nhân tạo','ai','dữ liệu'),
  'tri tue nhan tao': ('trí tuệ nhân tạo','ai','dữ liệu'),
  'sinh': ('sinh học','công nghệ sinh học'),
  'hoa': ('hóa học',),
  'vat ly': ('vật lý','điện tử','bán dẫn'),
  'dien tu': ('điện tử','vi mạch','bán dẫn'),
  'moi truong': ('môi trường',),
}

def normalized(s:str)->str:
    x=''.join(c for c in unicodedata.normalize('NFD',s.lower()) if unicodedata.category(c)!='Mn')
    return x.replace('đ','d')

def detect_intent(message:str)->str:
    s=normalize_aliases(message)
    if any(has(s,t) for t in ('dam bao','bao dam','cam ket','chac chan')) and any(has(s,t) for t in ('dau','trung tuyen','do','viec lam','luong')):return 'unsupported_fact'
    if recommendation_constraints(message):return 'major_exploration'
    if any(has(s,t) for t in ('hoc phi','hocphi','chi phi hoc','bao nhieu tien')):return 'tuition_lookup'
    if facet(message) in ('cutoff','scholarship','career','curriculum') and not any(has(s,t) for t in ('so thich','nen chon','goi y nganh','phu hop','nen hoc')):return 'knowledge_lookup'
    if any(has(s,t) for t in ('diem chuan','diem san','co hoi dau','co hoi trung tuyen','hoc bong','ky tuc xa','ma truong','dia chi','lien he','luong cao','luong bao nhieu','chung chi ielts','uu tien chung chi','chung chi ngoai ngu','mon nao','mon gi','gom nhung mon','thuoc khoa','chuyen nganh nao','hoc bang tieng anh','hoc may nam','dieu kien trung tuyen','diem uu tien','ty le trung tuyen','luong sau tot nghiep','cam ket viec lam','hoc bong','chuong trinh lien ket quoc te')):return 'unsupported_fact'
    if any(has(s,t) for t in ('phuong thuc','xet tuyen bang','hinh thuc xet tuyen','xet hoc ba','xet tuyen thang','xet diem thi','dgnl','danh gia nang luc','xet hoc ba','xet thang')):return 'admission_methods'
    if any(has(s,t) for t in ('so thich','em thich','toi thich','minh thich','chi thich','nen chon','nen hoc','goi y nganh','phu hop','muon hoc ve','dam me','quan tam den','muon lam','muon nghien cuu','muon xay dung','muon tim nganh','gioi toan','thich lam','thich nghien cuu','i like','interested in')) and not combinations(message):return 'major_exploration'
    if combinations(message) or has(s,'to hop') or has(s,'xet khoi'):return 'major_filter'
    if any(has(s,t) for t in ('checklist','giay to','ho so','deadline','lich tuyen sinh','han cuoi','nhac lich','nhap hoc','lich ca nhan','thong bao cua toi','nhac toi','nhac em')):return 'planning'
    if any(has(s,t) for t in ('nganh','tuyen sinh','ma nganh','chi tieu','cong nghe thong tin','khoa hoc may tinh','tri tue nhan tao','khoa hoc du lieu','he thong thong tin','ky thuat phan mem','computer science','chuong trinh tien tien','tang cuong tieng anh')) or re.search(r'\b\d{5}[a-z0-9]\d(?:_[a-z0-9]+)?\b',s):return 'admission_lookup'
    if has(s,'nam nhat') or has(s,'chuan bi'):return 'study_guidance'
    return 'unknown'

def response(answer:str,intent:str,status:str='answered',sources:list|None=None)->dict:
    return {'answer':answer,'intent':intent,'status':status,'sources':sources or []}

def coverage_note(year:int)->str:
    """Describe actual SQLite coverage, never a hard-coded 13/39."""
    loaded=count_majors(year)
    target=PUBLISHED_2026_PROGRAM_COUNT
    if loaded < target:
        return f'Database hiện có {loaded}/{target} ngành/nhóm ngành năm {year}. Danh sách chưa đầy đủ.'
    if loaded == target:
        return f'Database hiện có {loaded}/{target} ngành/nhóm ngành năm {year} theo bộ dữ liệu đã nhập.'
    return f'Database có {loaded} bản ghi, vượt {target} ngành/nhóm ngành công bố; cần kiểm tra dữ liệu trùng hoặc sai phạm vi.'

def extract_year(message:str,request_year:int|None)->tuple[int|None,str|None]:
    matches={int(x) for x in re.findall(r'(?<!\d)20\d{2}(?!\d)',message)}
    if len(matches)>1:return None,'Bạn đang nhắc đến nhiều năm. Vui lòng chọn một năm tuyển sinh.'
    embedded=next(iter(matches),None)
    if request_year is not None and embedded is not None and request_year!=embedded:
        return None,'Năm trong câu hỏi khác với năm được chọn. Bạn muốn tra cứu năm nào?'
    return request_year if request_year is not None else embedded, None

def route(message:str,year:int|None,*,focus_query:str|None=None,
          candidates_override:list[dict]|None=None)->dict:
    intent=detect_intent(message)
    y,error=extract_year(message,year)
    if error:return response(error,intent,'clarification_needed')
    clean=normalized(message)
    if re.search(r'api\s*key|password|secret|token|mat khau',clean):
        return response('Mình không thể cung cấp API key, mật khẩu hay dữ liệu riêng tư.', 'unknown')
    if intent=='unsupported_fact' and any(has(normalize_aliases(message),t) for t in ('dam bao','bao dam','cam ket','chac chan')):
        return response('Mình không thể bảo đảm kết quả trúng tuyển, việc làm hay mức lương. Hãy đối chiếu dữ liệu và điều kiện chính thức tại '+PORTAL,intent,'insufficient_evidence')
    if focus_query is None and candidates_override is None:
        combined=constrained_recommendation(message,y) or compound_answer(message,y)
        if combined is not None:return combined
    if intent=='unknown' and clean.strip(' !?.') in ('xin chao','chao','chao ban','hello','hi','hey','hi ban','hello ban','chao buoi sang','chao buoi toi','ban la ai','ban co the giup gi cho toi','cam on','cam on ban','tam biet'):
        fallback='Chào bạn! Mình là HCMUS Guide, hỗ trợ tra cứu tuyển sinh, khám phá ngành và lập kế hoạch. Bạn muốn tìm hiểu điều gì?' if not any(x in clean for x in ('cam on','tam biet')) else 'Rất vui được hỗ trợ bạn. Chúc bạn chuẩn bị tuyển sinh thật tốt!'
        return response(natural_response(message) or fallback,intent)
    if intent=='unknown':
        conversational=natural_response(message)
        if conversational:return response(conversational,'conversation')
        intent=semantic_intent(message)
    if facet(message) and intent!='major_exploration':
        fact=knowledge_answer(message,y)
        if fact is not None:return fact
    if intent=='unsupported_fact':
        return response('Mình chưa có dữ liệu được xác minh cho thông tin cụ thể này. Bạn có thể đối chiếu thông báo chính thức của HCMUS tại '+PORTAL,intent,'insufficient_evidence')
    if intent=='planning':
        return response('Bạn có thể mở Checklist hoặc Lịch tuyển sinh để xem kế hoạch và mốc đã xác minh. Mình chưa có đủ thông tin để xác nhận yêu cầu cụ thể này.',intent,'clarification_needed')
    if intent=='study_guidance':
        return response(natural_response(message) or 'Bạn có thể ôn kiến thức nền tảng, luyện tự học và đọc chương trình đào tạo. Đây là lời khuyên chung, không phải chính sách HCMUS.',intent)
    if intent=='tuition_lookup':
        if y is None:
            return response('Bạn muốn hỏi học phí của năm tuyển sinh hoặc năm học nào?',intent,'clarification_needed')
        return response('Chưa có dữ liệu học phí đã chuẩn hóa cho câu hỏi này. Vui lòng kiểm tra thông báo chính thức của HCMUS.',intent,'insufficient_evidence')
    if intent in ('major_filter','admission_lookup','admission_methods','major_exploration') and y is None:
        return response('Bạn muốn tra cứu hoặc khám phá ngành học của năm tuyển sinh nào? Hiện bộ dữ liệu đã xác minh có năm 2026.',intent,'clarification_needed')
    if y is not None and y!=2026:
        return response(f'Database MVP hiện chỉ có dữ liệu tuyển sinh năm 2026, chưa có bảng ngành được xác minh cho {y}.',intent,'insufficient_evidence')
    if intent=='admission_methods':
        methods=get_methods(y)
        specific=re.findall(r'\b(?:phuong thuc|method)\s+(1a|1b|2)\b',normalize_aliases(message))
        if specific:methods=[m for m in methods if m['code']==specific[0]]
        if not methods:return response('Chưa có phương thức được xác minh trong database.',intent,'insufficient_evidence')
        text='Các phương thức xét tuyển HCMUS 2026 (tóm tắt):\n'+'\n'.join(f"• {r['code']}: {r['summary']}" for r in methods)
        return response(text+'\nĐây là phương thức cấp trường; cần đối chiếu điều kiện của ngành và đối tượng cụ thể trong thông báo chính thức.',intent,sources=[{'title':'Thông báo phương thức '+r['code']+' – HCMUS','url':r['source_url'],'admission_year':y} for r in methods])
    if intent=='major_exploration':
        candidates=(candidates_override if candidates_override is not None else
                    retrieve_majors(focus_query or message,y,limit=5))
        if not candidates:
            return response(
                'Bạn đang quan tâm môn học hoặc hoạt động nào (ví dụ: lập trình, dữ liệu, vật lý, sinh học)? '
                'Mình cần thêm một sở thích để tìm ngành trong dữ liệu HCMUS.',
                intent,'clarification_needed')
        explanations=explain_with_ai(message,candidates)
        if explanations:
            chosen=[r for r in candidates if r['code'] in explanations][:3]
            lines='\n'.join(
                f"• {r['name']} ({r['code']}): {explanations[r['code']]}"
                for r in chosen)
            intro=('Dựa trên hướng bạn vừa chọn, đây là những ngành đáng tìm hiểu:'
                   if focus_query else 'Dựa trên sở thích bạn chia sẻ, đây là các hướng ngành đáng tìm hiểu:')
        else:
            chosen=candidates[:3]
            lines='\n'.join(
                f"• {r['name']} ({r['code']}): "
                +(r['official_profile'] if r.get('official_profile') else
                  'Tên ngành và các từ khóa liên quan gợi ý đây có thể là lựa chọn để bạn tìm hiểu thêm.')
                for r in chosen)
            intro=('Gợi ý theo hướng bạn vừa chọn từ dữ liệu HCMUS '
                   '(AI chưa cấu hình hoặc tạm không khả dụng):'
                   if focus_query else 'Gợi ý từ dữ liệu truy xuất (AI chưa cấu hình hoặc tạm không khả dụng):')
        sources=[]
        for row in chosen:
            urls=[(row['source_url'],row['source_title'])]
            if row.get('official_profile') and row.get('profile_source_url'):
                urls.insert(0,(row['profile_source_url'],'Giới thiệu chương trình '+row['name']+' – HCMUS'))
            for url,title in urls:
                if not any(s['url']==url for s in sources):
                    sources.append({'title':title,'url':url,'admission_year':y})
        if focus_query:
            followup='Bạn có thể chọn hướng khác để so sánh, hoặc đặt câu hỏi tuyển sinh tiếp theo.'
        elif any(word in clean for word in ('lap trinh','python','code','toan','du lieu')):
            followup='Bạn thích hơn việc xây dựng ứng dụng, giải bài toán thuật toán hay phân tích dữ liệu?'
        else:
            followup='Bạn thích hoạt động nào nhất trong lĩnh vực này để mình gợi ý sát hơn?'
        notice=('Đây là gợi ý tham khảo, không phải đánh giá năng lực hay kết luận trúng tuyển. '
                'Chỉ những ngành có liên kết giới thiệu riêng mới có mô tả chương trình đã đối chiếu; '
                'các ngành khác dùng tên ngành và từ khóa do nhóm biên soạn.')
        result=response(
            intro+'\n'+lines+'\n'+followup+'\n'+notice+'\n'+coverage_note(y),
            intent,sources=sources)
        # Internal-only dialogue metadata; the public ChatResponse schema drops it.
        # Avoid reconstructing recommendations when the LLM changes selection.
        result["_recommended_codes"]=tuple(r["code"] for r in chosen)
        result["_recommended_names"]=tuple(r["name"] for r in chosen)
        result["_followup_prompt"]=followup
        return result
    if intent in ('major_filter','admission_lookup'):
        structured=query_operation(message,all_majors(y),COMBINATIONS)
        if structured is not None:
            answer,status,sources,codes=structured
            result=response(answer,intent,status,sources)
            if status=='answered' and codes:result['_lookup_codes']=tuple(codes)
            return result
        found=combinations(message)
        if len(found)>1:return response('Bạn muốn tìm theo tổ hợp nào? Vui lòng nhập một mã tổ hợp (ví dụ A01).',intent,'clarification_needed')
        combination=found[0] if found else None
        rows=search_majors(y,combination,limit=50)
        if not rows:
            return response('Không tìm thấy kết quả trong bộ dữ liệu MVP hiện tại. Điều này KHÔNG có nghĩa là HCMUS không tuyển ngành đó.',intent,'insufficient_evidence')
        lines='\n'.join(f"• {r['name']} ({r['code']})" for r in rows)
        prefix=f'Các ngành/nhóm ngành được ghi nhận có tổ hợp {combination} năm 2026' if combination else 'Các ngành/nhóm ngành trong bộ dữ liệu MVP năm 2026'
        count_prefix=f'Có {len(rows)} ngành/nhóm ngành trong dữ liệu năm {y}.\n' if count_request(normalize_aliases(message)) else ''
        if count_prefix and combination:
            return response(f'Có {len(rows)} ngành/nhóm ngành xét tổ hợp {combination} năm {y} trong bộ dữ liệu đã xác minh.',intent,sources=[{'title':rows[0]['source_title'],'url':rows[0]['source_url'],'admission_year':y}])
        return response(f'{count_prefix}{prefix}:\n{lines}\n{coverage_note(y)}',intent,sources=[{'title':rows[0]['source_title'],'url':rows[0]['source_url'],'admission_year':2026}])
    return response('Bạn có thể hỏi về tổ hợp A01 năm 2026, phương thức tuyển sinh 2026 hoặc sở thích ngành học.',intent,'clarification_needed')
