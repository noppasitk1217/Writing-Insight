export default function({parentElement, data, setStateValue}) {
  const root = parentElement.querySelector('.feedback-root');
  const characters = Array.from(data.text);
  root.replaceChildren();
  const el = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const filters = el('label', 'Filter feedback by category ', 'filters');
  const select = el('select');
  ['All', ...new Set(data.errors.map(e => e.error_type))].forEach(category => {
    const option = el('option', category); option.value = category; select.append(option);
  });
  filters.append(select);
  const grid = el('div', undefined, 'viewer-grid');
  const readingPanel = el('div', undefined, 'reading-panel');
  const original = el('div', undefined, 'original');
  original.setAttribute('aria-label', 'Annotated original');
  const sidebar = el('div', undefined, 'feedback-list');
  const detail = el('div', 'Select an issue to read its explanation.', 'detail');
  detail.setAttribute('role', 'status');
  const listing = el('div');
  readingPanel.append(original, detail);
  sidebar.append(listing);
  grid.append(readingPanel, sidebar); root.append(filters, grid);
  const spans = new Map(), buttons = new Map();
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const choose = (error, notify=true) => {
    if (!data.errors.some(e => e.error_id === error.error_id)) return;
    if (select.value !== 'All' && select.value !== error.error_type) {
      select.value = error.error_type;
      populate();
    }
    buttons.forEach((b, id) => b.setAttribute('aria-pressed', String(id === error.error_id)));
    spans.forEach((b, id) => b.setAttribute('aria-pressed', String(id === error.error_id)));
    detail.textContent = '#' + error.error_id + ' · ' + error.error_type + '\n'
      + (error.original || '(missing)') + ' → ' + (error.correction || '(delete)')
      + '\n' + error.explanation + '\nP' + error.paragraph + ' S' + error.sentence
      + '\n' + (error.resolution_status === 'matched' ? 'Location verified' : 'Needs review before use');
    spans.get(error.error_id)?.scrollIntoView({block:'nearest',behavior:reduced?'instant':'smooth'});
    buttons.get(error.error_id)?.scrollIntoView({block:'nearest'});
    if (notify) setStateValue('selected', {report_id:data.report_id, error_id:error.error_id, category:select.value});
  };
  let cursor = 0;
  const matches = data.errors.filter(e => e.resolution_status === 'matched')
    .sort((a,b) => a.start-b.start || a.end-b.end);
  for (const error of matches) {
    if (!Number.isInteger(error.start) || error.start < cursor || error.end > characters.length) continue;
    original.append(document.createTextNode(characters.slice(cursor,error.start).join('')));
    const mark = el('button', error.start === error.end ? '[+'+error.correction+']' : characters.slice(error.start,error.end).join(''));
    mark.type = 'button'; mark.setAttribute('aria-label','Feedback '+error.error_id+': '+error.explanation);
    mark.onclick = () => choose(error);
    spans.set(error.error_id,mark); original.append(mark); cursor=error.end;
  }
  original.append(document.createTextNode(characters.slice(cursor).join('')));
  const populate = () => {
    listing.replaceChildren(); buttons.clear();
    for (const error of data.errors) {
      if (select.value !== 'All' && select.value !== error.error_type) continue;
      const button = el('button', '#'+error.error_id+' · '+error.error_type+' · P'+error.paragraph+' S'+error.sentence);
      button.type = 'button'; button.onclick=()=>choose(error);
      buttons.set(error.error_id,button); listing.append(button);
    }
    if (!listing.childElementCount) listing.append(el('p','No issues in this category.'));
  };
  if (data.selected?.report_id === data.report_id
      && [...select.options].some(option => option.value === data.selected.category)) {
    select.value = data.selected.category;
  }
  select.onchange=populate; populate();
  if (data.selected?.report_id === data.report_id) {
    const previous = data.errors.find(e => e.error_id === data.selected.error_id);
    if (previous) choose(previous, false);
  }
  return () => {root.replaceChildren();};
}
