/**
 * СтройКонтроль — sidebar + уведомления
 */
(function () {
    'use strict';

    const STORAGE_KEY = 'sidebar_collapsed';

    function getCsrfToken() {
        if (window.STROYCONTROL && window.STROYCONTROL.csrfToken) {
            return window.STROYCONTROL.csrfToken;
        }
        const input = document.querySelector('[name=csrfmiddlewaretoken]');
        if (input) return input.value;
        const match = document.cookie.match(/csrftoken=([^;]+)/);
        return match ? match[1] : '';
    }

    /* ---------- Sidebar ---------- */
    function initSidebar() {
        const sidebar = document.getElementById('sidebar');
        const toggle = document.getElementById('sidebar-toggle');
        const mobileOpen = document.getElementById('mobile-sidebar-open');
        const mobileClose = document.getElementById('mobile-sidebar-close');
        const mobileSidebar = document.getElementById('sidebar-mobile');
        const overlay = document.getElementById('sidebar-overlay');

        if (sidebar) {
            const collapsed = localStorage.getItem(STORAGE_KEY) === '1';
            if (collapsed) sidebar.classList.add('collapsed');

            if (toggle) {
                toggle.addEventListener('click', function () {
                    sidebar.classList.toggle('collapsed');
                    localStorage.setItem(
                        STORAGE_KEY,
                        sidebar.classList.contains('collapsed') ? '1' : '0'
                    );
                });
            }
        }

        function openMobile() {
            if (!mobileSidebar || !overlay) return;
            mobileSidebar.classList.add('open');
            overlay.classList.remove('hidden');
            document.body.classList.add('sidebar-open-mobile');
        }

        function closeMobile() {
            if (!mobileSidebar || !overlay) return;
            mobileSidebar.classList.remove('open');
            overlay.classList.add('hidden');
            document.body.classList.remove('sidebar-open-mobile');
        }

        if (mobileOpen) mobileOpen.addEventListener('click', openMobile);
        if (mobileClose) mobileClose.addEventListener('click', closeMobile);
        if (overlay) overlay.addEventListener('click', closeMobile);
    }

    /* ---------- Notifications ---------- */
    function updateBadge(delta) {
        const badge = document.getElementById('notif-badge');
        if (!badge) return;
        let count = parseInt(badge.textContent, 10) || 0;
        count = Math.max(0, count + delta);
        badge.textContent = String(count);
        if (count === 0) {
            badge.classList.add('hidden');
        } else {
            badge.classList.remove('hidden');
        }
    }

    function initNotifications() {
        const dropdown = document.getElementById('notifications-dropdown');
        if (!dropdown) return;

        dropdown.addEventListener('click', function (event) {
            const item = event.target.closest('.notification-item');
            if (!item) return;
            event.preventDefault();

            const id = item.dataset.id;
            const alreadyRead = item.dataset.read === 'true';
            if (!id || alreadyRead) return;

            const tpl = (window.STROYCONTROL && window.STROYCONTROL.markNotificationUrl) || '';
            const url = tpl.replace('{id}', id);

            fetch(url, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': getCsrfToken(),
                    'X-Requested-With': 'XMLHttpRequest',
                    'Accept': 'application/json',
                },
                credentials: 'same-origin',
            })
                .then(function (res) {
                    if (!res.ok) throw new Error('mark failed');
                    return res.json();
                })
                .then(function () {
                    item.dataset.read = 'true';
                    item.classList.remove('font-semibold', 'bg-base-200');
                    updateBadge(-1);
                })
                .catch(function () {
                    /* тихо игнорируем — страница всё равно работает */
                });
        });
    }

    /* ---------- Tabs ---------- */
    function initTabs(root) {
        const scope = root || document;
        scope.querySelectorAll('[data-tabs]').forEach(function (container) {
            if (container.dataset.tabsReady === '1') return;
            container.dataset.tabsReady = '1';
            const buttons = container.querySelectorAll('[data-tab-target]');
            const panels = container.querySelectorAll('[data-tab]');

            function activate(name) {
                panels.forEach(function (panel) {
                    const visible = panel.dataset.tab === name;
                    panel.classList.toggle('hidden', !visible);
                    if (visible && typeof Chart !== 'undefined') {
                        panel.querySelectorAll('canvas').forEach(function (canvas) {
                            const chart = Chart.getChart(canvas);
                            if (chart) chart.resize();
                        });
                    }
                });
                buttons.forEach(function (button) {
                    button.classList.toggle('tab-active', button.dataset.tabTarget === name);
                });
            }

            buttons.forEach(function (button) {
                button.addEventListener('click', function () {
                    activate(button.dataset.tabTarget);
                });
            });

            const initial = container.dataset.activeTab
                || (buttons[0] && buttons[0].dataset.tabTarget);
            if (initial) activate(initial);
        });
    }

    /* ---------- Charts ---------- */
    function initCharts(root) {
        if (typeof Chart === 'undefined') return;
        const scope = root || document;
        scope.querySelectorAll('[data-chart]').forEach(function (node) {
            if (node.dataset.chartReady === '1') return;
            node.dataset.chartReady = '1';
            let labels = [];
            let values = [];
            try {
                labels = JSON.parse(node.dataset.labels || '[]');
                values = JSON.parse(node.dataset.values || '[]');
            } catch (err) {
                return;
            }
            const kind = node.dataset.chart || 'bar';
            const series = node.dataset.seriesLabel || '';
            const colors = ['#2563eb', '#22c55e', '#eab308', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316', '#64748b'];
            const chartType = kind === 'doughnut' || kind === 'pie' ? kind : 'bar';
            const options = {
                responsive: true,
                plugins: { legend: { display: chartType !== 'bar' } },
            };
            if (chartType === 'bar') {
                options.scales = { y: { beginAtZero: true, suggestedMax: 100 } };
            }
            if (node.dataset.scale === 'money') {
                options.maintainAspectRatio = false;
                options.scales = { y: { beginAtZero: true } };
            }
            new Chart(node, {
                type: chartType,
                data: {
                    labels: labels,
                    datasets: [{
                        label: series,
                        data: values,
                        backgroundColor: chartType === 'bar' ? '#2563eb' : colors.slice(0, Math.max(values.length, 1)),
                        borderRadius: chartType === 'bar' ? 6 : 0,
                    }],
                },
                options: options,
            });
        });
    }

    /* ---------- Slide-over ---------- */
    const STATUS_BADGE = {
        PLANNING: 'badge-ghost',
        IN_PROGRESS: 'badge-info',
        ON_HOLD: 'badge-warning',
        COMPLETED: 'badge-success',
        CANCELLED: 'badge-error',
        NOT_STARTED: 'badge-ghost',
        DELAYED: 'badge-error',
        OPEN: 'badge-ghost',
        RESOLVED: 'badge-success',
        CLOSED: 'badge-neutral',
    };
    const PRIORITY_BADGE = {
        LOW: 'badge-ghost',
        MEDIUM: 'badge-info',
        HIGH: 'badge-warning',
        CRITICAL: 'badge-error',
    };

    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text == null ? '' : String(text);
        return div.innerHTML;
    }

    function stageBarClass(stage) {
        if (stage.is_overdue || stage.status === 'DELAYED') return 'progress-error';
        if (stage.status === 'COMPLETED') return 'progress-success';
        if (stage.status === 'IN_PROGRESS') return 'progress-info';
        return '';
    }

    function renderSlideOver(data) {
        const title = document.getElementById('slideover-title');
        if (title) title.textContent = data.name || 'Проект';

        const detail = document.getElementById('slideover-detail');
        if (detail) detail.href = data.detail_url || ('/projects/' + data.id + '/');

        const report = document.getElementById('slideover-report');
        if (report) {
            if (data.can_create_report) {
                report.classList.remove('hidden');
                report.href = data.report_url || ('/projects/' + data.id + '/reports/add/');
            } else {
                report.classList.add('hidden');
            }
        }

        const overview = document.getElementById('slide-panel-overview');
        if (overview) {
            const history = (data.history || []).map(function (item) {
                return '<li class="text-sm"><span class="opacity-60">' + escapeHtml(item.created_at || '') +
                    '</span> — ' + escapeHtml(item.field_name) + ': ' +
                    escapeHtml(item.old_value || '—') + ' → ' + escapeHtml(item.new_value || '—') +
                    (item.changed_by ? ' <span class="opacity-60">(' + escapeHtml(item.changed_by) + ')</span>' : '') +
                    '</li>';
            }).join('') || '<li class="text-sm opacity-60">Нет записей</li>';

            const budget = (data.budget != null)
                ? '<div class="text-sm">Бюджет: ' + escapeHtml(data.budget) + ' ₽, потрачено ' + escapeHtml(data.spent_budget) + ' ₽</div>'
                : '';

            overview.innerHTML =
                '<div class="space-y-3 text-sm">' +
                    '<div>' + escapeHtml(data.address || '') + '</div>' +
                    '<div><span class="badge ' + (STATUS_BADGE[data.status] || 'badge-ghost') + '">' +
                        escapeHtml(data.status_display || data.status) + '</span></div>' +
                    '<div>План: ' + escapeHtml(data.planned_start_date || '—') + ' — ' + escapeHtml(data.planned_end_date || '—') + '</div>' +
                    '<div>Факт окончания: ' + escapeHtml(data.actual_end_date || '—') + '</div>' +
                    '<div>Подрядчик: ' + escapeHtml(data.contractor_name || '—') + '</div>' +
                    budget +
                    '<div>Прогресс: ' + (data.progress || 0) + '%</div>' +
                    '<progress class="progress progress-primary w-full" value="' + (data.progress || 0) + '" max="100"></progress>' +
                    '<h3 class="font-semibold pt-2">Последние действия</h3>' +
                    '<ul class="space-y-1">' + history + '</ul>' +
                '</div>';
        }

        const stagesEl = document.getElementById('slide-panel-stages');
        if (stagesEl) {
            const rows = (data.stages || []).map(function (stage) {
                return '<div class="mb-3">' +
                    '<div class="flex justify-between text-sm mb-1"><span>' + escapeHtml(stage.name) +
                    '</span><span class="badge badge-sm ' + (STATUS_BADGE[stage.status] || '') + '">' +
                    escapeHtml(stage.status_display) + '</span></div>' +
                    '<progress class="progress ' + stageBarClass(stage) + ' w-full" value="' +
                    stage.actual_progress + '" max="100"></progress></div>';
            }).join('') || '<p class="text-sm opacity-60">Этапов нет</p>';
            stagesEl.innerHTML = rows;
        }

        const tasksEl = document.getElementById('slide-panel-tasks');
        if (tasksEl) {
            const rows = (data.tasks || []).map(function (task) {
                return '<div class="border border-base-300 rounded-lg p-2 mb-2 text-sm">' +
                    '<div class="font-medium">' + escapeHtml(task.title) + '</div>' +
                    '<div class="flex flex-wrap gap-2 mt-1">' +
                    '<span class="badge badge-sm ' + (PRIORITY_BADGE[task.priority] || '') + '">' +
                    escapeHtml(task.priority_display) + '</span>' +
                    '<span class="opacity-70">' + escapeHtml(task.assignee || 'не назначен') + '</span>' +
                    '<span class="opacity-70">' + escapeHtml(task.due_date || 'без срока') + '</span>' +
                    '</div></div>';
            }).join('') || '<p class="text-sm opacity-60">Активных задач нет</p>';
            tasksEl.innerHTML = rows;
        }

        const reportsEl = document.getElementById('slide-panel-reports');
        if (reportsEl) {
            const rows = (data.reports || []).map(function (report) {
                return '<div class="border border-base-300 rounded-lg p-2 mb-2 text-sm">' +
                    '<div class="font-medium">' + escapeHtml(report.report_date) + '</div>' +
                    '<div class="opacity-70">' + escapeHtml(report.author || '—') +
                    ', фото: ' + (report.photos_count || 0) + '</div></div>';
            }).join('') || '<p class="text-sm opacity-60">Отчётов нет</p>';
            reportsEl.innerHTML = rows;
        }
    }

    function openSlideOver(projectId) {
        const panel = document.getElementById('slideover');
        const backdrop = document.getElementById('slideover-backdrop');
        if (!panel || !backdrop) return;
        panel.classList.add('open');
        backdrop.classList.add('open');
        document.body.classList.add('overflow-hidden');

        const tpl = (window.STROYCONTROL && window.STROYCONTROL.projectDetailApi) || '/api/projects/{id}/detail/';
        const url = tpl.replace('{id}', projectId);
        const overview = document.getElementById('slide-panel-overview');
        if (overview) overview.innerHTML = '<p class="text-sm opacity-60">Загрузка…</p>';

        fetch(url, { headers: { 'Accept': 'application/json' }, credentials: 'same-origin' })
            .then(function (res) {
                if (!res.ok) throw new Error('detail failed');
                return res.json();
            })
            .then(renderSlideOver)
            .catch(function () {
                if (overview) overview.innerHTML = '<p class="text-sm text-error">Не удалось загрузить проект</p>';
            });
    }

    function closeSlideOver() {
        const panel = document.getElementById('slideover');
        const backdrop = document.getElementById('slideover-backdrop');
        if (panel) panel.classList.remove('open');
        if (backdrop) backdrop.classList.remove('open');
        document.body.classList.remove('overflow-hidden');
    }

    function initSlideOver() {
        const closeBtn = document.getElementById('slideover-close');
        const backdrop = document.getElementById('slideover-backdrop');
        if (closeBtn) closeBtn.addEventListener('click', closeSlideOver);
        if (backdrop) backdrop.addEventListener('click', closeSlideOver);
    }

    /* ---------- Lightbox ---------- */
    function initLightbox() {
        const box = document.getElementById('photo-lightbox');
        if (!box) return;
        const image = box.querySelector('img');
        document.querySelectorAll('[data-lightbox]').forEach(function (link) {
            link.addEventListener('click', function (event) {
                event.preventDefault();
                image.src = link.getAttribute('href');
                box.classList.remove('hidden');
            });
        });
        box.addEventListener('click', function (event) {
            if (event.target === box || event.target.dataset.lightboxClose !== undefined) {
                box.classList.add('hidden');
                image.src = '';
            }
        });
    }

    window.StroyUI = {
        initTabs: initTabs,
        initCharts: initCharts,
        openSlideOver: openSlideOver,
        closeSlideOver: closeSlideOver,
    };

    document.addEventListener('DOMContentLoaded', function () {
        initSidebar();
        initNotifications();
        initTabs(document);
        initCharts(document);
        initSlideOver();
        initLightbox();
    });
})();
