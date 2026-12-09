"""Read-only, account-scoped F3 tools. No model-generated SQL or writes."""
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
