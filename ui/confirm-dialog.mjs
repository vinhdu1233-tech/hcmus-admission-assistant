
export function confirmAction(message,title='Xác nhận thao tác'){
  return new Promise(resolve=>{
    const d=document.createElement('dialog');d.className='hcmus-confirm';d.id='action-confirm';d.setAttribute('aria-label',title);
    const heading=document.createElement('h2');heading.textContent=title;
    const p=document.createElement('p');p.textContent=message;
    const actions=document.createElement('div');actions.className='confirm-actions';
    const cancel=document.createElement('button');cancel.type='button';cancel.textContent='Hủy';cancel.className='confirm-cancel';
    const ok=document.createElement('button');ok.type='button';ok.textContent='Xác nhận';ok.className='confirm-ok';
    actions.append(cancel,ok);d.append(heading,p,actions);document.body.append(d);
    cancel.onclick=()=>d.close('cancel');ok.onclick=()=>d.close('ok');
    d.addEventListener('close',()=>{const accepted=d.returnValue==='ok';d.remove();resolve(accepted);},{once:true});
    d.showModal();cancel.focus();
  });
}
