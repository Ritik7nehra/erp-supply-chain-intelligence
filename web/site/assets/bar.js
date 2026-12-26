/* The top bar and footer every page shares, and the remembered light or dark choice.
   Kept in one function: the dashboard and sorter pages have names of their own. */
(() => {
  'use strict';
  const PAGES = [
    ['home', 'Home', ''], ['dashboard', 'Dashboard', 'dashboard/'], ['quality', 'Data quality', 'quality/'],
    ['edi', 'EDI lab', 'edi/'], ['forecast', 'Demand & pricing', 'forecast/'], ['stock', 'Stock planner', 'stock/'],
    ['sorter', 'Request sorter', 'sorter/'], ['project', 'Project', 'project/'],
  ];
  const REPOSITORY = 'https://github.com/Ritik7nehra/erp-supply-chain-intelligence';
  const html = document.documentElement;
  const { page, root = '' } = document.body.dataset;
  // Opened from disk, a folder link would list the folder instead of showing its page.
  const href = (path) => (root + path || './') + (location.protocol === 'file:' ? 'index.html' : '');

  // Storage can be switched off; the pages work without it.
  const read = () => { try { return localStorage.getItem('scip-theme'); } catch { return null; } };
  const save = (value) => { try { localStorage.setItem('scip-theme', value); } catch { /* not remembered */ } };
  const saved = read();
  if (saved === 'light' || saved === 'dark') html.dataset.theme = saved;
  new MutationObserver(() => save(html.dataset.theme)).observe(html, { attributes: true, attributeFilter: ['data-theme'] });

  const make = (tag, props = {}, ...children) => {
    const node = document.createElement(tag);
    Object.assign(node, props);
    node.append(...children);
    return node;
  };
  const links = PAGES.map(([key, name, path]) => {
    const link = make('a', { href: href(path), textContent: name });
    if (key === page) link.setAttribute('aria-current', 'page');
    return link;
  });
  const theme = make('button', { type: 'button', className: 'sitebar-theme', textContent: '◐', title: 'Light or dark' });
  theme.setAttribute('aria-label', 'Switch between light and dark');
  theme.addEventListener('click', () => {
    const dark = html.dataset.theme ? html.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    html.dataset.theme = dark ? 'light' : 'dark';
  });
  const list = make('div', { className: 'sitebar-links' }, ...links);
  list.setAttribute('role', 'navigation');
  list.setAttribute('aria-label', 'Pages');
  document.body.prepend(make('div', { className: 'sitebar' },
    make('a', { className: 'sitebar-brand', href: href(''), textContent: 'SCIP' }), list, theme));

  addEventListener('DOMContentLoaded', () => {
    const current = list.querySelector('[aria-current]');
    if (current) list.scrollLeft = current.offsetLeft - list.clientWidth / 2;
    document.body.append(make('div', { className: 'sitefoot' },
      'Built from public sample data (AdventureWorks and M5 Walmart); no real company. ',
      make('a', { href: `${href('project/')}#caveats`, textContent: 'Read before quoting a number' }), ' · ',
      make('a', { href: REPOSITORY, textContent: 'Code on GitHub' })));
  });
})();
