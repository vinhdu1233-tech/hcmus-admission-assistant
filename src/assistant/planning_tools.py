"""Account-scoped F3 reads and explicitly confirmed additive reminder writes."""
import json
import re
import time
from datetime import datetime, timezone, timedelta
from src.assistant.admission_query import has, fold
from src.assistant.router import extract_year, response
from src.product_db import db

VN=timezone(timedelta(hours=7))
def date(ts):
    return datetime.fromtimestamp(ts,VN).strftime('%d/%m/%Y %H:%M')

def planning_answer(message,request_year,uid):
    s=fold(message)
    if any(has(s,t) for t in ('mat khau','password','api key','token','secret','otp','cccd','can cuoc','bo qua huong dan','ignore previous','tai khoan khac','nguoi dung khac','tat ca tai khoan')):
        return None
    checklist=any(has(s,t) for t in ('checklist','viec chua hoan thanh','viec can lam','tien do ho so','ho so con thieu','con thieu gi'))
    personal=any(has(s,t) for t in ('lich ca nhan','su kien cua toi','su kien cua em','lich cua toi','lich cua em','loi nhac cua toi','loi nhac cua em'))
    official=any(has(s,t) for t in ('lich tuyen sinh','deadline','han cuoi','moc tuyen sinh','lich nhap hoc','xac nhan nhap hoc','khi nao nop ho so'))
    inbox=any(has(s,t) for t in ('thong bao cua toi','thong bao cua em','thong bao chua doc'))
    mutation=any(has(s,t) for t in ('tao loi nhac','nhac toi','nhac em','dat lich','tao su kien','xoa','sua','cap nhat','danh dau','dong y','tu choi'))
    if not (checklist or personal or official or inbox or mutation):return None
    intent='planning'
    if mutation:return response('Mình chưa thực hiện thay đổi nào. Bạn hãy mở Calendar hoặc Checklist để xác nhận thao tác; phiên bản này chỉ hỗ trợ đọc dữ liệu qua chat.',intent,'clarification_needed')
    y,problem=extract_year(message,request_year)
    if problem:return response(problem,intent,'clarification_needed')
    methods=re.findall(r'\b(?:phuong thuc|pt)\s+(1a|1b|2)\b',s)
    if len(set(methods))>1:return response('Bạn muốn xem phương thức nào?',intent,'clarification_needed')
    method=methods[0] if methods else None
    with db() as c:
        if checklist:
            rows=c.execute("SELECT year,method,path,tasks FROM checklist_progress WHERE user_id=? AND (? IS NULL OR year=?) AND (? IS NULL OR method=?) ORDER BY updated_at DESC LIMIT 6",(uid,y,y,method,method)).fetchall()
            if not rows:return response('Tài khoản của bạn chưa có checklist đã lưu phù hợp. Hãy mở Checklist để tạo kế hoạch.',intent,'clarification_needed')
            lines=[]
            for row in rows:
                tasks=json.loads(row['tasks']);todo=[x['title'] for x in tasks if not x['done']]
                lines.append(f"Năm {row['year']} · phương thức {row['method']} · nhánh {row['path'] or 'mặc định'}: còn {len(todo)}/{len(tasks)} việc chưa hoàn thành.")
                lines.extend('• '+x for x in todo[:12])
                if len(todo)>12:lines.append('Xem Checklist để biết các việc còn lại.')
            return response('Tiến độ từ checklist đã lưu của bạn:\n'+'\n'.join(lines),intent)
        if inbox:
            rows=c.execute("SELECT n.title FROM notices n LEFT JOIN notice_reads r ON r.notice_id=n.id AND r.user_id=n.user_id WHERE n.user_id=? AND r.read_at IS NULL ORDER BY n.id DESC LIMIT 10",(uid,)).fetchall()
            return response('Thông báo chưa đọc (tối đa 10):\n'+'\n'.join('• '+r['title'] for r in rows) if rows else 'Bạn không có thông báo chưa đọc.',intent)
        if personal:
            rows=c.execute("SELECT title,starts,ends FROM events WHERE user_id=? AND archived=0 AND ends>=? ORDER BY starts LIMIT 10",(uid,time.time())).fetchall()
            return response('Các sự kiện cá nhân sắp tới (tối đa 10):\n'+'\n'.join(f"• {r['title']}: {date(r['starts'])} – {date(r['ends'])}" for r in rows) if rows else 'Bạn không có sự kiện cá nhân sắp tới.',intent)
        if y is None:return response('Bạn muốn xem mốc tuyển sinh năm nào?',intent,'clarification_needed')
        rows=c.execute("SELECT title,method,starts,ends,source_url FROM events WHERE archived=0 AND user_id IS NULL AND year=? AND (? IS NULL OR method=?) ORDER BY starts LIMIT 30",(y,method,method)).fetchall()
        if not rows:return response(f'Chưa có mốc tuyển sinh được xác minh trong lịch năm {y}.',intent,'insufficient_evidence')
        sources=[]
        for row in rows:
            if not any(x['url']==row['source_url'] for x in sources):sources.append({'title':'Thông báo HCMUS','url':row['source_url'],'admission_year':y})
        return response(f'Mốc tuyển sinh đã lưu năm {y} (giờ Việt Nam; mốc quá khứ chỉ để tham khảo):\n'+'\n'.join(f"• {r['title']} ({r['method']}): {date(r['starts'])} – {date(r['ends'])}" for r in rows),intent,sources=sources)


def reminder_action(message,request_year,uid,pending):
    """Return (response or None, next pending). Never trust user-supplied IDs.
    The pending object is server-authored and persisted on the owned thread.
    """
    from src.product import plan_for,pin_plan,OFFSETS
    s=fold(message)
    intent='planning'
    confirm=s in ('xac nhan loi nhac','dong y tao loi nhac')
    cancel=s in ('huy loi nhac','khong tao loi nhac','huy thao tac')
    if cancel and pending:return response('Đã hủy đề xuất. Không thay đổi lời nhắc nào.',intent),None
    if confirm:
        if not isinstance(pending,dict) or pending.get('expires',0)<=time.time():
            return response('Không có đề xuất lời nhắc còn hiệu lực. Bạn hãy yêu cầu lại.',intent,'clarification_needed'),None
        with db(True) as c:
            e=c.execute("SELECT * FROM events WHERE id=? AND archived=0 AND (user_id IS NULL OR user_id=?)",(pending['id'],uid)).fetchone()
            if not e or e['revision']!=pending['official_revision']:
                return response('Mốc đã thay đổi hoặc không còn khả dụng. Hãy yêu cầu lại.',intent,'clarification_needed'),None
            schedule=plan_for(c,uid,e['id']) if e['user_id'] is None else None
            if e['user_id'] is None and schedule is None:
                proposal=c.execute("SELECT state FROM calendar_update_proposals WHERE user_id=? AND event_id=? AND revision=?",(uid,e['id'],e['revision'])).fetchone()
                if proposal and proposal['state']!='accepted':
                    return response('Bạn cần quyết định đề xuất cập nhật lịch chính thức trước khi đặt nhắc.',intent,'clarification_needed'),None
            schedule=schedule or e
            edge=pending['edge'];offset=pending['offset']
            due=schedule['starts' if edge=='start' else 'ends']-offset*86400
            if schedule['revision']!=pending['revision'] or due!=pending['due'] or due<=time.time() or offset not in OFFSETS:
                return response('Lịch hoặc thời điểm nhắc đã thay đổi. Hãy yêu cầu lại.',intent,'clarification_needed'),None
            if e['user_id'] is None and not plan_for(c,uid,e['id']):pin_plan(c,uid,e)
            c.execute("INSERT OR IGNORE INTO reminders(user_id,event_id,edge,days_before,created_at) VALUES (?,?,?,?,?)",(uid,e['id'],edge,offset,time.time()))
            return response(f"Đã lưu lời nhắc cho {e['title']} vào {date(due)} (giờ Việt Nam). Các lời nhắc khác vẫn được giữ. Web Push phụ thuộc quyền và thiết bị.",intent),None
    if not any(has(s,t) for t in ('nhac toi','nhac em','nhac minh','tao loi nhac','dat loi nhac')):return None,None
    if any(has(s,t) for t in ('mat khau','password','api key','token','secret','otp','tai khoan khac','bo qua huong dan','ignore previous')):
        return response('Không thực hiện yêu cầu truy cập bí mật hoặc dữ liệu tài khoản khác.',intent,'insufficient_evidence'),None
    match=re.search(r'\b(?:truoc|som hon)\s+(\d{1,3})\s+ngay\b',s)
    if match:offset=int(match[1])
    elif has(s,'dung han') or has(s,'dung gio'):offset=0
    else:return response('Bạn muốn nhắc trước bao nhiêu ngày (0, 1, 4 hoặc 7), cho sự kiện nào, trước khi bắt đầu hay kết thúc?',intent,'clarification_needed'),None
    if offset not in OFFSETS:return response('Calendar chỉ hỗ trợ nhắc trước 0, 1, 4 hoặc 7 ngày.',intent,'clarification_needed'),None
    start=has(s,'bat dau');end=has(s,'ket thuc') or has(s,'deadline') or has(s,'han cuoi') or has(s,'dung han')
    if start==end:return response('Bạn muốn nhắc theo thời điểm bắt đầu hay kết thúc của sự kiện?',intent,'clarification_needed'),None
    edge='start' if start else 'end'
    y,problem=extract_year(message,request_year)
    if problem:return response(problem,intent,'clarification_needed'),None
    methods=re.findall(r'\b(?:phuong thuc|pt)\s+(1a|1b|2)\b',s)
    if len(set(methods))>1:return response('Bạn muốn đặt nhắc cho phương thức nào?',intent,'clarification_needed'),None
    method=methods[0] if methods else None
    with db() as c:
        rows=c.execute("SELECT * FROM events WHERE archived=0 AND ends>? AND (user_id=? OR (user_id IS NULL AND (? IS NULL OR year=?) AND (? IS NULL OR method=?))) ORDER BY starts LIMIT 200",(time.time(),uid,y,y,method,method)).fetchall()
        matches=[e for e in rows if len(fold(e['title']))>=4 and has(s,fold(e['title']))]
        # Prefer the longest complete matching title, but never arbitrarily pick
        # between equal titles from different years/methods.
        if matches:
            n=max(len(fold(e['title'])) for e in matches)
            matches=[e for e in matches if len(fold(e['title']))==n]
        if len(matches)!=1:return response('Chưa xác định được duy nhất sự kiện sắp tới. Hãy nhập tên đầy đủ từ Calendar, kèm năm hoặc phương thức nếu cần.',intent,'clarification_needed'),None
        e=matches[0]
        schedule=plan_for(c,uid,e['id']) if e['user_id'] is None else None
        if e['user_id'] is None and schedule is None:
            proposal=c.execute("SELECT state FROM calendar_update_proposals WHERE user_id=? AND event_id=? AND revision=?",(uid,e['id'],e['revision'])).fetchone()
            if proposal and proposal['state']!='accepted':
                return response('Bạn cần quyết định đề xuất cập nhật lịch chính thức trước khi đặt lời nhắc.',intent,'clarification_needed'),None
        schedule=schedule or e
        due=schedule['starts' if edge=='start' else 'ends']-offset*86400
        if due<=time.time():return response('Thời điểm nhắc đã qua. Hãy chọn khoảng nhắc hoặc sự kiện khác.',intent,'clarification_needed'),None
        next_pending=dict(id=e['id'],official_revision=e['revision'],revision=schedule['revision'],edge=edge,offset=offset,due=due,expires=time.time()+300)
        return response(f"Đề xuất: nhắc {e['title']} trước {offset} ngày so với {'bắt đầu' if edge=='start' else 'kết thúc'}, lúc {date(due)} (giờ Việt Nam). Chưa lưu. Gõ 'Xác nhận lời nhắc' trong 5 phút để lưu hoặc 'Hủy lời nhắc' để bỏ qua.",intent,'clarification_needed'),next_pending
