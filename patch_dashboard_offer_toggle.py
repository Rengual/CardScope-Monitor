from pathlib import Path

p = Path('dashboard/index.html')
s = p.read_text(encoding='utf-8')
old = '''function toggleCatalog(id){
  const detail=document.querySelector(`[data-detail-catalog="${CSS.escape(id)}"]`),main=document.querySelector(`[data-catalog-id="${CSS.escape(id)}"]`);
  if(!detail)return;const open=!detail.classList.contains('open');detail.classList.toggle('open',open);main?.classList.toggle('open',open);
  const btn=main?.querySelector('[data-toggle-catalog]');if(btn)btn.textContent=open?'Schließen':`Angebote (${main.nextElementSibling?.querySelectorAll('.offer').length||0})`;
}
'''
new = '''function toggleCatalog(main){
  if(!main)return;
  const detail=main.nextElementSibling;
  if(!detail||!detail.classList.contains('catalog-detail'))return;
  const open=!detail.classList.contains('open');
  detail.classList.toggle('open',open);
  main.classList.toggle('open',open);
  const btn=main.querySelector('[data-toggle-catalog]');
  if(btn)btn.textContent=open?'Angebote schließen':`Angebote (${detail.querySelectorAll('.offer').length})`;
  if(open)detail.scrollIntoView({block:'nearest',behavior:'smooth'});
}
'''
old_event = "document.addEventListener('click',e=>{const b=e.target.closest('[data-toggle-catalog]');if(b){e.stopPropagation();toggleCatalog(b.dataset.toggleCatalog);return}const row=e.target.closest('.catalog-main');if(row)toggleCatalog(row.dataset.catalogId)});"
new_event = "document.addEventListener('click',e=>{const b=e.target.closest('[data-toggle-catalog]');if(b){e.stopPropagation();toggleCatalog(b.closest('.catalog-main'));return}const row=e.target.closest('.catalog-main');if(row)toggleCatalog(row)});"
if old not in s:
    raise SystemExit('toggleCatalog block not found')
if old_event not in s:
    raise SystemExit('catalog click handler not found')
s = s.replace(old,new,1).replace(old_event,new_event,1)
p.write_text(s,encoding='utf-8')
