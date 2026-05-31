// Theme
const THEME_KEY = 'sa_theme';
function applyTheme(t) {
  document.documentElement.setAttribute('data-theme', t);
  localStorage.setItem(THEME_KEY, t);
  const btn = document.getElementById('theme-btn');
  if (btn) btn.innerHTML = t === 'dark'
    ? '<i class="bi bi-sun"></i>'
    : '<i class="bi bi-moon"></i>';
}
(function() {
  const saved = localStorage.getItem(THEME_KEY) || 'light';
  applyTheme(saved);
})();

document.addEventListener('DOMContentLoaded', () => {
  // Theme toggle
  const btn = document.getElementById('theme-btn');
  if (btn) btn.addEventListener('click', () => {
    const cur = document.documentElement.getAttribute('data-theme');
    applyTheme(cur === 'dark' ? 'light' : 'dark');
  });

  // Sidebar toggle
  const sidebarEl = document.getElementById('sidebar');
  const toggleEl = document.getElementById('sidebar-toggle');
  if (toggleEl) toggleEl.addEventListener('click', () => {
    if (window.innerWidth <= 768) {
      sidebarEl?.classList.toggle('open');
    } else {
      document.body.classList.toggle('sidebar-collapsed');
      document.querySelector('.main-wrap')?.style.setProperty(
        'margin-left',
        document.body.classList.contains('sidebar-collapsed') ? '0' : 'var(--sidebar-w)'
      );
    }
  });

  // Auto-dismiss alerts after 4s
  document.querySelectorAll('.alert').forEach(el => {
    setTimeout(() => el.style.display = 'none', 4000);
    el.querySelector('.btn-close')?.addEventListener('click', () => el.style.display = 'none');
  });

  // Chart.js global defaults
  if (typeof Chart !== 'undefined') {
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    Chart.defaults.color = isDark ? '#94a3b8' : '#6b7280';
    Chart.defaults.borderColor = isDark ? '#334155' : '#e8eaed';
    Chart.defaults.font.family = "'Inter', system-ui, sans-serif";
    Chart.defaults.font.size = 12;
    Chart.defaults.plugins.tooltip.backgroundColor = isDark ? '#1e293b' : '#fff';
    Chart.defaults.plugins.tooltip.titleColor = isDark ? '#f1f5f9' : '#111827';
    Chart.defaults.plugins.tooltip.bodyColor = isDark ? '#94a3b8' : '#6b7280';
    Chart.defaults.plugins.tooltip.borderColor = isDark ? '#334155' : '#e8eaed';
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
  }
});
